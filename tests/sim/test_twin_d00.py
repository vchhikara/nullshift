"""Generator defect: a rehired staff member of department D00 crashed `pick_manager` (KeyError 'D00').

D00 holds only the root. Staff moved there (managers_by_dept lists the root) lose their manager when they
leave. At the rehire no one can manage them and `heads` has no entry for D00. The fix falls back to the root.
Seeds that never reach this path must give the same bytes as before the fix.
"""
import json

from nullshift.twin import scenario
from nullshift.twin.config import make
from nullshift.twin.org import Org
from nullshift.twin.scenario import run_digest, simulate, streams

GOLDEN = {  # run_digest of the code before the fix
    (1002, 300): "d68697ac2ab0207382d4ec3057c230807c16e76f791426c0e3f6e11c147b1ed1",
    (1001, 1000): "83e82fadd2dccb3d827cc02378c45201a014e5f5f68542c81ecb3a8e90d36665",
}


def test_pick_manager_for_the_root_department_falls_back_to_the_root() -> None:
    pop, routine, plans, _c, _l = streams(1002)
    org = Org(make(1002, population=300), pop, routine, plans)
    root = next(iter(org.rows))
    assert org.rows[root]["department"] == "D00"
    assert org.pick_manager("D00", 3, avoid=root) == root  # no candidate: this used to raise KeyError


def test_seed_3004_variant_b_runs_all_days(tmp_path, monkeypatch) -> None:
    cfg = make(3004, "B")
    fp = json.loads(scenario.FIXTURE.read_text())
    fp["configs"].append(cfg.digest())
    (tmp_path / "fp.json").write_text(json.dumps(fp))
    monkeypatch.setattr(scenario, "FIXTURE", tmp_path / "fp.json")
    assert sum(1 for _ in simulate(cfg)) == cfg.days  # crashed on day 555 before the fix


def test_seeds_that_worked_keep_their_bytes() -> None:
    for (seed, pop), want in GOLDEN.items():
        assert run_digest(make(seed, population=pop)) == want, (seed, pop)
