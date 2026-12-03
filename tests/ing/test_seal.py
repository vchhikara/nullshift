"""ING-01..05, STO-02: seal, diff, integrity, tamper and crash points on real PostgreSQL + mock HR."""
import json
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest

from conftest import World, connect
from hrfix import MockHr, org, row
from igafix import MockIga
from nullshift.artifacts import FileArtifactStore
from nullshift.control.release import Refused, approve, tenant_tx
from nullshift.delivery.publisher import Publisher
from nullshift.delivery.reconciler import Reconciler
from nullshift.ingest import errors as E
from nullshift.ingest.canon import parse_ndjson
from nullshift.ingest.hr_client import Limits
from nullshift.ingest.seal import hold_for_review, refuse, seal
from nullshift.ingest.verify import TamperDetected, verify_sealed


class Env:
    def __init__(self, db: str, world: World, hr: MockHr, root: Path, iga: MockIga) -> None:
        self.db, self.world, self.hr, self.iga = db, world, hr, iga
        self.tenant = world.tenant()
        self.domain = world.domain(self.tenant)
        self.source = world.source(self.tenant, self.domain)
        self.store = FileArtifactStore(root)

    def seal(self, kind: str = "snapshot", from_generation: int | None = None,
             generation: int | None = None, store: Any = None) -> Any:
        f = self.hr.client().fetch(kind, generation=generation, from_generation=from_generation)
        with connect("ns_ingestion", self.db) as c:
            return seal(c, store or self.store, self.tenant, self.domain, self.source, "hr-1", f)

    def release(self, batch: uuid.UUID, digest: str) -> int:
        """Hold, approve, publish to the mock IGA and reconcile by readback (real components)."""
        with connect("ns_assessment", self.db) as c:
            v = hold_for_review(c, self.tenant, batch)
        with connect("ns_release", self.db) as c:
            g = approve(c, self.tenant, batch, v, digest, "rev",
                         self.world.assessment(self.tenant, batch, digest, v))
        pub = Publisher(lambda: connect("ns_publisher", self.db), self.store,
                        self.iga.client("push"), "iga-1", "env")
        assert pub.run_once([self.tenant]).confirmed == 1
        rec = Reconciler(lambda: connect("ns_reconciler", self.db), self.iga.client("readback"),
                         "env-rec")
        assert rec.run_once([self.tenant]).reconciled == 1
        return g

    def count(self, table: str) -> int:
        return self.world.row(f"SELECT count(*) FROM {table} WHERE tenant_id=%s",  # type: ignore[index,return-value]
                              self.tenant)[0]


@pytest.fixture
def env(db: str, world: World, hr: MockHr, tmp_path: Path, iga: MockIga) -> Env:
    return Env(db, world, hr, tmp_path / "art", iga)


def test_positive_control_seal_hold_approve(env: Env) -> None:
    env.hr.publish(org(8), page_size=3)
    s = env.seal()
    assert s.created and s.blocking == 0
    assert env.world.row("SELECT state, version, candidate_digest FROM batch WHERE id=%s",
                         s.batch_id) == ("sealed", 1, s.manifest_digest)
    assert env.count("batch_part") == 3
    assert env.release(s.batch_id, s.manifest_digest) == 1
    assert env.world.row("SELECT state FROM batch WHERE id=%s", s.batch_id) == ("reconciled",)


def test_sealing_is_deterministic_across_tenants_and_stores(env: Env, db: str, world: World,
                                                            tmp_path: Path) -> None:
    env.hr.publish(org(8), page_size=3)
    a = env.seal()
    other = Env(db, world, env.hr, tmp_path / "art2", env.iga)
    b = other.seal()
    ma = world.row("SELECT raw_digest, canonical_digest, diff_digest FROM batch_manifest"
                   " WHERE batch_id=%s", a.batch_id)
    mb = world.row("SELECT raw_digest, canonical_digest, diff_digest FROM batch_manifest"
                   " WHERE batch_id=%s", b.batch_id)
    assert ma == mb and a.manifest_digest != b.manifest_digest  # scope differs, content does not


def test_identical_retry_is_idempotent_and_conflicting_part_is_held_off(env: Env) -> None:
    env.hr.publish(org(8), page_size=3)
    a = env.seal()
    b = env.seal()
    assert (b.created, b.batch_id) == (False, a.batch_id) and env.count("batch") == 1
    f = env.hr.client().fetch("snapshot")
    doc = json.loads(f.parts[0])
    doc["rows"][0]["department"] = "changed"
    f.parts[0] = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    with connect("ns_ingestion", env.db) as c, pytest.raises(E.ConflictingGeneration):
        seal(c, env.store, env.tenant, env.domain, env.source, "hr-1", f)
    assert env.count("batch") == 1


@pytest.mark.parametrize("fault,exc", [
    ({"missing_part": 1}, E.IncompleteSource),
    ({"manifest_rows_delta": -1}, E.InconsistentManifest),
    ({"duplicate_conflict": 0}, E.ConflictingPart),
])
def test_incomplete_or_inconsistent_source_never_seals(env: Env, fault: dict[str, int],
                                                       exc: type) -> None:
    env.hr.publish(org(8), page_size=3)
    env.hr.faults(**fault)
    with pytest.raises(exc):
        env.seal()
    assert env.count("batch") == env.count("batch_manifest") == 0
    assert env.world.row("SELECT approved_generation FROM identity_domain WHERE id=%s",
                         env.domain) == (0,)
    with connect("ns_ingestion", env.db) as c:  # explicit evidence of the refusal
        refuse(c, env.tenant, exc.__name__, "test")
    assert env.world.row("SELECT count(*) FROM audit_log WHERE tenant_id=%s AND"
                         " event='seal_refused'", env.tenant) == (1,)


def test_wrong_generation_never_seals(env: Env) -> None:
    env.hr.publish(org(8), page_size=3)
    env.hr.publish(org(8), page_size=3)
    env.hr.faults(unpinned=True)
    with pytest.raises(E.WrongGeneration):
        env.seal(generation=1)
    assert env.count("batch") == 0


def test_incomplete_snapshot_never_implies_deletions(env: Env) -> None:
    env.hr.publish(org(8), page_size=3)
    first = env.seal()
    env.release(first.batch_id, first.manifest_digest)
    env.hr.publish(org(8)[:5], page_size=3)  # e5..e7 are gone in generation 2
    env.hr.faults(missing_part=1)
    with pytest.raises(E.IncompleteSource):
        env.seal()
    assert env.count("batch") == 1  # nothing new, so no removal was implied
    env.hr.faults()
    second = env.seal()  # a complete snapshot reports the absence as evidence, not as a delete
    d = json.loads(env.store.get(env.tenant, env.world.row(
        "SELECT diff_digest FROM batch_manifest WHERE batch_id=%s", second.batch_id)[0]))  # type: ignore[index]
    assert d["diff"]["removed"] == ["e5", "e6", "e7"] and d["diff"]["deleted"] == []


def test_delta_semantics_absent_null_delete(env: Env) -> None:
    rows = org(5)
    env.hr.publish(rows)
    first = env.seal()
    env.release(first.batch_id, first.manifest_digest)
    new = [dict(r) for r in rows if r["id"] != "e4"]
    new[1]["manager_id"] = None  # null
    new[2]["status"] = "inactive"  # inactive is not deleted
    env.hr.publish(new)
    s = env.seal("delta", from_generation=1)
    d = json.loads(env.store.get(env.tenant, env.world.row(
        "SELECT diff_digest FROM batch_manifest WHERE batch_id=%s", s.batch_id)[0]))["diff"]  # type: ignore[index]
    assert d["deleted"] == ["e4"] and d["removed"] == []
    assert d["changed"]["e1"] == {"manager_id": ["e0", None]}
    assert d["status_moves"] == [["e2", "active", "inactive"]]
    state = parse_ndjson(env.store.get(env.tenant, env.world.row(
        "SELECT canonical_digest FROM batch_manifest WHERE batch_id=%s", s.batch_id)[0]))  # type: ignore[index]
    assert "e4" not in state and state["e2"]["status"] == "inactive" and state["e3"]["title"] == "staff"


def test_delta_from_the_wrong_predecessor_is_blocked(env: Env) -> None:
    env.hr.publish(org(4))
    first = env.seal()
    env.release(first.batch_id, first.manifest_digest)
    env.hr.publish(org(4))
    env.hr.publish(org(4))  # generation 3. Our base batch is at source generation 1.
    with pytest.raises(E.StalePredecessor):
        env.seal("delta", from_generation=2)
    assert env.count("batch") == 1


def test_malformed_tombstone_refused(env: Env) -> None:
    env.hr.publish(org(4))
    first = env.seal()
    env.release(first.batch_id, first.manifest_digest)
    f = env.hr.client().fetch("snapshot")
    f.info.update(kind="delta", from_generation=1, generation=2)
    f.parts[0] = json.dumps({"snapshot_id": "x", "generation": 2, "part": 0, "rows": [
        {"id": "e1", "op": "delete", "status": None}]}).encode()
    with connect("ns_ingestion", env.db) as c, pytest.raises(E.MalformedSource):
        seal(c, env.store, env.tenant, env.domain, env.source, "hr-1", f)


def test_duplicate_id_across_parts_refused(env: Env) -> None:
    env.hr.publish(org(6), page_size=2)
    env.hr.faults(duplicate_row=True)
    with pytest.raises(E.MalformedSource):
        env.seal()
    assert env.count("batch") == 0


@pytest.mark.parametrize("bad,code", [
    ([row("e0", "e0")], "self_manager"),
    ([row("e0", "ghost")], "dangling_manager"),
    ([row("e0", "e1"), row("e1", "e2"), row("e2", "e0")], "manager_cycle"),
    ([row("e0", status="on-leave")], "bad_status"),
])
def test_invalid_graph_or_data_is_held_and_cannot_be_approved(env: Env, bad: list[dict[str, Any]],
                                                             code: str) -> None:
    env.hr.publish(bad)
    s = env.seal()
    assert s.blocking >= 1
    with connect("ns_assessment", env.db) as c:
        v = hold_for_review(c, env.tenant, s.batch_id)
    stored = json.loads(env.store.get(env.tenant, env.world.row(
        "SELECT diff_digest FROM batch_manifest WHERE batch_id=%s", s.batch_id)[0]))  # type: ignore[index]
    assert code in {x["code"] for x in stored["violations"]}
    with connect("ns_release", env.db) as c, pytest.raises(Refused, match="blocking"):
        approve(c, env.tenant, s.batch_id, v, s.manifest_digest, "rev",
                env.world.assessment(env.tenant, s.batch_id, s.manifest_digest, v))
    assert env.world.row("SELECT approved_generation FROM identity_domain WHERE id=%s",
                         env.domain) == (0,)


def test_approve_without_a_manifest_is_refused(env: Env) -> None:
    b = uuid.uuid4()
    env.world.admin.execute(
        "INSERT INTO batch (tenant_id, id, domain_id, base_generation, candidate_digest, state)"
        " VALUES (%s,%s,%s,0,%s,'held')", (env.tenant, b, env.domain, "a" * 64))
    with connect("ns_release", env.db) as c, pytest.raises(Refused, match="manifest"):
        approve(c, env.tenant, b, 0, "a" * 64, "rev",
                env.world.assessment(env.tenant, b, "a" * 64))


# ---- tamper after seal ----

def _sealed(env: Env) -> Any:
    env.hr.publish(org(8), page_size=3)
    return env.seal()


def test_untouched_batch_verifies_and_returns_the_canonical_bytes(env: Env) -> None:
    s = _sealed(env)
    with connect("ns_release", env.db) as c:
        data = verify_sealed(c, env.store, env.tenant, s.batch_id)
    assert len(parse_ndjson(data)) == 8


def test_tampered_artifact_bytes_detected(env: Env) -> None:
    s = _sealed(env)
    d = env.world.row("SELECT canonical_digest FROM batch_manifest WHERE batch_id=%s",
                      s.batch_id)[0]  # type: ignore[index]
    p = next((env.store.root / str(env.tenant)).glob(f"??/{d}"))
    p.chmod(0o644)
    p.write_bytes(p.read_bytes().replace(b"ops", b"hax"))
    with connect("ns_release", env.db) as c, pytest.raises(TamperDetected):
        verify_sealed(c, env.store, env.tenant, s.batch_id)


def test_missing_part_file_detected(env: Env) -> None:
    s = _sealed(env)
    d = env.world.row("SELECT digest FROM batch_part WHERE batch_id=%s AND seq=1",
                      s.batch_id)[0]  # type: ignore[index]
    next((env.store.root / str(env.tenant)).glob(f"??/{d}")).unlink()
    with connect("ns_release", env.db) as c, pytest.raises(TamperDetected):
        verify_sealed(c, env.store, env.tenant, s.batch_id)


def test_manifest_row_edit_is_blocked_and_detected_if_triggers_are_bypassed(env: Env) -> None:
    s = _sealed(env)
    with pytest.raises(psycopg.errors.RaiseException):  # append-only trigger
        env.world.admin.execute("UPDATE batch_manifest SET row_count = 9 WHERE batch_id=%s",
                                (s.batch_id,))
    admin = env.world.admin
    admin.execute("SET session_replication_role = replica")  # a hostile owner skips triggers
    admin.execute("UPDATE batch_manifest SET manifest_text = replace(manifest_text, 'hr-1',"
                  " 'hr-2') WHERE batch_id=%s", (s.batch_id,))
    admin.execute("SET session_replication_role = origin")
    with connect("ns_release", env.db) as c, pytest.raises(TamperDetected):
        verify_sealed(c, env.store, env.tenant, s.batch_id)


def test_part_row_edit_detected(env: Env) -> None:
    s = _sealed(env)
    admin = env.world.admin
    admin.execute("SET session_replication_role = replica")
    admin.execute("UPDATE batch_part SET digest = %s WHERE batch_id=%s AND seq=0",
                  ("f" * 64, s.batch_id))
    admin.execute("SET session_replication_role = origin")
    with connect("ns_release", env.db) as c, pytest.raises(TamperDetected):
        verify_sealed(c, env.store, env.tenant, s.batch_id)


def test_other_tenant_cannot_verify_or_read_the_artifacts(env: Env) -> None:
    s = _sealed(env)
    other = env.world.tenant()
    with connect("ns_release", env.db) as c, pytest.raises(TamperDetected):
        verify_sealed(c, env.store, other, s.batch_id)  # RLS hides the manifest
    d = env.world.row("SELECT canonical_digest FROM batch_manifest WHERE batch_id=%s",
                      s.batch_id)[0]  # type: ignore[index]
    from nullshift.artifacts import ArtifactMissing
    with pytest.raises(ArtifactMissing):
        env.store.get(other, d)


# ---- crash points between artifact write and database commit ----

class Crash(Exception):
    pass


def test_crash_before_database_commit_leaves_orphans_not_a_batch(env: Env, tmp_path: Path) -> None:
    env.hr.publish(org(8), page_size=3)
    n = {"renames": 0}

    def hook(stage: str) -> None:
        if stage == "renamed":
            n["renames"] += 1
            if n["renames"] == 3:
                raise Crash

    store = FileArtifactStore(tmp_path / "crashy", hook)
    with pytest.raises(Crash):
        env.seal(store=store)
    assert env.count("batch") == env.count("batch_part") == 0
    orphans = store.orphans(env.tenant, referenced=[])
    assert 1 <= len(orphans) and all(p.exists() for p in orphans)  # reported, never deleted
    store.hook = None
    s = env.seal(store=store)  # retry works. Whole artifacts are reused.
    refs = [r[0] for r in env.world.admin.execute(
        "SELECT digest FROM batch_part WHERE batch_id=%s UNION SELECT canonical_digest FROM"
        " batch_manifest WHERE batch_id=%s UNION SELECT diff_digest FROM batch_manifest WHERE"
        " batch_id=%s", (s.batch_id,) * 3).fetchall()]
    assert store.orphans(env.tenant, referenced=refs) == []


def test_database_failure_after_artifacts_leaves_no_reference(env: Env) -> None:
    env.hr.publish(org(8), page_size=3)
    f = env.hr.client().fetch("snapshot")
    ghost = uuid.uuid4()  # no such domain: the base lookup fails after nothing was written
    with connect("ns_ingestion", env.db) as c, pytest.raises(E.ScopeMismatch):
        seal(c, env.store, env.tenant, ghost, env.source, "hr-1", f)
    assert env.count("batch") == 0 and env.store.inventory(env.tenant) == []
    # A failing insert after the artifacts exist (unknown source id) leaves orphans and no batch.
    with connect("ns_ingestion", env.db) as c, pytest.raises(psycopg.errors.ForeignKeyViolation):
        seal(c, env.store, env.tenant, env.domain, uuid.uuid4(), "hr-1", f)
    assert env.count("batch") == 0 and env.count("batch_manifest") == 0
    assert len(env.store.orphans(env.tenant, referenced=[])) >= 4


def test_crash_after_database_commit_is_consistent(env: Env) -> None:
    s = _sealed(env)  # the process "dies" right after the commit: only reads remain
    with connect("ns_release", env.db) as c:
        assert verify_sealed(c, env.store, env.tenant, s.batch_id)
    assert env.world.row("SELECT state FROM batch WHERE id=%s", s.batch_id) == ("sealed",)


def test_limits_apply_before_any_artifact_is_written(env: Env) -> None:
    env.hr.publish(org(40), page_size=40)
    with pytest.raises(E.Oversize):
        f = env.hr.client(Limits(max_part_bytes=500)).fetch("snapshot")
        del f
    assert env.store.inventory(env.tenant) == [] and env.count("batch") == 0


def test_tenant_context_missing_denies_seal_reads(env: Env) -> None:
    with connect("ns_ingestion", env.db) as c, tenant_tx(c, uuid.uuid4()) as cur:
        cur.execute("SELECT * FROM batch_manifest")
        assert cur.fetchall() == []
