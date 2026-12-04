"""REV-WIRE: one batch from the separate mock HR process, sealed, assessed by the champion model,
recommended and approved through the authorized path, published to the separate mock IGA and
reconciled. The ledger holds the effect only after the decision that names the assessment."""
import uuid
from pathlib import Path

import pytest

from conftest import World, connect
from delfix import Rig, model_invariants, unapproved_effects
from hrfix import MockHr, org
from igafix import MockIga
from nullshift.auth import models as amodels
from nullshift.auth import release as authz
from nullshift.auth.release import Forbidden
from nullshift.control.release import Refused
from nullshift.ingest.seal import seal
from nullshift.review.assess import assess, hold_and_assess, reassess_held
from nullshift.training import artifact, registry
from nullshift.training.gate import run_gate
from nullshift.training.shadow import Day as ShadowDay
from opfix import Day
from secfix import Idp

idp = Idp()


@pytest.fixture
def rig(db: str, world: World, hr: MockHr, iga: MockIga, tmp_path: Path) -> Rig:
    return Rig(db, world, hr, iga, tmp_path / "art")


def who(rig: Rig, sub: str, *roles: str):  # type: ignore[no-untyped-def]
    return idp.verifier().verify(idp.token(sub, rig.tenant, [rig.domain], list(roles)))


def model_bytes(stream: list[Day], seed: int = 0) -> bytes:
    return artifact.build([(d.iso, d.f) for d in stream[:150]],
                          [(d.iso, d.f) for d in stream[150:230] if d.clean], seed)


def champion(rig: Rig, stream: list[Day]) -> uuid.UUID:
    with connect("ns_training", rig.db) as c:
        m = registry.register(c, rig.tenant, rig.store, model_bytes(stream), "trainer")
    with connect("ns_release", rig.db) as c:
        amodels.bootstrap(c, who(rig, "mia", "model_approver"), m)
    return m


def sealed(rig: Rig) -> uuid.UUID:
    rig.hr.publish(org(8), page_size=3)
    f = rig.hr.client().fetch("snapshot")
    with connect("ns_ingestion", rig.db) as c:
        return seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1", f).batch_id


def test_seal_assess_recommend_approve_publish_ledger_effect(rig: Rig, stream: list[Day]) -> None:
    m = champion(rig, stream)
    b = sealed(rig)
    with connect("ns_assessment", rig.db) as c:
        v, a = hold_and_assess(c, rig.store, rig.tenant, b)
    digest = rig.world.row("SELECT manifest_digest FROM batch_manifest WHERE batch_id=%s", b)[0]  # type: ignore[index]
    ev = rig.world.row("SELECT evidence FROM assessment WHERE id=%s", a)[0]  # type: ignore[index]
    assert ev["model"] and ev["impact"]["status"] == "ok" and len(ev["impact"]["effects"]) == 8
    with connect("ns_release", rig.db) as c:
        with pytest.raises(Forbidden):  # no recommendation yet
            authz.approve(c, who(rig, "alan", "approver"), b, v, digest, a)
        authz.recommend(c, who(rig, "rita", "reviewer"), b, v, digest, a)
        assert authz.approve(c, who(rig, "alan", "approver"), b, v, digest, a) == 1
    assert rig.world.row("SELECT assessment_id FROM decision WHERE batch_id=%s", b) == (a,)
    assert rig.world.row("SELECT model_id FROM assessment WHERE id=%s", a) == (m,)
    p, r = rig.deliver()
    assert (p.confirmed, r.reconciled) == (1, 1)
    assert len(rig.iga.ledger()["apply_log"]) == 1 and rig.pointers() == (1, 1)
    assert unapproved_effects(rig.world, rig.iga) == []
    model_invariants(rig.world, rig.iga, rig.tenant)


def test_no_champion_means_no_assessment_and_no_release(rig: Rig) -> None:
    b = sealed(rig)
    with connect("ns_assessment", rig.db) as c, pytest.raises(Refused, match="no champion"):
        hold_and_assess(c, rig.store, rig.tenant, b)
    assert rig.world.row("SELECT state FROM batch WHERE id=%s", b) == ("sealed",)
    assert rig.iga.ledger()["apply_log"] == []


def test_gate_records_the_shadow_result_in_the_registry(rig: Rig, stream: list[Day]) -> None:
    champion(rig, stream)
    store = rig.store
    with connect("ns_training", rig.db) as c:
        m2 = registry.register(c, rig.tenant, store, model_bytes(stream, 1), "trainer")
    days = [ShadowDay(d.iso, d.f, d.fault) for d in stream[515:575]]
    with connect("ns_assessment", rig.db) as c:
        rep = run_gate(c, rig.tenant, store, m2, days)
    state = rig.world.row("SELECT state, gate_digest FROM model_artifact WHERE id=%s", m2)
    assert state is not None and state[0] == ("shadow_passed" if rep["passed"] else "shadow_failed")
    assert state[1] is not None


def test_promotion_makes_the_assessment_stale_and_a_new_one_approves(rig: Rig, stream: list[Day]) -> None:
    m1 = champion(rig, stream)
    b = sealed(rig)
    with connect("ns_assessment", rig.db) as c:
        v, a1 = hold_and_assess(c, rig.store, rig.tenant, b)
    with connect("ns_training", rig.db) as c:
        m2 = registry.register(c, rig.tenant, rig.store, model_bytes(stream, 1), "trainer")
    with connect("ns_assessment", rig.db) as c:
        registry.record_gate(c, rig.tenant, rig.store, m2, True, b"{}")
    with connect("ns_release", rig.db) as c:
        assert amodels.promote(c, who(rig, "mia", "model_approver"), m2, 1) == 2
    digest = rig.world.row("SELECT manifest_digest FROM batch_manifest WHERE batch_id=%s", b)[0]  # type: ignore[index]
    with connect("ns_release", rig.db) as c:
        with pytest.raises(Forbidden, match="stale"):
            authz.recommend(c, who(rig, "rita", "reviewer"), b, v, digest, a1)
    with connect("ns_assessment", rig.db) as c:
        v2, a2 = assess(c, rig.store, rig.tenant, b)
    assert v2 == v and a2 != a1
    assert rig.world.row("SELECT model_id FROM assessment WHERE id=%s", a2) == (m2,) and m1 != m2
    with connect("ns_release", rig.db) as c:
        authz.recommend(c, who(rig, "rita", "reviewer"), b, v, digest, a2)
        assert authz.approve(c, who(rig, "alan", "approver"), b, v, digest, a2) == 1


def test_reassess_held_after_promotion_and_rollback_skips_other_states(rig: Rig, stream: list[Day]) -> None:
    m1 = champion(rig, stream)
    b1 = sealed(rig)
    with connect("ns_assessment", rig.db) as c:
        v1, a1 = hold_and_assess(c, rig.store, rig.tenant, b1)
    with connect("ns_ingestion", rig.db) as c:  # a second batch that stays only sealed
        rig.hr.publish(org(8), page_size=3)
        sealed_only = seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1",
                           rig.hr.client().fetch("snapshot")).batch_id
    with connect("ns_training", rig.db) as c:
        m2 = registry.register(c, rig.tenant, rig.store, model_bytes(stream, 1), "trainer")
    with connect("ns_assessment", rig.db) as c:
        registry.record_gate(c, rig.tenant, rig.store, m2, True, b"{}")
    with connect("ns_release", rig.db) as c:
        amodels.promote(c, who(rig, "mia", "model_approver"), m2, 1)
    with connect("ns_assessment", rig.db) as c:
        done, failed = reassess_held(c, rig.store, rig.tenant)
    assert failed == [] and [d[0] for d in done] == [b1] and done[0][1] == v1 and done[0][2] != a1
    assert rig.world.row("SELECT model_id FROM assessment WHERE id=%s", done[0][2]) == (m2,)
    assert rig.world.row("SELECT state FROM batch WHERE id=%s", sealed_only) == ("sealed",)
    with connect("ns_release", rig.db) as c:  # rollback to m1, then every held batch is stale again
        amodels.rollback(c, who(rig, "mia", "model_approver"), m1, 2)
    with connect("ns_assessment", rig.db) as c:
        done2, failed2 = reassess_held(c, rig.store, rig.tenant)
    assert failed2 == [] and rig.world.row("SELECT model_id FROM assessment WHERE id=%s", done2[0][2]) == (m1,)


def test_reassess_collects_a_failure_and_continues(rig: Rig, stream: list[Day]) -> None:
    champion(rig, stream)
    b = sealed(rig)
    with connect("ns_assessment", rig.db) as c:
        hold_and_assess(c, rig.store, rig.tenant, b)

    class Broken:  # a store whose reads fail (for example a lost disk)
        def get(self, tenant: uuid.UUID, digest: str) -> bytes:
            raise OSError("disk gone")

    with connect("ns_assessment", rig.db) as c:
        done, failed = reassess_held(c, Broken(), rig.tenant)  # type: ignore[arg-type]
    assert done == [] and len(failed) == 1 and failed[0][0] == b and "disk gone" in failed[0][1]
    assert rig.world.row("SELECT state FROM batch WHERE id=%s", b) == ("held",)


def test_reassess_one_failing_batch_does_not_stop_the_other(rig: Rig, stream: list[Day]) -> None:
    champion(rig, stream)
    b1 = sealed(rig)
    with connect("ns_assessment", rig.db) as c:
        hold_and_assess(c, rig.store, rig.tenant, b1)
    rig.hr.publish(org(9), page_size=3)  # another generation, a second held batch
    with connect("ns_ingestion", rig.db) as c:
        b2 = seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1",
                  rig.hr.client().fetch("snapshot")).batch_id
    with connect("ns_assessment", rig.db) as c:
        hold_and_assess(c, rig.store, rig.tenant, b2)
    bad = rig.world.row("SELECT canonical_digest FROM batch_manifest WHERE batch_id=%s", b2)[0]  # type: ignore[index]

    class FailsForOne:  # reads fail for the second batch's payload only
        def get(self, tenant: uuid.UUID, digest: str) -> bytes:
            if digest == bad:
                raise OSError("lost file")
            return rig.store.get(tenant, digest)

    with connect("ns_assessment", rig.db) as c:
        done, failed = reassess_held(c, FailsForOne(), rig.tenant)  # type: ignore[arg-type]
    assert [d[0] for d in done] == [b1] and [f[0] for f in failed] == [b2]
    assert rig.world.row("SELECT count(*) FROM batch WHERE state='held' AND tenant_id=%s", rig.tenant) == (2,)


def test_the_real_assessment_producer_never_emits_a_person_name(rig: Rig, stream: list[Day]) -> None:
    """Names exist only in the demo seed. A real HR feed has no name field, and the producer must not invent one."""
    champion(rig, stream)
    b = sealed(rig)
    with connect("ns_assessment", rig.db) as c:
        _v, a = hold_and_assess(c, rig.store, rig.tenant, b)
    ev = rig.world.row("SELECT evidence FROM assessment WHERE id=%s", a)[0]  # type: ignore[index]

    def keys(x: object) -> set[str]:
        if isinstance(x, dict):
            return set(x) | {k for v in x.values() for k in keys(v)}
        return {k for v in x for k in keys(v)} if isinstance(x, list) else set()
    assert ev["changes"], "the test needs changes to check"
    assert not keys(ev) & {"name", "full_name", "display_name", "first_name", "last_name"}, keys(ev)
