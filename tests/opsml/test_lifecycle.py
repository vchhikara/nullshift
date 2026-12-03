"""OPSML-03, OPSML-04: registry, shadow gate, promotion, rollback, freeze, assessment binding,
tampering and isolated training. Real PostgreSQL, real artifact files."""
import json
import threading
import uuid
from pathlib import Path

import psycopg
import pytest
from rig import Rig

from conftest import World, connect, dsn
from nullshift.artifacts.store import ArtifactCorrupt, FileArtifactStore
from nullshift.auth import models as amodels
from nullshift.auth import release as authz
from nullshift.auth.release import Forbidden
from nullshift.auth.tokens import Principal
from nullshift.control import release as kernel
from nullshift.control.release import tenant_tx
from nullshift.training import artifact, registry, runner
from nullshift.training.artifact import ArtifactRejected
from nullshift.training.shadow import report_bytes
from opfix import Day
from secfix import Idp

idp = Idp()


class Lab:
    def __init__(self, db: str, world: World, tmp: Path, stream: list[Day]) -> None:
        self.db, self.world, self.stream = db, world, stream
        self.t = world.tenant()
        self.d = world.domain(self.t)
        self.store = FileArtifactStore(tmp)

    def who(self, sub: str, *roles: str) -> Principal:
        return idp.verifier().verify(idp.token(sub, self.t, [self.d], list(roles)))

    def data(self, seed: int = 0) -> bytes:
        train = [(d.iso, d.f) for d in self.stream[:150]]
        cal = [(d.iso, d.f) for d in self.stream[150:230] if d.clean]
        return artifact.build(train, cal, seed)

    def candidate(self, seed: int = 0, proposer: str = "trainer", data: bytes | None = None) -> uuid.UUID:
        with connect("ns_training", self.db) as c:
            return registry.register(c, self.t, self.store, data or self.data(seed), proposer)

    def gate(self, m: uuid.UUID, passed: bool = True) -> str:
        with connect("ns_assessment", self.db) as c:
            return registry.record_gate(c, self.t, self.store, m, passed,
                                        report_bytes({"model": str(m), "passed": passed}))

    def champion(self) -> tuple[uuid.UUID, int]:
        with connect("ns_release", self.db) as c:
            return registry.champion(c, self.t)

    def bootstrap(self) -> uuid.UUID:
        m = self.candidate(0, "trainer")
        with connect("ns_release", self.db) as c:
            amodels.bootstrap(c, self.who("mia", "model_approver"), m)
        return m

    def promote(self, m: uuid.UUID, who: str = "mia", gen: int | None = None) -> int:
        with connect("ns_release", self.db) as c:
            return amodels.promote(c, self.who(who, "model_approver"), m, gen or self.champion()[1])

    def held_batch(self) -> tuple[uuid.UUID, str]:
        return self.world.batch(self.t, self.d)

    def assess(self, b: uuid.UUID, digest: str, model: uuid.UUID) -> int:
        with connect("ns_assessment", self.db) as c, tenant_tx(c, self.t) as cur:
            cur.execute("SELECT ns_assessment_add(%s, 0, %s, %s, '{}'::jsonb) AS id", (b, digest, model))
            return int(cur.fetchone()["id"])  # type: ignore[index]


@pytest.fixture
def lab(db: str, world: World, tmp_path: Path, stream: list[Day]) -> Lab:
    return Lab(db, world, tmp_path, stream)


def test_full_flow_register_gate_promote_rollback(lab: Lab) -> None:
    m1 = lab.bootstrap()
    assert lab.champion() == (m1, 1)
    m2 = lab.candidate(seed=1)
    with pytest.raises(psycopg.errors.RaiseException, match="not passed the gate"):
        lab.promote(m2)
    lab.gate(m2)
    assert lab.promote(m2) == 2 and lab.champion() == (m2, 2)
    with connect("ns_release", lab.db) as c:
        assert amodels.rollback(c, lab.who("mia", "model_approver"), m1, 2) == 3
    assert lab.champion() == (m1, 3)
    rows = lab.world.admin.execute("SELECT kind FROM model_event WHERE tenant_id=%s ORDER BY id",
                                   (lab.t,)).fetchall()
    assert [r[0] for r in rows] == ["bootstrap", "promote", "rollback"]


def test_rollback_gives_back_the_old_decisions(lab: Lab, stream: list[Day]) -> None:
    m1 = lab.bootstrap()
    with connect("ns_release", lab.db) as c:
        before = registry.load_model(c, lab.t, lab.store, m1)
    m2 = lab.candidate(seed=1)
    lab.gate(m2)
    lab.promote(m2)
    with connect("ns_release", lab.db) as c:
        amodels.rollback(c, lab.who("mia", "model_approver"), m1, 2)
        again = registry.load_model(c, lab.t, lab.store, registry.champion(c, lab.t)[0])
    assert [before.hold(d.iso, d.f) for d in stream[230:300]] == \
           [again.hold(d.iso, d.f) for d in stream[230:300]]


def test_promotion_rules(lab: Lab) -> None:
    lab.bootstrap()
    m2, m3 = lab.candidate(seed=1, proposer="pat"), lab.candidate(seed=2)
    lab.gate(m2)
    lab.gate(m3)
    with pytest.raises(psycopg.errors.RaiseException, match="proposer cannot promote"):
        lab.promote(m2, who="pat")
    with pytest.raises(psycopg.errors.RaiseException, match="stale pointer generation"):
        lab.promote(m2, gen=7)
    with connect("ns_release", lab.db) as c:
        for role in ("approver", "reviewer", "verifier"):  # batch roles grant no model right
            with pytest.raises(Forbidden):
                amodels.promote(c, lab.who("zed", role), m2, 1)
    assert lab.promote(m2) == 2
    with pytest.raises(psycopg.errors.RaiseException, match="stale pointer generation"):
        lab.promote(m3, gen=1)  # a second promote from the same base loses
    assert lab.champion() == (m2, 2)


def test_failed_gate_cannot_promote_and_feature_change_cannot_promote(lab: Lab) -> None:
    lab.bootstrap()
    bad = lab.candidate(seed=3)
    lab.gate(bad, passed=False)
    with pytest.raises(psycopg.errors.RaiseException, match="not passed the gate"):
        lab.promote(bad)
    other = lab.world.model(lab.t, state="shadow_passed", feature="f-other")
    with pytest.raises(psycopg.errors.RaiseException, match="feature version differs"):
        lab.promote(other)


def test_rollback_rules_and_freeze(lab: Lab) -> None:
    m1 = lab.bootstrap()
    never = lab.candidate(seed=4)
    mia = lab.who("mia", "model_approver")
    with connect("ns_release", lab.db) as c:
        with pytest.raises(psycopg.errors.RaiseException, match="never champion"):
            amodels.rollback(c, mia, never, 1)
        with pytest.raises(psycopg.errors.RaiseException, match="already champion"):
            amodels.rollback(c, mia, m1, 1)
        amodels.freeze(c, mia, True)
    lab.gate(never)
    with pytest.raises(psycopg.errors.RaiseException, match="frozen"):
        lab.promote(never)
    with connect("ns_release", lab.db) as c:
        amodels.freeze(c, mia, False)
    assert lab.promote(never) == 2


def test_model_approval_is_not_batch_approval(lab: Lab) -> None:
    m1 = lab.bootstrap()
    b, digest = lab.held_batch()
    a = lab.assess(b, digest, m1)
    mia = lab.who("mia", "model_approver")
    with connect("ns_release", lab.db) as c:
        with pytest.raises(Forbidden):
            authz.recommend(c, mia, b, 0, digest, a)
        with pytest.raises(Forbidden):
            authz.approve(c, mia, b, 0, digest, a)
        with pytest.raises(Forbidden):
            authz.reject(c, mia, b, 0, digest)


def test_promotion_between_recommend_and_approve_invalidates_the_review(lab: Lab) -> None:
    m1 = lab.bootstrap()
    b, digest = lab.held_batch()
    a1 = lab.assess(b, digest, m1)
    rita, alan = lab.who("rita", "reviewer"), lab.who("alan", "approver")
    with connect("ns_release", lab.db) as c:
        authz.recommend(c, rita, b, 0, digest, a1)
    m2 = lab.candidate(seed=1)
    lab.gate(m2)
    lab.promote(m2)  # the model changed after the reviewer looked
    with connect("ns_release", lab.db) as c:
        with pytest.raises(Forbidden, match="stale"):
            authz.approve(c, alan, b, 0, digest, a1)
        with pytest.raises(Forbidden, match="stale"):
            authz.recommend(c, rita, b, 0, digest, a1)
    with pytest.raises(psycopg.errors.RaiseException, match="not the champion"):
        lab.assess(b, digest, m1)  # no new assessment against the old model
    a2 = lab.assess(b, digest, m2)
    with connect("ns_release", lab.db) as c:
        with pytest.raises(Forbidden):
            authz.approve(c, alan, b, 0, digest, a2)  # the old recommendation names assessment a1
        authz.recommend(c, rita, b, 0, digest, a2)
        assert authz.approve(c, alan, b, 0, digest, a2) == 1
    # rollback between recommend and approve also invalidates
    b2, d2 = lab.held_batch()
    a3 = lab.assess(b2, d2, m2)
    with connect("ns_release", lab.db) as c:
        authz.recommend(c, rita, b2, 0, d2, a3)
        amodels.rollback(c, lab.who("mia", "model_approver"), m1, lab.champion()[1])
        with pytest.raises(Forbidden, match="stale"):
            authz.approve(c, alan, b2, 0, d2, a3)


def test_assessment_must_match_batch_version_and_digest(lab: Lab) -> None:
    m1 = lab.bootstrap()
    b, digest = lab.held_batch()
    other, odigest = lab.held_batch()
    a = lab.assess(b, digest, m1)
    rita, alan = lab.who("rita", "reviewer"), lab.who("alan", "approver")
    with connect("ns_release", lab.db) as c:
        with pytest.raises(Forbidden):
            authz.recommend(c, rita, other, 0, odigest, a)  # assessment of another batch
        with pytest.raises(Forbidden):
            authz.recommend(c, rita, b, 0, "f" * 64, a)
        with pytest.raises(Forbidden):
            authz.recommend(c, rita, b, 1, digest, a)
        authz.recommend(c, rita, b, 0, digest, a)
        with pytest.raises(Forbidden):
            authz.approve(c, alan, other, 0, odigest, a)
    with pytest.raises(psycopg.errors.RaiseException, match="not held at this version"):
        with connect("ns_assessment", lab.db) as c, tenant_tx(c, lab.t) as cur:
            cur.execute("SELECT ns_assessment_add(%s, 5, %s, %s, '{}'::jsonb)", (b, digest, m1))


def test_tampered_artifact_file_is_refused(lab: Lab, tmp_path: Path) -> None:
    m1 = lab.bootstrap()
    path = next(p for p in tmp_path.rglob("*") if p.is_file() and p.stat().st_size > 5000)
    path.chmod(0o600)
    path.write_bytes(path.read_bytes().replace(b'"seed":0', b'"seed":9'))
    with connect("ns_release", lab.db) as c, pytest.raises(ArtifactCorrupt):
        registry.load_model(c, lab.t, lab.store, m1)


def test_consistent_but_forged_artifact_cannot_pass_load(lab: Lab) -> None:
    doc = json.loads(lab.data())
    doc["thresholds"]["0.01"] = 1e9  # holds nothing: a release-everything model
    forged = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    m = lab.candidate(data=forged)
    with connect("ns_release", lab.db) as c, pytest.raises(ArtifactRejected):
        registry.load_model(c, lab.t, lab.store, m)


def test_registered_model_content_is_immutable(lab: Lab) -> None:
    m = lab.candidate()
    for sql in ("UPDATE model_artifact SET digest = repeat('a', 64)",
                "UPDATE model_artifact SET proposer = 'someone'", "DELETE FROM model_artifact"):
        with pytest.raises(psycopg.errors.RaiseException):
            lab.world.admin.execute(sql + f" WHERE id = '{m}'")  # type: ignore[call-overload]
    for role in ("ns_release", "ns_assessment", "ns_training"):
        with connect(role, lab.db) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("UPDATE model_artifact SET state = 'champion'")


def spec(lab: Lab, anchor: str) -> dict[str, object]:
    return {"tenant": str(lab.t), "store_root": str(lab.store.root), "anchor_digest": anchor,
            "dsn": dsn("ns_training", lab.db), "seed": 0, "max_fraction": 0.4, "proposer": "trainer"}


def anchor_digest(lab: Lab, m: uuid.UUID) -> str:
    row = lab.world.row("SELECT digest FROM model_artifact WHERE id=%s", m)
    assert row is not None
    return str(row[0])


def test_isolated_training_produces_a_candidate_and_leaves_the_champion(lab: Lab) -> None:
    m1 = lab.bootstrap()
    rig = Rig(lab.db, lab.world)
    rig.t, rig.d = lab.t, lab.d
    for d in lab.stream[230:260]:
        rig.mk(day=d.iso, features=d.f)
    out = runner.launch(spec(lab, anchor_digest(lab, m1)), 8 * 2**30, 120)
    assert out["new_rows"] + out["new_cal_rows"] == 30 and out["new_rows"] == 18
    assert lab.champion() == (m1, 1)
    row = lab.world.row("SELECT state FROM model_artifact WHERE id=%s", out["model"])
    assert row == ("candidate",)


def test_failed_or_slow_training_changes_nothing_and_publication_continues(lab: Lab) -> None:
    m1 = lab.bootstrap()
    sp = spec(lab, anchor_digest(lab, m1))
    with pytest.raises(RuntimeError, match="no new eligible days"):
        runner.launch(sp, 8 * 2**30, 120)
    rig = Rig(lab.db, lab.world)
    rig.t, rig.d = lab.t, lab.d
    for d in lab.stream[230:260]:
        rig.mk(day=d.iso, features=d.f)
    with pytest.raises(RuntimeError, match="failed"):
        runner.launch(sp, 150 * 2**20, 60)  # memory limit too small: the child dies
    with pytest.raises(RuntimeError, match="timed out"):
        runner.launch(sp, 8 * 2**30, 0.2)
    assert lab.champion() == (m1, 1)
    assert lab.world.row("SELECT count(*) FROM model_artifact WHERE tenant_id=%s", lab.t) == (1,)
    # a training run in progress does not block the release path
    b, digest = lab.held_batch()
    res: list[object] = []
    th = threading.Thread(target=lambda: res.append(runner.launch(sp, 8 * 2**30, 120)))
    th.start()
    try:
        assert kernel.approve(connect("ns_release", lab.db), lab.t, b, 0, digest, "alan",
                              lab.world.assessment(lab.t, b, digest)) == 1
        assert th.is_alive(), "training finished before the batch was approved, the test proves nothing"
    finally:
        th.join()
    assert lab.world.row("SELECT state FROM batch WHERE id=%s", b) == ("approved",)
    assert res
