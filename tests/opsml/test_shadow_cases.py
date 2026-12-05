"""E8: the shadow gate compares fault families, severity and protected cases, not totals only.
The models here are stubs that hold a fixed set of days, so each test names exactly what is lost."""
from typing import Any

from nullshift.training.shadow import Day, compare


class Stub:
    def __init__(self, held: set[str]) -> None:
        self.held = held

    def hold(self, iso: str, f: dict[str, float], budget: float = 0.01) -> bool:
        return iso in self.held


NORMAL = [Day(f"2025-01-{i:02d}", {}, False) for i in range(1, 31)]
FAULTS = [Day("2025-02-01", {}, True, "bulk", "severe", True), Day("2025-02-02", {}, True, "bulk", "severe"),
          Day("2025-02-03", {}, True, "privileged", "moderate"), Day("2025-02-04", {}, True, "privileged", "moderate")]
DAYS = NORMAL + FAULTS


def run(champion: set[str], challenger: set[str]) -> dict[str, Any]:
    return compare(Stub(champion), Stub(challenger), DAYS)  # type: ignore[arg-type]


def test_equal_totals_do_not_hide_a_lost_family() -> None:
    # the challenger swaps one bulk case for one privileged case: totals are equal (2 and 2)
    r = run({"2025-02-01", "2025-02-02"}, {"2025-02-03", "2025-02-04"})
    assert r["champion"]["fault_held"] == r["challenger"]["fault_held"] == 2
    assert not r["passed"]
    assert "challenger lost family bulk" in r["reasons"] and "challenger lost severity severe" in r["reasons"]
    assert r["families"]["bulk"] == {"champion": 2, "challenger": 0}
    assert r["severities"]["severe"] == {"champion": 2, "challenger": 0}


def test_a_lost_protected_case_is_named_even_when_the_family_total_holds() -> None:
    # 2025-02-01 is protected. The challenger holds 2025-02-02 instead, so the bulk total stays 1.
    r = run({"2025-02-01", "2025-02-03"}, {"2025-02-02", "2025-02-03"})
    assert r["families"]["bulk"] == {"champion": 1, "challenger": 1}
    assert r["protected_lost"] == ["2025-02-01"]
    assert "challenger lost protected case 2025-02-01" in r["reasons"] and not r["passed"]


def test_a_challenger_that_keeps_every_group_and_case_passes() -> None:
    r = run({"2025-02-01", "2025-02-03"}, {"2025-02-01", "2025-02-02", "2025-02-03", "2025-02-04"})
    assert r["passed"], r
    assert r["protected_lost"] == [] and r["families"]["privileged"] == {"champion": 1, "challenger": 2}


def test_days_without_group_labels_still_use_the_totals() -> None:
    plain = NORMAL + [Day("2025-02-01", {}, True), Day("2025-02-02", {}, True)]
    r = compare(Stub({"2025-02-01", "2025-02-02"}), Stub({"2025-02-01"}), plain)  # type: ignore[arg-type]
    assert not r["passed"] and r["reasons"] == ["challenger lost protected severe cases"]
    assert r["families"] == {} and r["severities"] == {}
