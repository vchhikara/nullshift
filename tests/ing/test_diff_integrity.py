"""ING-03, ING-05: canonical form, diff and deterministic integrity rules (no database)."""
from typing import Any

from hrfix import org, row
from nullshift.ingest import integrity
from nullshift.ingest.canon import ndjson, parse_ndjson
from nullshift.ingest.diff import diff


def state(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in rows}


def codes(rows: list[dict[str, Any]], **kw: str) -> set[str]:
    return {v["code"] for v in integrity.check(state(rows), integrity.Rules(**kw))}


def test_canonical_bytes_ignore_input_order_and_key_order() -> None:
    a = state(org(6))
    b = {k: dict(reversed(list(v.items()))) for k, v in reversed(list(a.items()))}
    assert ndjson(a) == ndjson(b)
    assert parse_ndjson(ndjson(a)) == a


def test_diff_separates_absent_null_deleted_inactive() -> None:
    base = state([row("a"), row("b", "a"), row("c", "a"), row("d", "a")])
    cand = state([row("a"), row("b", None), row("c", "a", status="inactive"), row("e", "a")])
    d = diff(base, cand, tombstones={"d"})
    assert d["added"] == ["e"] and d["removed"] == [] and d["deleted"] == ["d"]
    assert d["changed"] == {"b": {"manager_id": ["a", None]},
                            "c": {"status": ["active", "inactive"]}}
    assert d["status_moves"] == [["c", "active", "inactive"]]
    assert diff(base, cand)["removed"] == ["d"]  # no tombstone: absence is only evidence


def test_diff_of_equal_states_is_empty_and_ignores_nothing_else() -> None:
    s = state(org(5))
    assert diff(s, s)["counts"] == {"base": 5, "candidate": 5, "added": 0, "removed": 0,
                                    "deleted": 0, "changed": 0}


def test_clean_org_has_no_violations() -> None:
    assert integrity.check(state(org(20))) == []


def test_graph_rules() -> None:
    assert "self_manager" in codes([row("a", "a")])
    assert "dangling_manager" in codes([row("a"), row("b", "zz")])
    assert "manager_cycle" in codes([row("a", "b"), row("b", "c"), row("c", "a")])
    assert "manager_cycle" not in codes([row("a"), row("b", "a"), row("c", "b")])


def test_two_cycles_report_two_violations() -> None:
    v = integrity.check(state([row("a", "b"), row("b", "a"), row("x", "y"), row("y", "x")]))
    assert [(x["code"], x["id"]) for x in v if x["code"] == "manager_cycle"] == [
        ("manager_cycle", "a"), ("manager_cycle", "x")]


def test_terminated_manager_is_a_warning_by_default_and_blocking_when_configured() -> None:
    rows = [row("a", status="terminated"), row("b", "a")]
    (v,) = integrity.check(state(rows))
    assert v["code"] == "terminated_manager_with_active_reports" and not v["blocking"]
    (v,) = integrity.check(state(rows), integrity.Rules(
        terminated_manager_with_active_reports="block"))
    assert v["blocking"]


def test_rule_can_be_set_to_warn() -> None:
    (v,) = integrity.check(state([row("a", "ghost")]), integrity.Rules(dangling_manager="warn"))
    assert not v["blocking"]


def test_bad_values_are_blocking_regardless_of_anything_else() -> None:
    bad = row("a", status="maybe")
    bad["privileged"] = "yes"
    assert {"bad_status", "bad_type_privileged"} <= codes([bad])
