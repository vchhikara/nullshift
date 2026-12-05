# ruff: noqa: F811  (the lab fixture is imported and used as an argument)
"""E3 as a service: `python -m nullshift.worker retrain` as a real process. It proposes a candidate when the
schedule is due, never promotes, and stops cleanly. With no new eligible days it proposes nothing more."""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from rig import Rig
from test_lifecycle import Lab, lab  # noqa: F401

from conftest import PORT, ROOT, SECRETS


def worker(lab: Lab, tmp: Path, **over: str) -> subprocess.Popen[str]:
    sec = tmp / "sec"
    sec.mkdir(mode=0o700, exist_ok=True)
    for role in ("ns_assessment", "ns_training"):
        shutil.copy(SECRETS / role, sec / role)
        (sec / role).chmod(0o600)
    e = {k: v for k, v in os.environ.items() if not k.startswith("NS_")}
    e.update({"NS_ARTIFACT_ENCRYPT": "0", "NS_SECRETS": str(sec), "NS_PG_PORT": str(PORT), "NS_REVIEW_DB": lab.db, "NS_ARTIFACTS": str(lab.store.root),
              "NS_WORKER_TENANTS": str(lab.t), "NS_RETRAIN_INTERVAL": "1", "NS_RETRAIN_EVERY_DAYS": "0.000001",
              "NS_RETRAIN_MIN_DAYS": "0.000001", "NS_RETRAIN_TIMEOUT": "120", "NS_RUN_DIR": str(tmp / "run"),
              "PYTHONPATH": str(ROOT / "src")})
    e.update(over)
    return subprocess.Popen([sys.executable, "-m", "nullshift.worker", "retrain"], env=e, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def models(lab: Lab) -> int:
    return int(lab.world.row("SELECT count(*) FROM model_artifact WHERE tenant_id=%s", lab.t)[0])  # type: ignore[index]


def test_the_retrain_worker_proposes_one_candidate_and_never_promotes(lab: Lab, tmp_path: Path) -> None:
    m1 = lab.bootstrap()
    rig = Rig(lab.db, lab.world)
    rig.t, rig.d = lab.t, lab.d
    for d in lab.stream[230:260]:
        rig.mk(day=d.iso, features=d.f)
    p = worker(lab, tmp_path)
    try:
        end = time.time() + 120
        while models(lab) < 2 and time.time() < end:
            time.sleep(0.5)
        assert models(lab) == 2, "no candidate was proposed"
        h = tmp_path / "run" / "worker-retrain.json"
        c0 = json.loads(h.read_text())["cycles"] if h.exists() else 0
        end = time.time() + 60
        while time.time() < end and (not h.exists() or json.loads(h.read_text())["cycles"] < c0 + 2):
            time.sleep(0.5)  # later cycles: the schedule is due, but there are no new eligible days
        ok = subprocess.run([sys.executable, "-m", "nullshift.worker", "check", "retrain"],
                            env={**os.environ, "NS_RUN_DIR": str(tmp_path / "run")}, text=True, capture_output=True, check=False)
        assert ok.returncode == 0, ok.stdout + ok.stderr
    finally:
        p.send_signal(signal.SIGTERM)
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0, err
    assert models(lab) == 2 and lab.champion() == (m1, 1)
    assert lab.world.row("SELECT state FROM model_artifact WHERE tenant_id=%s AND id<>%s", lab.t, m1) == ("candidate",)
    assert SECRETS.joinpath("ns_training").read_text().strip() not in out + err


def test_bad_retrain_settings_stop_the_worker_at_start(lab: Lab, tmp_path: Path) -> None:
    p = worker(lab, tmp_path, NS_RETRAIN_MIN_DAYS="9", NS_RETRAIN_EVERY_DAYS="3")
    _out, err = p.communicate(timeout=30)
    assert p.returncode == 2 and "NS_RETRAIN_MIN_DAYS" in err and "Traceback" not in err
