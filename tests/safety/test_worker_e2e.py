# ruff: noqa: F811
"""GOV-03, GOV-08, SRE-03: the delivery workers as real processes, with the real mock IGA process.

Flow: held batch -> approve (database) -> `python -m nullshift.worker publish` sends it ->
`worker reconcile` reads it back -> both stop on SIGTERM with exit code 0. The independent IGA
ledger is the judge. Secrets are copied into a private folder: no secret is in an argument or in the
environment, and no output contains one.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_push_delivery import clean, rig  # noqa: F401

from conftest import PORT, ROOT, SECRETS
from delfix import Rig


def secrets_dir(rig: Rig, tmp: Path) -> Path:
    d = tmp / "sec"
    d.mkdir(mode=0o700)
    for role in ("ns_publisher", "ns_reconciler"):
        shutil.copy(SECRETS / role, d / role)
    (d / "iga_push_token").write_text(rig.iga.tokens["push"])
    (d / "iga_readback_token").write_text(rig.iga.tokens["readback"])
    (d / "iga_mac_key").write_text(rig.iga.key.hex())
    for f in d.iterdir():
        f.chmod(0o600)
    return d


def env(rig: Rig, tmp: Path, sec: Path, **over: str) -> dict[str, str]:
    e = {k: v for k, v in os.environ.items() if not k.startswith("NS_")}
    e.update({"NS_ARTIFACT_ENCRYPT": "0", "NS_SECRETS": str(sec), "NS_PG_PORT": str(PORT), "NS_REVIEW_DB": rig.db, "NS_IGA_URL": rig.iga.url,
              "NS_ARTIFACTS": str(tmp / "art"), "NS_WORKER_TENANTS": str(rig.tenant), "NS_WORKER_INTERVAL": "0.3",
              "NS_RUN_DIR": str(tmp / "run"), "PYTHONPATH": str(ROOT / "src")})
    e.update(over)
    return e


def start(mode: str, e: dict[str, str]) -> subprocess.Popen[str]:
    return subprocess.Popen([sys.executable, "-m", "nullshift.worker", mode], env=e, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def until(fn, seconds: float = 25.0) -> bool:  # type: ignore[no-untyped-def]
    end = time.time() + seconds
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.2)
    return False


def test_workers_deliver_an_approved_batch_and_stop_cleanly(rig: Rig, tmp_path: Path) -> None:
    sec = secrets_dir(rig, tmp_path)
    e = env(rig, tmp_path, sec)
    b, d, v = rig.held()
    # nothing is sent before the decision
    pub, rec = start("publish", e), start("reconcile", e)
    try:
        time.sleep(1.5)
        assert rig.iga.ledger()["apply_log"] == [], "a worker sent something without an approval"
        rig.approve(b, d, v)
        assert until(lambda: rig.pointers() == (1, 1)), "the batch was not delivered and reconciled"
        assert len(rig.iga.ledger()["apply_log"]) == 1
        for mode in ("publish", "reconcile"):
            ok = subprocess.run([sys.executable, "-m", "nullshift.worker", "check", mode], env=e, text=True,
                                capture_output=True, check=False)
            assert ok.returncode == 0, (mode, ok.stdout, ok.stderr)
            h = tmp_path / "run" / f"worker-{mode}.json"
            assert oct(h.stat().st_mode & 0o777) == "0o600"
            assert json.loads(h.read_text())["consecutive_failures"] == 0
    finally:
        for p in (pub, rec):
            p.send_signal(signal.SIGTERM)
    outs = []
    for p in (pub, rec):
        out, err = p.communicate(timeout=15)
        assert p.returncode == 0, err
        outs.append(out + err)
    text = "\n".join(outs)
    for secret in (rig.iga.tokens["push"], rig.iga.tokens["readback"], rig.iga.key.hex(),
                   (SECRETS / "ns_publisher").read_text().strip(), (SECRETS / "ns_reconciler").read_text().strip()):
        assert secret not in text, "a secret reached the output"
    lines = [json.loads(x) for x in text.splitlines() if x.strip()]
    assert any(x["msg"] == "started" for x in lines) and any(x["msg"] == "stopped" for x in lines)
    assert all("trace_id" in x for x in lines)
    clean(rig)


def test_a_restarted_publisher_does_not_send_again(rig: Rig, tmp_path: Path) -> None:
    sec = secrets_dir(rig, tmp_path)
    e = env(rig, tmp_path, sec)
    b, d, v = rig.held()
    rig.approve(b, d, v)
    for _ in range(3):  # start, deliver, stop, start again, twice more
        p, r = start("publish", e), start("reconcile", e)
        assert until(lambda: rig.pointers() == (1, 1))
        for x in (p, r):
            x.send_signal(signal.SIGTERM)
            x.communicate(timeout=15)
    assert len(rig.iga.ledger()["apply_log"]) == 1
    clean(rig)


@pytest.mark.parametrize("name,over,words", [
    ("no tenants", {"NS_WORKER_TENANTS": ""}, "NS_WORKER_TENANTS"),
    ("bad tenant id", {"NS_WORKER_TENANTS": "nope"}, "NS_WORKER_TENANTS"),
    ("bad interval", {"NS_WORKER_INTERVAL": "0"}, "NS_WORKER_INTERVAL"),
    ("no IGA url", {"NS_IGA_URL": ""}, "NS_IGA_URL"),
    ("bad port", {"NS_PG_PORT": "abc"}, "NS_PG_PORT"),
    ("IGA timeout too long", {"NS_IGA_TIMEOUT": "9999"}, "NS_IGA_TIMEOUT"),
    ("IGA timeout not a number", {"NS_IGA_TIMEOUT": "soon"}, "NS_IGA_TIMEOUT"),
])
def test_bad_settings_stop_the_worker_at_start_with_a_plain_message(rig: Rig, tmp_path: Path, name: str,
                                                                    over: dict[str, str], words: str) -> None:
    e = env(rig, tmp_path, secrets_dir(rig, tmp_path), **over)
    p = start("publish", e)
    _out, err = p.communicate(timeout=20)
    assert p.returncode == 2 and words in err and "Traceback" not in err, (name, err)


def test_a_secret_file_that_others_can_read_is_refused(rig: Rig, tmp_path: Path) -> None:
    sec = secrets_dir(rig, tmp_path)
    (sec / "ns_publisher").chmod(0o644)
    p = start("publish", env(rig, tmp_path, sec))
    _out, err = p.communicate(timeout=20)
    assert p.returncode == 2 and "0600" in err
    assert (SECRETS / "ns_publisher").read_text().strip() not in err


def test_check_reports_a_missing_or_stale_health_file(rig: Rig, tmp_path: Path) -> None:
    e = env(rig, tmp_path, secrets_dir(rig, tmp_path))
    r = subprocess.run([sys.executable, "-m", "nullshift.worker", "check", "publish"], env=e, text=True,
                       capture_output=True, check=False)
    assert r.returncode == 1 and "no readable health file" in r.stdout
    run = tmp_path / "run"
    run.mkdir()
    (run / "worker-publish.json").write_text(json.dumps({"last_cycle": time.time() - 3600, "interval": 5}))
    r = subprocess.run([sys.executable, "-m", "nullshift.worker", "check", "publish"], env=e, text=True,
                       capture_output=True, check=False)
    assert r.returncode == 1 and "seconds ago" in r.stdout
    (run / "worker-publish.json").write_text(json.dumps({"last_cycle": time.time(), "interval": 5,
                                                         "consecutive_failures": 3}))
    r = subprocess.run([sys.executable, "-m", "nullshift.worker", "check", "publish"], env=e, text=True,
                       capture_output=True, check=False)
    assert r.returncode == 1 and "failed in a row" in r.stdout


def test_a_worker_with_the_database_down_keeps_running_and_reports_unhealthy(rig: Rig, tmp_path: Path) -> None:
    """A wrong database port stands for an outage. The loop must not crash, must not send, and must say so."""
    e = env(rig, tmp_path, secrets_dir(rig, tmp_path), NS_PG_PORT="54399")
    p = start("publish", e)
    try:
        h = tmp_path / "run" / "worker-publish.json"
        assert until(lambda: h.exists() and json.loads(h.read_text())["consecutive_failures"] >= 3, 20)
        assert p.poll() is None, "the loop exited"
        r = subprocess.run([sys.executable, "-m", "nullshift.worker", "check", "publish"], env=e, text=True,
                           capture_output=True, check=False)
        assert r.returncode == 1
    finally:
        p.send_signal(signal.SIGTERM)
    _out, err = p.communicate(timeout=15)
    assert p.returncode == 0 and "OperationalError" in err
    assert rig.iga.ledger()["apply_log"] == []


def test_drill_iga_down_sends_nothing_keeps_running_and_delivers_once_after_it_returns(rig: Rig, tmp_path: Path) -> None:
    """The IGA address answers nothing (a stopped service). The batch stays approved and unsent. The
    workers stay alive. When the IGA is back, one start delivers it once."""
    sec = secrets_dir(rig, tmp_path)
    dead = env(rig, tmp_path, sec, NS_IGA_URL="http://127.0.0.1:1")
    b, d, v = rig.held()
    rig.approve(b, d, v)
    pub, rec = start("publish", dead), start("reconcile", dead)
    try:
        hp = tmp_path / "run" / "worker-publish.json"
        assert until(lambda: hp.exists() and json.loads(hp.read_text())["cycles"] >= 3)
        assert pub.poll() is None and rec.poll() is None, "a worker stopped because the IGA is down"
        assert rig.iga.ledger()["apply_log"] == [], "something reached the real IGA through a dead address"
        assert rig.pointers() == (1, 0) and rig.state(b) in ("approved", "publishing")
    finally:
        for p in (pub, rec):
            p.send_signal(signal.SIGTERM)
            p.communicate(timeout=15)
    good = env(rig, tmp_path, sec)
    pub, rec = start("publish", good), start("reconcile", good)
    try:
        assert until(lambda: rig.pointers() == (1, 1)), "the batch was not delivered after the IGA returned"
    finally:
        for p in (pub, rec):
            p.send_signal(signal.SIGTERM)
            p.communicate(timeout=15)
    assert len(rig.iga.ledger()["apply_log"]) == 1
    clean(rig)
