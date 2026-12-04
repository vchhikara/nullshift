"""Long-run machinery of benchmarks/run_tier.py: pause, resume, checkpoints, guards (2026-12-04).

Real PostgreSQL and the real mock processes, 1k and 10k rows. Each run uses its own pause file
(NS_BENCH_PAUSE), so a test never pauses another run. Test hooks of the script: NS_BENCH_KILL_AT,
NS_BENCH_PAUSE_ON, NS_BENCH_RSS_STOP_KB, NS_BENCH_STALL_S, NS_BENCH_HEARTBEAT_S.
"""
import json
import os
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import pytest

from conftest import ROOT

SCRIPT = str(ROOT / "benchmarks/run_tier.py")


def env_for(tmp: Path, **extra: str) -> dict[str, str]:
    return {**os.environ, "NS_BENCH_PAUSE": str(tmp / "bench.pause"), "NS_BENCH_HEARTBEAT_S": "2", **extra}


def run(tmp: Path, args: list[str], timeout: int = 300, **extra: str) -> subprocess.CompletedProcess[str]:
    # Output goes to files: a kill -9 leaves mock children that would keep a pipe open forever.
    with open(tmp / "out.txt", "w+") as so, open(tmp / "err.txt", "w+") as se:
        p = subprocess.run([sys.executable, SCRIPT, *args], check=False, cwd=ROOT, stdout=so, stderr=se,
                           text=True, timeout=timeout, env=env_for(tmp, **extra))
        so.seek(0)
        se.seek(0)
        return subprocess.CompletedProcess(p.args, p.returncode, so.read(), se.read())


def rid() -> str:
    return "t" + uuid.uuid4().hex[:8]


def content(r: dict[str, Any]) -> dict[str, Any]:
    """What must be equal between two runs. Batch IDs, tenant IDs, `as_of` and so the manifest digest
    differ per run (random UUIDs, clock), so only content digests and counts are compared."""
    out: dict[str, Any] = {}
    for c in ("A", "B"):
        d = r[f"{c}_digests"]
        out[c] = {"canonical": d["canonical_digest"], "diff": d["diff_digest"], "counts": d["diff_counts"],
                  "ledger": r[f"{c}_final"]["ledger"], "state": r[f"{c}_final"]["batch_state"],
                  "op": r[f"{c}_final"]["op_state"], "match": r[f"{c}_final"]["ledger_matches_diff"]}
    return out


@pytest.fixture(scope="module")
def plain(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    tmp = tmp_path_factory.mktemp("plain")
    out = tmp / "r.json"
    p = run(tmp, ["1000", "--run-id", rid(), "--out", str(out)])
    assert p.returncode == 0, p.stderr[-2000:]
    r: dict[str, Any] = json.loads(out.read_text())
    assert r["status"] == "ok" and r["A_final"]["ledger_matches_diff"] and r["B_final"]["ledger_matches_diff"]
    assert r["B_target_apply_log"] == 2
    return r


def test_stall_check_counts_time_since_last_progress() -> None:
    sys.path.insert(0, str(ROOT / "benchmarks"))
    from run_tier import Stall
    s = Stall(1800, now=0.0)
    assert not s.expired(1800.0) and s.expired(1800.1)
    s.touch(1000.0)  # progress resets the clock
    assert not s.expired(2800.0) and s.expired(2800.1)


def test_pause_longer_than_lease_ttl_at_10k(tmp_path: Path) -> None:
    """A pause between two pages and a pause before publish, each over 30 s (the lease TTL). The
    run stays alive, the stall check (10 s here) never fires, and the release is confirmed with
    one effect. No lease is held between stages. The lease only lives inside one publish call and
    the heartbeat of migration 0008 covers it there (tests/safety/test_lease_renewal.py)."""
    out, r_id = tmp_path / "r.json", rid()
    p = subprocess.Popen([sys.executable, SCRIPT, "10000", "--run-id", r_id, "--out", str(out), "--no-b"],
                         cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         env=env_for(tmp_path, NS_BENCH_PAUSE_ON="between pages,before A_publish",
                                     NS_BENCH_STALL_S="10"))
    hb = ROOT / "var" / "bench" / r_id / "heartbeat.log"
    pause = tmp_path / "bench.pause"
    seen = 0
    for _ in range(2):
        t = time.time()
        while not (hb.exists() and any("paused at" in ln for ln in hb.read_text().splitlines()[seen:])):
            assert p.poll() is None and time.time() - t < 120, "no pause"
            time.sleep(0.3)
        assert pause.exists()
        st = run(tmp_path, ["--status", r_id])
        assert "(paused)" in st.stdout, st.stdout
        time.sleep(33)  # longer than the 30 s lease TTL
        run(tmp_path, ["--resume", r_id])  # live and paused: removes the pause file
        assert not pause.exists()
        seen = len(hb.read_text().splitlines())
    _, err = p.communicate(timeout=240)
    assert p.returncode == 0, err[-2000:]
    r = json.loads(out.read_text())
    assert r["status"] == "ok" and r["paused_s"] >= 66
    assert r["A_outcome"]["confirmed"] == 1 and r["A_outcome"]["uncertain"] == 0 and not r["A_outcome"]["refused"]
    assert r["A_final"]["ledger"]["apply_log"] == 1 and r["A_final"]["ledger_matches_diff"]
    assert r["stages"]["A_hr_fetch"] < 10 and r["stages"]["A_publish"] < 60  # paused time is not stage time


KILLS = [("A_seal", "after"), ("A_assess", "after"), ("A_approve", "after"), ("A_publish", "sent"),
         ("A_reconcile", "before"), ("B_seal", "before")]


@pytest.mark.parametrize(("unit", "when"), KILLS)
def test_kill_minus_nine_then_resume_equals_an_uninterrupted_run(
        tmp_path: Path, plain: dict[str, Any], unit: str, when: str) -> None:
    """kill -9 at a chosen point, resume with the same run ID. The result has the same content
    digests and ledger counts as a plain run, and the target never holds a second apply."""
    out, r_id = tmp_path / "r.json", rid()
    p = run(tmp_path, ["1000", "--run-id", r_id, "--out", str(out)], NS_BENCH_KILL_AT=f"{unit}:{when}")
    assert p.returncode == -signal.SIGKILL, p.stderr[-1500:]
    state = json.loads((ROOT / "var/bench" / r_id / "state.json").read_text())
    assert oct((ROOT / "var/bench" / r_id / "state.json").stat().st_mode & 0o777) == "0o600"
    left = [pid for pid, _t in state["meta"].get("procs", {}).values()]
    p2 = run(tmp_path, ["--resume", r_id])
    assert p2.returncode == 0, p2.stderr[-2000:]
    r = json.loads(out.read_text())
    assert r["status"] == "ok" and r["sessions"] == 2
    assert content(r) == content(plain)
    assert r["B_target_apply_log"] == 2
    for pid in left:  # the leftover mock processes of the killed run are gone
        assert not Path(f"/proc/{pid}").exists() or "mock" not in Path(f"/proc/{pid}/cmdline").read_text()
    assert not (ROOT / "var/bench" / r_id).exists()  # a finished run cleans up


def test_crash_after_attempt_before_send_is_never_resent(tmp_path: Path) -> None:
    """kill -9 after the attempt is committed and before the bytes leave: the operation is
    ATTEMPTED. The resume turns it into UNCERTAIN, the readback finds nothing, and the run
    reports blocked. It never sends a second time. A person decides."""
    out, r_id = tmp_path / "r.json", rid()
    p = run(tmp_path, ["1000", "--run-id", r_id, "--out", str(out), "--no-b"], NS_BENCH_KILL_AT="A_publish:unsent")
    assert p.returncode == -signal.SIGKILL
    p2 = run(tmp_path, ["--resume", r_id])
    assert p2.returncode == 3, p2.stderr[-1500:]
    r = json.loads(out.read_text())
    assert r["status"].startswith("blocked") and r["A_outcome"]["uncertain"] == 1
    p3 = run(tmp_path, ["--resume", r_id])  # a second resume must not send either
    assert p3.returncode == 3
    ledger = ROOT / "var/bench" / r_id / "work" / "iga.sqlite"
    import sqlite3
    with sqlite3.connect(f"file:{ledger}?mode=ro", uri=True) as c:
        assert c.execute("SELECT count(*) FROM apply_log").fetchone()[0] == 0
        assert c.execute("SELECT count(*) FROM effect").fetchone()[0] == 0
    run(tmp_path, ["--clean", r_id])
    assert not (ROOT / "var/bench" / r_id).exists()


def test_resume_with_changed_data_is_refused(tmp_path: Path) -> None:
    out, r_id = tmp_path / "r.json", rid()
    p = run(tmp_path, ["1000", "--run-id", r_id, "--out", str(out), "--no-b"], NS_BENCH_KILL_AT="A_assess:before")
    assert p.returncode == -signal.SIGKILL
    assert run(tmp_path, ["2000", "--run-id", r_id]).returncode == 4  # other row count
    state = json.loads((ROOT / "var/bench" / r_id / "state.json").read_text())
    canon = state["res"]["A_digests"]["canonical_digest"]
    files = [f for f in (ROOT / "var/bench" / r_id / "work" / "art").rglob("*") if f.name.startswith(canon)]
    assert files, "artifact file not found"
    files[0].chmod(0o600)  # the store writes read-only files
    files[0].write_bytes(files[0].read_bytes() + b"x")
    p2 = run(tmp_path, ["--resume", r_id])
    assert p2.returncode == 4 and "REFUSED" in p2.stderr and "canonical_digest" in p2.stderr, p2.stderr[-1500:]
    run(tmp_path, ["--clean", r_id])


def test_guard_stop_keeps_the_run_and_it_resumes(tmp_path: Path, plain: dict[str, Any]) -> None:
    out, r_id = tmp_path / "r.json", rid()
    p = run(tmp_path, ["1000", "--run-id", r_id, "--out", str(out)], NS_BENCH_RSS_STOP_KB="150000")
    assert p.returncode == 3, p.stderr[-1500:]
    r = json.loads(out.read_text())
    assert r["status"].startswith("blocked: RSS sum") and r["stage_peak_rss_kb"]
    p2 = run(tmp_path, ["--resume", r_id])
    assert p2.returncode == 0, p2.stderr[-1500:]
    assert content(json.loads(out.read_text())) == content(plain)
