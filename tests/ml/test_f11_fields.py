"""F11: optional canonical fields (location, tenure_days, custom), three weekday contexts and the
calendar. The fields and the calendar are SYNTHETIC. No real HR feed was tested."""
from __future__ import annotations

from typing import Any

from test_detect import base, day, row

from nullshift.detect import bank
from nullshift.detect.calendar import CONTEXTS, context
from nullshift.detect.features import Extractor
from nullshift.twin.config import calendar as twin_calendar
from nullshift.twin.config import date_of


def with_extra(rows: dict[str, Any]) -> dict[str, Any]:
    return {k: {**v, "location": "north", "tenure_days": 400, "custom": {"cost_center": f"CC{v['department']}"}}
            for k, v in rows.items()}


def step2(r1: dict[str, Any], keys: tuple[str, ...]) -> dict[str, float]:
    ex = Extractor()
    ex.step(day(0, with_extra(base()), {}))
    return ex.step(day(1, r1, {k: r1[k] for k in keys}))


def test_old_rows_without_the_new_fields_score_zero_on_the_new_features() -> None:
    ex = Extractor()
    r0 = base()
    ex.step(day(0, r0, {}))
    r1 = {k: dict(v) for k, v in r0.items()}
    r1["E1"]["title"] = "Engineer L3"
    f = ex.step(day(1, r1, {"E1": r1["E1"]}))
    assert (f["n_loc"], f["n_cust"], f["n_cc_mis"], f["n_short_priv"]) == (0, 0, 0, 0)


def test_location_and_custom_changes_are_counted() -> None:
    r1 = with_extra(base())
    r1["E1"]["location"] = "south"
    r1["E2"]["custom"] = {"cost_center": "CCD1", "badge": "b"}
    f = step2(r1, ("E1", "E2"))
    assert f["n_loc"] == 1 and f["n_cust"] == 1


def test_cost_center_that_disagrees_with_the_department_is_counted() -> None:
    r1 = with_extra(base())
    r1["E1"]["department"] = "D2"  # the department moved, the cost center did not follow
    r1["E2"]["department"] = "D2"
    r1["E2"]["custom"] = {"cost_center": "CCD2"}  # a consistent move
    f = step2(r1, ("E1", "E2"))
    assert f["n_cc_mis"] == 1


def test_privileged_grant_to_a_short_tenure_person_is_counted() -> None:
    r1 = with_extra(base())
    r1["E1"].update(privileged=True, tenure_days=10)
    r1["E2"].update(privileged=True)  # tenure 400: not short
    f = step2(r1, ("E1", "E2"))
    assert f["n_short_priv"] == 1 and f["n_priv"] == 2


def test_three_contexts_follow_the_calendar_and_the_twin_agrees() -> None:
    assert context("2024-01-06") == "off"      # Saturday
    assert context("2024-01-01") == "off"      # holiday (Monday)
    assert context("2024-04-02") == "promo"    # first working days of April
    assert context("2024-04-10") == "regular"
    assert context("2024-01-15") == "regular"  # a Monday is not its own context any more
    assert {context(date_of(d).isoformat()) for d in range(730)} == set(CONTEXTS)
    for d in range(730):  # one source: the twin calendar and the detector calendar agree
        c = context(date_of(d).isoformat())
        assert (c == "off") == bool(twin_calendar(d)["off"])
        assert (c == "promo") == bool(twin_calendar(d)["promo_cycle"])


def test_model_buckets_history_by_the_three_contexts() -> None:
    days = [(date_of(d).isoformat(), {k: 1.0 for k in bank.NAMES}) for d in range(120)]
    m = bank.fit(days, 0)
    assert set(m.ctx) <= set(CONTEXTS) and "weekday" not in m.ctx and "mon" not in m.ctx
