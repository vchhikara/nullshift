# ruff: noqa: F811  (the rig fixture is imported and used as an argument)
"""E1: a scheduled worker polls the mock HR process, seals, assesses and holds. It never releases.
In-process cycles test the logic. Two real worker processes test the lock, the settings and the exit."""
import json
import shutil
import signal
from pathlib import Path

from test_assessed_release import champion, rig  # noqa: F401
from test_worker_e2e import env, start, until

from conftest import SECRETS, connect
from delfix import Rig
from hrfix import org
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
