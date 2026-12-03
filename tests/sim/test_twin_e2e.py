"""The twin feeds the real chain: separate mock HR process, seal, diff, integrity (SIM-01, ING)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ing"))
from test_seal import Env, env  # noqa: F401  (fixture reuse)

from nullshift.twin.config import make
from nullshift.twin.scenario import MOCK_FAULTS, simulate


def test_twin_days_seal_diff_and_graph_fault_is_blocked(env: Env) -> None:  # noqa: F811
    days = list(simulate(make(1002, population=300)))
    bad = next(n for n, (_, labs) in enumerate(days)
               if any(lab.kind == "graph_corruption" for lab in labs))
    base, good, faulted = days[bad - 3][0], days[bad - 2][0], days[bad][0]
    env.hr.publish(list(base.rows.values()), page_size=50)
    s = env.seal()
    assert s.blocking == 0
    env.release(s.batch_id, s.manifest_digest)
    # a normal later day: the diff matches the twin's own changes
    env.hr.publish(list(good.rows.values()), page_size=50)
    d = env.seal("delta", from_generation=1, generation=2)
    assert d.blocking == 0
    # a graph-corruption day is flagged by deterministic rules before any score
    env.hr.publish(list(faulted.rows.values()), page_size=50)
    f = env.seal("snapshot", generation=3)
    assert f.blocking > 0


def test_every_integrity_fault_the_twin_names_stops_the_seal(env: Env) -> None:  # noqa: F811
    import pytest

    from nullshift.ingest.errors import IngestError

    rows = list(next(iter(simulate(make(1003, population=100))))[0].rows.values())
    for name in MOCK_FAULTS:
        env.hr.publish(rows, page_size=10)
        env.hr.faults(**{name: True})
        with pytest.raises(IngestError):
            env.seal(generation=env.hr.publish(rows, page_size=10))
        env.hr.faults()
