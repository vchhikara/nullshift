# ruff: noqa: F811
"""G2: the real publisher worker under the service memory limit (systemd scope, MemoryMax=512M) with a big batch.

Skipped unless NS_G2_ROWS is set (it takes minutes). Evidence run: NS_G2_ROWS=100000 and NS_G2_OUT=<file>.
The test seals a batch of that many rows in the test process, approves it, then starts `worker publish` in a
memory-limited scope and waits for delivery. It records the worker's highest RSS and the result. The pass
condition is that the batch is delivered and reconciled inside the limit. A kill by the limit fails the test
and the output file says so."""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "safety"))  # reuse the worker test helpers
from test_push_delivery import rig  # noqa: F401
from test_worker_e2e import env, secrets_dir, start, until

from conftest import connect
from delfix import Rig
from hrfix import org
from nullshift.ingest.hr_client import Limits
from nullshift.ingest.seal import hold_for_review, seal

ROWS = int(os.environ.get("NS_G2_ROWS", "0"))
LIMIT = os.environ.get("NS_G2_LIMIT", "512M")


def rss_kb(pid: int) -> int:
    try:
        for ln in Path(f"/proc/{pid}/status").read_text().splitlines():
            if ln.startswith("VmHWM:"):
                return int(ln.split()[1])
    except OSError:
        pass
    return 0


@pytest.mark.skipif(ROWS == 0, reason="set NS_G2_ROWS to run (takes minutes)")
def test_publisher_delivers_a_big_batch_inside_the_memory_limit(rig: Rig, tmp_path: Path) -> None:
    rig.hr.publish(org(ROWS), page_size=5000)
    f = rig.hr.client(Limits(retries=2, timeout_s=120)).fetch("snapshot")
    with connect("ns_ingestion", rig.db) as c:
        s = seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1", f)
    del f
    with connect("ns_assessment", rig.db) as c:
        v = hold_for_review(c, rig.tenant, s.batch_id)
    rig.approve(s.batch_id, s.manifest_digest, v)
    e = env(rig, tmp_path, secrets_dir(rig, tmp_path), NS_IGA_TIMEOUT="300", NS_ARTIFACTS=str(tmp_path / "art"))
    cmd = ["systemd-run", "--user", "--scope", "--quiet", "-p", f"MemoryMax={LIMIT}", "-p", "MemorySwapMax=0", "--",
           sys.executable, "-m", "nullshift.worker", "publish"]
    t0 = time.time()
    pub = subprocess.Popen(cmd, env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    peak = 0
    rec = None
    try:
        while time.time() - t0 < 3600 and pub.poll() is None:
            peak = max(peak, rss_kb(pub.pid))
            if rig.world.row("SELECT state FROM operation WHERE tenant_id=%s", rig.tenant) == ("CONFIRMED",):
                break
            time.sleep(0.2)
        rec = start("reconcile", e)
        delivered = until(lambda: rig.pointers() == (1, 1), 600)
    finally:
        for p in (pub, rec):
            if p is not None and p.poll() is None:
                p.send_signal(signal.SIGTERM)
    applied = rig.iga.ledger()["apply_log"]
    created = sum(a["created"] for a in applied)
    killed = pub.poll() not in (None, 0)
    result = {"rows": ROWS, "limit": LIMIT, "publisher_peak_rss_mib": round(peak / 1024), "seconds": round(time.time() - t0),
              "effects_created_in_target": created, "delivered_and_reconciled": delivered, "publisher_exit": pub.poll(), "killed_by_limit": killed}
    if out := os.environ.get("NS_G2_OUT"):
        Path(out).write_text(json.dumps(result, indent=1))
    assert delivered and not killed and created == ROWS, result
