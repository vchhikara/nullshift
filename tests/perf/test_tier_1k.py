"""PERF-01 smoke: the benchmark script runs the real pipeline at 1k rows (two cycles) and reports
every stage. Larger tiers run by hand, see docs/evidence/perf/README.md. This is a smoke test with
loose bounds, not a performance claim."""
import json
import subprocess
import sys
from pathlib import Path

from conftest import ROOT

STAGES = {"hr_fetch", "seal", "hold_and_assess", "approve", "publish", "reconcile"}


def test_one_thousand_rows_two_cycles_through_the_real_pipeline(tmp_path: Path) -> None:
    out = tmp_path / "t.json"
    subprocess.run([sys.executable, str(ROOT / "benchmarks/run_tier.py"), "1000", "--out", str(out)],
                   check=True, cwd=ROOT, capture_output=True, timeout=300)
    r = json.loads(out.read_text())
    assert r["status"] == "ok" and r["rows"] == 1000
    for c in ("A", "B"):
        assert {k[2:] for k in r["stages"] if k.startswith(c + "_")} >= STAGES
        assert r[f"{c}_outcome"]["reconciled"] == 1 and r[f"{c}_outcome"]["uncertain"] == 0
    assert r["B_target_apply_log"] == 2  # the target holds exactly the two approved releases
    assert r["elapsed_s"] < 120 and all(v > 0 for v in r["peak_rss_kb"].values())
