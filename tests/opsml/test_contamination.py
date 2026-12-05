"""E10: a wrong "clean" label cannot poison retraining beyond a written bound.

THE BOUND (also in docs/evidence/contamination-bound-2026-12-05.md). Let A be the number of anchor
training rows and f the adaptation cap (database policy, 0.3 by default, never raised by a caller).
If a verifier marks any number k of faulty days clean:
  1. At most floor(f * A) new rows enter a model, however large k is. They split between history and
     calibration. The anchor rows stay first and unchanged.
  2. The share of poisoned rows in the training history is at most f / (1 + f) (23.1 percent at 0.3).
  3. A challenger that stops holding a protected fault day the champion held is refused by the gate
     (`shadow.compare`, E8). Measured on the development stream: see the second test.
Residual: poison that the shadow window does not contain is not caught by rule 3. Rules 1 and 2 still hold.
"""
import dataclasses

import pytest
from test_adaptation import Scenario, build  # noqa: F401  (also provides the module fixtures)
from test_adaptation import steady  # noqa: F401

from nullshift.training import eligibility
from nullshift.training.artifact import Rows
from nullshift.training.shadow import compare
from opfix import Day


def poison(stream: list[Day], k: int) -> Rows:
    """k wrong-clean days with fault-like features and distinct dates (the view allows one row per date)."""
    return [(f"2031-{i // 28 + 1:02d}-{i % 28 + 1:02d}", {n: v * 10 for n, v in stream[300 + i % 100].f.items()})
            for i in range(k)]


@pytest.mark.parametrize("cap", [0.05, 0.1, 0.3])
@pytest.mark.parametrize("k", [1, 10, 100, 400])
def test_poisoned_rows_never_exceed_the_cap_whatever_the_count(steady: Scenario, cap: float, k: int) -> None:
    bad = poison(steady.stream, k)
    tr, cl = eligibility.adapt(steady.anchor, steady.cal, bad, cap)
    a = len(steady.anchor)
    new_train, new_cal = tr[a:], cl[len(steady.cal):]
    assert tr[:a] == steady.anchor and cl[:len(steady.cal)] == steady.cal  # anchor unchanged and first
    assert len(new_train) + len(new_cal) == min(k, int(cap * a))  # rule 1
    assert {iso for iso, _ in new_train + new_cal} <= {iso for iso, _ in bad}
    assert len(new_train) / len(tr) <= cap / (1 + cap) + 1e-12  # rule 2


def test_poisoned_challenger_is_refused_or_loses_nothing_protected(steady: Scenario) -> None:
    """Real fault days marked clean, 1, 5 and all of them, mixed with the clean adaptation days 400-514.
    Rule 3: the gate passes only when no protected fault day the champion held is lost."""
    faults = [d for d in steady.stream[515:575] if d.fault]
    shadow = [dataclasses.replace(d, protected=d.fault) for d in steady.shadow]
    clean = [(d.iso, d.f) for d in steady.stream[400:515] if d.clean]
    seen: dict[int, bool] = {}
    for k in (1, 5, len(faults)):
        rows = sorted(clean + [(d.iso, d.f) for d in faults[:k]])
        r = compare(steady.champion, steady.challenger(rows), shadow)
        seen[k] = r["passed"]
        assert r["passed"] == (not r["protected_lost"] and not r["reasons"])
        if r["passed"]:
            assert r["challenger"]["fault_held"] >= r["champion"]["fault_held"] and r["protected_lost"] == []
        print(f"poison k={k} of {len(faults)}: passed={r['passed']} champion_held={r['champion']['fault_held']}"
              f" challenger_held={r['challenger']['fault_held']} lost={len(r['protected_lost'])}")
    assert not seen[len(faults)]  # all of them poisoned: the gate refuses the model
