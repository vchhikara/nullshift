"""Integrity recall (family 7) measured per labelled instance through the separate mock HR and the seal.

Each integrity label names a mock fault. The day's observed rows go to the mock HR, the fault is set,
and the seal must refuse. A control without a fault must seal. Dev seeds run always. The hidden second
draw runs when NS_MEASURE_HIDDEN2=<out.json> is set (seeds are private) and writes the evidence file.
"""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ing"))
from test_seal import Env, env  # noqa: F401  (fixture reuse)

from nullshift.ingest.errors import IngestError
from nullshift.twin.config import DEV_SEEDS, make
from nullshift.twin.scenario import simulate

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))


def instances(cfg: object) -> list[tuple[str, list[dict[str, object]]]]:
    out = []
    for od, ls in simulate(cfg):  # type: ignore[arg-type]
        if od.split != "test":
            continue
        out += [(lb.mock_fault, list(od.rows.values())) for lb in ls if lb.kind == "integrity" and lb.mock_fault]
    return out


def measure(env: Env, cfgs: list[object]) -> dict[str, dict[str, int]]:  # noqa: F811
    res: dict[str, dict[str, int]] = {}
    rows0 = next(iter(simulate(cfgs[0])))[0].rows.values()  # type: ignore[arg-type]
    env.hr.publish(list(rows0), page_size=100)
    env.seal(generation=env.hr.publish(list(rows0), page_size=100))  # control: no fault seals
    for c in cfgs:
        for name, rows in instances(c):
            env.hr.publish(rows, page_size=100)
            env.hr.faults(**{name: True})
            r = res.setdefault(name, {"stopped": 0, "n": 0})
            r["n"] += 1
            try:
                env.seal(generation=env.hr.publish(rows, page_size=100))
            except IngestError:
                r["stopped"] += 1
            env.hr.faults()
    return res


def test_integrity_instances_on_dev_seeds_stop_the_seal(env: Env) -> None:  # noqa: F811
    res = measure(env, [make(s) for s in DEV_SEEDS])
    assert res and all(v["stopped"] == v["n"] for v in res.values()), res


@pytest.mark.skipif(not os.environ.get("NS_MEASURE_HIDDEN2"), reason="private seeds, evidence run only")
def test_integrity_instances_on_hidden_second_draw(env: Env) -> None:  # noqa: F811
    from freeze_hidden_2 import configs
    res = measure(env, configs())  # type: ignore[arg-type]
    Path(os.environ["NS_MEASURE_HIDDEN2"]).write_text(json.dumps(res, indent=1))
    assert all(v["stopped"] == v["n"] for v in res.values()), res
