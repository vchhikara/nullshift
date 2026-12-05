"""F11: ingest accepts and stores location, tenure_days and custom. Old payloads and old stored
batches still load. The fields are SYNTHETIC. No real HR feed was tested."""
from __future__ import annotations

from typing import Any

from nullshift.ingest import integrity
from nullshift.ingest.canon import ALL_FIELDS, EXTRA, FIELDS, extra_ok, ndjson, parse_ndjson
from nullshift.ingest.diff import diff


def old_row(i: str, **kw: Any) -> dict[str, Any]:
    return {"id": i, "status": "active", "manager_id": None, "department": "D1", "title": "Ops L2",
            "privileged": False, **kw}


NEW = {"location": "north", "tenure_days": 12, "custom": {"cost_center": "CCD1"}}


def test_field_lists() -> None:
    assert ALL_FIELDS == FIELDS + EXTRA and EXTRA == ("location", "tenure_days", "custom")


def test_old_bytes_round_trip_unchanged() -> None:
    rows = {"a": old_row("a"), "b": old_row("b")}
    data = ndjson(rows)
    assert parse_ndjson(data) == rows and ndjson(parse_ndjson(data)) == data  # no field is added on load


def test_old_rows_and_new_rows_pass_the_integrity_rules() -> None:
    assert integrity.check({"a": old_row("a"), "b": old_row("b", **NEW)}) == []


def test_bad_types_and_unknown_fields_block() -> None:
    for bad in ({"tenure_days": -1}, {"tenure_days": "5"}, {"tenure_days": True}, {"location": 3},
                {"custom": {"k": 1}}, {"custom": []}, {"extra": 1}):
        out = integrity.check({"a": old_row("a", **bad)})
        assert [v["blocking"] for v in out] == [True], bad
    assert not extra_ok(old_row("a", location=1))


def test_diff_names_changes_in_the_new_fields_and_ignores_absent_versus_empty() -> None:
    base = {"a": old_row("a"), "b": old_row("b", custom={})}
    cand = {"a": old_row("a", **NEW), "b": old_row("b")}
    d = diff(base, cand)
    assert d["changed"] == {"a": {"location": [None, "north"], "tenure_days": [None, "12"],
                                  "custom": [None, '{"cost_center":"CCD1"}']}}
    assert diff(cand, {"a": old_row("a", **{**NEW, "location": "south"})} | {"b": cand["b"]})["changed"] == {
        "a": {"location": ["north", "south"]}}
