"""ING-01, ING-02, ING-06: contract tests over real HTTP against the separate mock HR process."""
import httpx
import pytest
from conftest import MockHr, org

from nullshift.ingest.errors import (
    ConflictingPart,
    IncompleteSource,
    InconsistentManifest,
    Oversize,
    ScopeMismatch,
    SourceUnavailable,
    WrongGeneration,
)
from nullshift.ingest.hr_client import Limits


def test_runs_as_a_separate_process_with_its_own_credentials(hr: MockHr) -> None:
    import os
    assert hr.proc.pid != os.getpid()
    r = httpx.post(hr.url + "/v1/snapshots", json={}, headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401
    r = httpx.post(hr.url + "/_control/generations", json={"rows": []},
                   headers={"Authorization": f"Bearer {hr.token}"})
    assert r.status_code == 401  # the data credential cannot publish or inject faults


def test_snapshot_is_paged_and_complete(hr: MockHr) -> None:
    hr.publish(org(8), page_size=3)
    f = hr.client().fetch("snapshot")
    assert f.info["parts"] == 3 and f.info["rows"] == 8 and sorted(f.parts) == [0, 1, 2]
    assert sum(len(f.rows_of(i)) for i in f.parts) == 8


def test_cursor_is_pinned_to_its_generation(hr: MockHr) -> None:
    hr.publish(org(6), page_size=2)
    c = hr.client()
    info = c.http.post("/v1/snapshots", json={}).json()
    hr.publish(org(6)[:3], page_size=2)  # a newer generation appears while we read
    pages = []
    cur = info["first_cursor"]
    while cur:
        r = c.http.get("/v1/pages", params={"cursor": cur})
        pages.append(r.json())
        cur = r.headers.get("X-Next-Cursor")
    assert {p["generation"] for p in pages} == {1} and sum(len(p["rows"]) for p in pages) == 6


def test_forged_cursor_refused(hr: MockHr) -> None:
    hr.publish(org(4))
    c = hr.client()
    cur = c.http.post("/v1/snapshots", json={}).json()["first_cursor"]
    body, mac = cur.split(".")
    assert c.http.get("/v1/pages", params={"cursor": body + "." + "0" * 64}).status_code == 400


def test_delta_has_explicit_tombstones_and_nulls(hr: MockHr) -> None:
    rows = org(4)
    hr.publish(rows)
    new = [dict(r) for r in rows if r["id"] != "e3"]
    new[1]["manager_id"] = None  # explicit null
    new[2]["title"] = "lead"
    hr.publish(new)
    f = hr.client().fetch("delta", from_generation=1)
    got = {r["id"]: r for r in f.rows_of(0)}
    assert got["e3"] == {"id": "e3", "op": "delete"}
    assert got["e1"] == {"op": "upsert", "id": "e1", "manager_id": None}  # null present
    assert got["e2"] == {"op": "upsert", "id": "e2", "title": "lead"}  # others absent = unchanged


@pytest.mark.parametrize("fault,exc", [
    ({"missing_part": 1}, IncompleteSource),
    ({"duplicate_conflict": 1}, ConflictingPart),
    ({"manifest_rows_delta": 1}, InconsistentManifest),
    ({"manifest_parts_delta": 1}, InconsistentManifest),
    ({"lie_part_digest": 0}, InconsistentManifest),
    ({"error_first": 99}, SourceUnavailable),
])
def test_faults_make_the_client_refuse(hr: MockHr, fault: dict[str, int], exc: type) -> None:
    hr.publish(org(8), page_size=3)
    hr.faults(**fault)
    with pytest.raises(exc):
        hr.client(Limits(retries=1)).fetch("snapshot")


def test_replayed_part_from_an_older_generation_refused(hr: MockHr) -> None:
    hr.publish(org(8), page_size=3)
    hr.publish(org(8), page_size=3)
    hr.faults(replay_part=1)
    with pytest.raises(WrongGeneration):
        hr.client().fetch("snapshot")


def test_unpinned_source_that_serves_the_newest_generation_is_caught(hr: MockHr) -> None:
    hr.publish(org(8), page_size=3)
    hr.publish(org(8), page_size=3)
    hr.faults(unpinned=True)
    with pytest.raises(WrongGeneration):
        hr.client().fetch("snapshot", generation=1)


def test_reordered_parts_give_the_same_result(hr: MockHr) -> None:
    hr.publish(org(8), page_size=3)
    clean = hr.client().fetch("snapshot")
    hr.faults(reorder=[0, 2])
    again = hr.client().fetch("snapshot")
    assert again.parts == clean.parts


def test_transient_5xx_is_retried_then_succeeds(hr: MockHr) -> None:
    hr.publish(org(4))
    hr.faults(error_first=2)
    assert hr.client(Limits(retries=3)).fetch("snapshot").info["rows"] == 4


def test_slow_source_times_out_explicitly(hr: MockHr) -> None:
    hr.publish(org(4))
    hr.faults(slow_ms=800)
    with pytest.raises(SourceUnavailable):
        hr.client(Limits(retries=0, timeout_s=0.2)).fetch("snapshot")


def test_oversize_part_refused_while_streaming(hr: MockHr) -> None:
    hr.publish(org(40), page_size=40)
    with pytest.raises(Oversize):
        hr.client(Limits(max_part_bytes=500)).fetch("snapshot")
    with pytest.raises(Oversize):
        hr.client(Limits(max_rows=5)).fetch("snapshot")


def test_wrong_scope_refused(hr: MockHr) -> None:
    hr.publish(org(4))
    with pytest.raises(ScopeMismatch):
        hr.client(source_id="some-other-source").fetch("snapshot")


def test_identical_refetch_gives_identical_bytes(hr: MockHr) -> None:
    hr.publish(org(8), page_size=3)
    a, b = hr.client().fetch("snapshot"), hr.client().fetch("snapshot")
    assert a.parts == b.parts and a.parts
    assert a.info["part_digests"] == b.info["part_digests"]
