# ruff: noqa: F811  (the rig fixture is imported and used as an argument)
"""E1: a scheduled worker polls the mock HR process, seals, assesses and holds. It never releases.
In-process cycles test the logic. Two real worker processes test the lock, the settings and the exit."""
import json
import shutil
import signal
from pathlib import Path

from test_assessed_release import champion, rig  # noqa: F401
from test_single_privileged_change import approved_base
from test_worker_e2e import env, start, until

from conftest import SECRETS, connect
from delfix import Rig
from hrfix import org
from nullshift.control.release import tenant_tx
from nullshift.detect.features import digest
from nullshift.ingest.hr_client import HrClient, Limits
from nullshift.worker import ingest_once
from opfix import Day


def cycle(rig: Rig, hr: HrClient | None = None) -> dict[str, int]:
    return ingest_once(lambda: connect("ns_ingestion", rig.db), lambda: connect("ns_assessment", rig.db),
                       rig.store, hr or rig.hr.client(), [rig.tenant])


def states(rig: Rig) -> list[str]:
    return [r[0] for r in rig.world.admin.execute("SELECT state FROM batch WHERE tenant_id=%s ORDER BY created_at",
                                                  (rig.tenant,)).fetchall()]


def nothing_released(rig: Rig) -> None:
    assert rig.world.row("SELECT count(*) FROM decision WHERE tenant_id=%s", rig.tenant) == (0,)
    assert rig.world.row("SELECT count(*) FROM outbox WHERE tenant_id=%s", rig.tenant) == (0,)
    assert rig.iga.ledger()["apply_log"] == []


def secrets(rig: Rig, tmp_path: Path) -> Path:
    sec = tmp_path / "sec"
    sec.mkdir(mode=0o700)
    for role in ("ns_ingestion", "ns_assessment"):
        shutil.copy(SECRETS / role, sec / role)
    (sec / "hr_token").write_text(rig.hr.token)
    for f in sec.iterdir():
        f.chmod(0o600)
    return sec


def test_a_cycle_seals_assesses_and_holds_a_new_generation_once(rig: Rig, stream: list[Day]) -> None:
    champion(rig, stream)
    rig.hr.publish(org(8), page_size=3)
    first = cycle(rig)
    assert first["sealed"] == 1 and first["held"] == 1 and first["busy"] == 0 and first["refused"] == 0
    assert states(rig) == ["held"]
    again = cycle(rig)  # same generation: no second batch
    assert again["sealed"] == 0 and again["held"] == 0 and states(rig) == ["held"]
    rows = org(8)
    rows[3] = {**rows[3], "title": "Engineer L2"}
    rig.hr.publish(rows, page_size=3)
    assert cycle(rig)["sealed"] == 1
    assert len(states(rig)) == 2
    nothing_released(rig)


def test_without_a_champion_the_batch_waits_sealed_and_is_held_when_one_exists(rig: Rig, stream: list[Day]) -> None:
    rig.hr.publish(org(8), page_size=3)
    r = cycle(rig)
    assert r["sealed"] == 1 and r["held"] == 0 and r["waiting"] == 1 and states(rig) == ["sealed"]
    champion(rig, stream)
    r = cycle(rig)
    assert r["sealed"] == 0 and r["held"] == 1 and states(rig) == ["held"]
    nothing_released(rig)


def test_a_second_copy_skips_a_tenant_whose_lock_is_taken(rig: Rig, stream: list[Day]) -> None:
    champion(rig, stream)
    rig.hr.publish(org(8), page_size=3)
    other = connect("ns_ingestion", rig.db)  # stands for the first copy, mid-cycle
    try:
        assert other.execute("SELECT pg_try_advisory_lock(hashtext('ns-ingest'), hashtext(%s))",
                             (str(rig.tenant),)).fetchone()[0]  # type: ignore[index]
        r = cycle(rig)
        assert r["busy"] == 1 and r["sealed"] == 0 and states(rig) == []
    finally:
        other.close()  # a crash or a stop frees the lock
    assert cycle(rig)["held"] == 1


def test_a_refused_source_is_recorded_and_seals_nothing(rig: Rig, stream: list[Day]) -> None:
    champion(rig, stream)
    rig.hr.publish(org(8), page_size=3)
    bad = HrClient(rig.hr.url, "wrong-token", "hr-1", "employees", Limits(retries=0))
    r = cycle(rig, bad)
    assert r["refused"] == 1 and r["sealed"] == 0 and states(rig) == []
    assert rig.world.row("SELECT count(*) FROM audit_log WHERE tenant_id=%s AND event='seal_refused'", rig.tenant) == (1,)


def test_two_worker_processes_poll_hr_hold_one_batch_and_release_nothing(rig: Rig, stream: list[Day], tmp_path: Path) -> None:
    champion(rig, stream)
    rig.hr.publish(org(8), page_size=3)
    sec = secrets(rig, tmp_path)
    e = env(rig, tmp_path, sec, NS_HR_URL=rig.hr.url, NS_HR_SOURCE="hr-1", NS_HR_DOMAIN="employees")
    a, b = start("ingest", e), start("ingest", e)
    try:
        assert until(lambda: states(rig) == ["held"]), "no batch was held"
        h = tmp_path / "run" / "worker-ingest.json"
        assert until(lambda: h.exists() and json.loads(h.read_text())["cycles"] >= 3)
        assert states(rig) == ["held"]  # more cycles, the same single batch
    finally:
        for p in (a, b):
            p.send_signal(signal.SIGTERM)
    for p in (a, b):
        out, err = p.communicate(timeout=20)
        assert p.returncode == 0, err
        assert rig.hr.token not in out + err
    nothing_released(rig)


def test_ingest_settings_are_checked_at_start(rig: Rig, tmp_path: Path) -> None:
    p = start("ingest", env(rig, tmp_path, secrets(rig, tmp_path), NS_HR_URL="ftp://hr"))
    _out, err = p.communicate(timeout=20)
    assert p.returncode == 2 and "NS_HR_URL" in err and "Traceback" not in err


def latest_evidence(rig: Rig) -> dict:  # type: ignore[type-arg]
    return rig.world.row("SELECT evidence FROM assessment WHERE tenant_id=%s ORDER BY id DESC LIMIT 1", rig.tenant)[0]  # type: ignore[index,no-any-return]


def retitle(rig: Rig, ids: list[int]) -> None:
    rows = org(8)
    for i in ids:
        rows[i] = {**rows[i], "title": "Engineer L2"}
    rig.hr.publish(rows, page_size=3)


def test_a_cycle_advances_the_saved_state_after_a_batch_is_reconciled_and_labelled(rig: Rig, stream: list[Day]) -> None:
    approved_base(rig, stream)  # base batch: held, recommended, approved, published, reconciled
    rig.world.admin.execute("INSERT INTO training_policy (tenant_id, label_delay) VALUES (%s, '0 seconds')", (rig.tenant,))
    count = lambda: rig.world.row("SELECT count(*) FROM scoring_state WHERE tenant_id=%s", rig.tenant)
    r = cycle(rig)  # no label yet: the database refuses, the state stays
    assert r["advanced"] == 0 and count() == (0,)
    b = rig.world.row("SELECT id FROM batch WHERE tenant_id=%s AND state='reconciled'", rig.tenant)[0]  # type: ignore[index]
    rig.world.admin.execute("INSERT INTO training_label (tenant_id, batch_id, status, method, verifier)"
                            " VALUES (%s,%s,'verified_clean','human_check','vera')", (rig.tenant, b))
    assert cycle(rig)["advanced"] == 1 and count() == (1,)
    assert rig.world.row("SELECT batch_id FROM scoring_state WHERE tenant_id=%s", rig.tenant) == (b,)
    assert cycle(rig)["advanced"] == 0 and count() == (1,)  # nothing new: no second row


def test_a_plan_on_record_reaches_the_evidence_and_covers_the_changes(rig: Rig, stream: list[Day]) -> None:
    """A3: HR plan feed -> manifest key `plans` -> assess. Three people get a new title. A plan names exactly them."""
    approved_base(rig, stream)
    retitle(rig, [3, 4, 5])
    plan = {"plan_id": "P1", "scope_digest": digest(["e3", "e4", "e5"]), "size": 3, "note": "not kept"}
    rig.hr._c("POST", "/_control/plans", json={"date": "2026-01-02", "plans": [plan]})
    assert cycle(rig)["held"] == 1
    ev = latest_evidence(rig)
    assert ev["authorization"]["plans"] == [{"plan_id": "P1", "scope_digest": plan["scope_digest"], "size": 3}]
    assert sorted(ev["impact"]["plan_covered"]) == ["e3", "e4", "e5"]
    man = rig.world.row("SELECT manifest_text FROM batch_manifest WHERE tenant_id=%s ORDER BY source_generation DESC LIMIT 1", rig.tenant)[0]  # type: ignore[index]
    assert json.loads(man)["plans"] == ev["authorization"]["plans"]


def test_no_plan_gives_an_empty_list_and_a_wrong_digest_covers_nothing(rig: Rig, stream: list[Day]) -> None:
    approved_base(rig, stream)
    retitle(rig, [3, 4, 5])
    assert cycle(rig)["held"] == 1
    ev = latest_evidence(rig)
    assert ev["authorization"]["plans"] == [] and ev["impact"]["plan_covered"] == []
    assert json.loads(rig.world.row("SELECT manifest_text FROM batch_manifest WHERE tenant_id=%s ORDER BY source_generation DESC LIMIT 1", rig.tenant)[0])["plans"] == []  # type: ignore[index]


def test_a_plan_that_does_not_match_the_changes_covers_nothing(rig: Rig, stream: list[Day]) -> None:
    approved_base(rig, stream)
    retitle(rig, [3, 4, 5])
    rig.hr._c("POST", "/_control/plans", json={"date": "2026-01-02", "plans": [
        {"plan_id": "P2", "scope_digest": digest(["e1", "e2"]), "size": 2}]})
    assert cycle(rig)["held"] == 1
    ev = latest_evidence(rig)
    assert len(ev["authorization"]["plans"]) == 1 and ev["impact"]["plan_covered"] == []


def test_the_plan_feed_needs_the_same_credential_as_the_data(rig: Rig) -> None:
    import httpx
    assert httpx.get(rig.hr.url + "/v1/plans", params={"date": "2026-01-02"}, timeout=5).status_code == 401
    bad = HrClient(rig.hr.url, "wrong-token", "hr-1", "employees", Limits(retries=0))
    import pytest

    from nullshift.ingest.errors import SourceUnavailable
    with pytest.raises(SourceUnavailable):
        bad.fetch_plans("2026-01-02")
    assert rig.hr.client().fetch_plans("2026-01-02") == []


def test_a_promotion_makes_the_next_cycle_reassess_the_held_batch(rig: Rig, stream: list[Day]) -> None:
    """Residual of E4: after a promotion the held batch has a stale assessment. The cycle scores it again."""
    from test_assessed_release import model_bytes, who

    from nullshift.auth import models as amodels
    from nullshift.training import registry

    m1 = champion(rig, stream)
    rig.hr.publish(org(8), page_size=3)
    assert cycle(rig)["held"] == 1
    b = rig.world.row("SELECT id, version, candidate_digest FROM batch WHERE tenant_id=%s", rig.tenant)
    assert b is not None
    old = latest_evidence_row(rig)
    def current(a: int) -> bool:  # the release login, with the tenant set (row security)
        with connect("ns_release", rig.db) as c, tenant_tx(c, rig.tenant) as cur:
            cur.execute("SELECT ns_assessment_current(%s, %s, %s, %s) AS ok", (a, *b))
            return bool(cur.fetchone()["ok"])  # type: ignore[index]

    assert current(old[0]) is True and old[1] == m1  # current before the promotion
    assert cycle(rig)["reassessed"] == 0  # nothing changed yet: no extra assessment
    with connect("ns_training", rig.db) as c:
        m2 = registry.register(c, rig.tenant, rig.store, model_bytes(stream, 1), "trainer")
    with connect("ns_assessment", rig.db) as c:
        registry.record_gate(c, rig.tenant, rig.store, m2, True, b"{}")
    with connect("ns_release", rig.db) as c:
        amodels.promote(c, who(rig, "mia", "model_approver"), m2, 1)
    assert current(old[0]) is False  # stale: another model is champion
    assert cycle(rig)["reassessed"] == 1
    new = latest_evidence_row(rig)
    assert new[0] > old[0] and new[1] == m2
    assert current(old[0]) is False and current(new[0]) is True
    assert cycle(rig)["reassessed"] == 0  # and not again
    nothing_released(rig)


def latest_evidence_row(rig: Rig) -> tuple:  # type: ignore[type-arg]
    r = rig.world.row("SELECT id, model_id FROM assessment WHERE tenant_id=%s ORDER BY id DESC LIMIT 1", rig.tenant)
    assert r is not None
    return r
