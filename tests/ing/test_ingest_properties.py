"""ING-02, ING-03, ING-05: properties of canonical form, diff and integrity rules (no database).

Hypothesis generates many row sets. A finite run is evidence, not a proof.
"""
import json
import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from nullshift.ingest.canon import FIELDS, dumps, ndjson, parse_ndjson
from nullshift.ingest.diff import diff
from nullshift.ingest.integrity import STATUSES, check

ident = st.text(alphabet="abcdefghij0123456789-", min_size=1, max_size=6)
text = st.one_of(st.none(), st.text(max_size=8))


@st.composite
def rows(draw: st.DrawFn, max_rows: int = 12) -> dict[str, dict[str, object]]:
    ids = draw(st.lists(ident, unique=True, max_size=max_rows))
    out: dict[str, dict[str, object]] = {}
    for i in ids:
        out[i] = {"id": i, "status": draw(st.sampled_from(STATUSES)),
                  "manager_id": draw(st.one_of(st.none(), st.sampled_from(ids))),
                  "department": draw(text), "title": draw(text), "privileged": draw(st.booleans())}
    return out


@given(rows())
def test_ndjson_round_trips_and_is_independent_of_insertion_order(r: dict[str, dict[str, object]]) -> None:
    data = ndjson(r)
    assert parse_ndjson(data) == r
    shuffled = dict(reversed(list(r.items())))
    assert ndjson(shuffled) == data  # same input, same bytes
    assert data == b"" or data.endswith(b"\n")


@given(st.dictionaries(st.text(max_size=4), st.integers() | st.text(max_size=4) | st.booleans(), max_size=6))
def test_dumps_ignores_key_order(d: dict[str, object]) -> None:
    assert dumps(d) == dumps(dict(reversed(list(d.items()))))
    assert json.loads(dumps(d)) == d


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_dumps_refuses_non_finite_numbers(bad: float) -> None:
    with pytest.raises(ValueError):
        dumps({"x": bad})


@given(rows())
def test_diff_of_equal_states_is_empty(r: dict[str, dict[str, object]]) -> None:
    d = diff(r, dict(r))
    assert d["added"] == d["removed"] == [] and d["changed"] == {}
    assert d["counts"]["base"] == d["counts"]["candidate"] == len(r)


@given(rows(), rows())
@settings(max_examples=60)
def test_diff_accounts_for_every_id_and_every_field(a: dict[str, dict[str, object]],
                                                    b: dict[str, dict[str, object]]) -> None:
    d = diff(a, b)
    assert d["added"] == sorted(set(b) - set(a))
    assert d["removed"] == sorted(set(a) - set(b))
    both = set(a) & set(b)
    expect = {i: {f: [a[i][f], b[i][f]] for f in FIELDS[1:] if a[i][f] != b[i][f]}
              for i in both if any(a[i][f] != b[i][f] for f in FIELDS[1:])}
    assert d["changed"] == dict(sorted(expect.items()))
    # replaying the diff on the base gives the candidate (nothing is lost, nothing is invented)
    rebuilt = {i: dict(a[i]) for i in a if i not in d["removed"]}
    for i in d["added"]:
        rebuilt[i] = dict(b[i])
    for i, ch in d["changed"].items():
        for f, (_, new) in ch.items():
            rebuilt[i][f] = new
    assert rebuilt == b


@given(rows(), rows(), st.sets(ident, max_size=3))
def test_a_tombstone_never_changes_what_is_added_or_changed(a: dict[str, dict[str, object]],
                                                            b: dict[str, dict[str, object]],
                                                            tomb: set[str]) -> None:
    plain, marked = diff(a, b), diff(a, b, tomb)
    assert plain["added"] == marked["added"] and plain["changed"] == marked["changed"]
    assert set(marked["removed"]).isdisjoint(tomb)  # a tombstoned id is "deleted", not "removed"


@given(rows())
def test_check_never_crashes_and_is_sorted_and_deterministic(r: dict[str, dict[str, object]]) -> None:
    v = check(r)
    assert v == check(dict(reversed(list(r.items()))))
    assert v == sorted(v, key=lambda x: (x["code"], x["id"]))


@given(rows(), ident)
def test_a_self_manager_is_always_blocking(r: dict[str, dict[str, object]], i: str) -> None:
    r[i] = {"id": i, "status": "active", "manager_id": i, "department": None, "title": None,
            "privileged": False}
    assert any(x["code"] == "self_manager" and x["id"] == i and x["blocking"] for x in check(r))


@given(st.lists(ident, unique=True, min_size=2, max_size=8))
def test_a_manager_loop_is_always_found(ids: list[str]) -> None:
    r = {i: {"id": i, "status": "active", "manager_id": ids[(k + 1) % len(ids)], "department": None,
             "title": None, "privileged": False} for k, i in enumerate(ids)}
    v = check(r)
    assert any(x["code"] == "manager_cycle" and x["blocking"] for x in v)


@given(st.lists(ident, unique=True, min_size=1, max_size=10))
def test_a_clean_chain_has_no_blocking_violation(ids: list[str]) -> None:
    r = {i: {"id": i, "status": "active", "manager_id": ids[k - 1] if k else None, "department": "d",
             "title": "t", "privileged": False} for k, i in enumerate(ids)}
    assert not [x for x in check(r) if x["blocking"]]


@given(rows(), ident)
def test_a_dangling_manager_is_blocking(r: dict[str, dict[str, object]], i: str) -> None:
    ghost = "ghost-not-in-set"
    r[i] = {"id": i, "status": "active", "manager_id": ghost, "department": None, "title": None,
            "privileged": False}
    assert any(x["code"] == "dangling_manager" and x["id"] == i and x["blocking"] for x in check(r))


@given(rows(), ident, st.text(min_size=1, max_size=6).filter(lambda s: s not in STATUSES))
def test_an_unknown_status_is_blocking(r: dict[str, dict[str, object]], i: str, status: str) -> None:
    r[i] = {"id": i, "status": status, "manager_id": None, "department": None, "title": None,
            "privileged": False}
    assert any(x["code"] == "bad_status" and x["id"] == i and x["blocking"] for x in check(r))
