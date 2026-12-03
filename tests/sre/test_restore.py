"""SRE-03, STO-02, STO-06: back up the database and the artifact store, restore into a fresh database,
and compare with the independent mock IGA. The restored control plane is behind the target on purpose."""
import time
import uuid
from pathlib import Path

import psycopg
import pytest

from conftest import PORT, SECRETS, World, connect
from delfix import Rig, unapproved_effects
from hrfix import MockHr, org
from igafix import MockIga
from nullshift.artifacts import FileArtifactStore
from nullshift.delivery.publisher import Publisher
from nullshift.delivery.reconciler import Reconciler
from nullshift.ops import backup, compare_target, restore, verify_artifacts


@pytest.fixture
def rig(db: str, world: World, hr: MockHr, iga: MockIga, tmp_path: Path) -> Rig:
    return Rig(db, world, hr, iga, tmp_path / "art")


@pytest.fixture
def restored_names() -> list[str]:
    names: list[str] = []
    yield names  # type: ignore[misc]
    admin = psycopg.connect(f"host=127.0.0.1 port={PORT} dbname=postgres user=nsadmin"
                            f" password={(SECRETS / 'nsadmin').read_text().strip()}", autocommit=True)
    for n in names:
        admin.execute(f'DROP DATABASE IF EXISTS "{n}" WITH (FORCE)')


def test_restore_is_behind_the_target_and_nothing_is_sent_again(
        rig: Rig, tmp_path: Path, restored_names: list[str]) -> None:
    rig.release(org(8))  # generation 1, in the backup
    t0 = time.perf_counter()
    m = backup(rig.db, tmp_path / "art", tmp_path / "bk")
    backup_s = time.perf_counter() - t0
    rig.release(org(10))  # generation 2, after the backup: only the target and the live DB have it
    assert len(rig.iga.ledger()["apply_log"]) == 2

    new_db = "ns_r_" + uuid.uuid4().hex[:10]
    restored_names.append(new_db)
    t0 = time.perf_counter()
    restore(tmp_path / "bk", new_db, tmp_path / "art2")
    restore_s = time.perf_counter() - t0
    assert m["dump_bytes"] > 0 and backup_s < 60 and restore_s < 60  # one tiny configuration

    with connect("ns_backup", new_db) as c:
        chk = verify_artifacts(c, FileArtifactStore(tmp_path / "art2"), rig.tenant)  # STO-06
        diff = compare_target(c, rig.domain, rig.iga.ledger())
    # The only missing artifact is the fixture champion model, a row without a stored file (Rig uses
    # World.champion). Every sealed payload, diff and part came back and verifies.
    fake = rig.world.row("SELECT digest FROM model_artifact WHERE tenant_id=%s", rig.tenant)[0]  # type: ignore[index]
    assert chk.corrupt == [] and chk.missing == [f"{rig.tenant}/{fake}"] and chk.checked >= 5
    assert (diff["approved"], diff["reconciled"]) == (1, 1)
    assert diff["target_generations"] == [1, 2] and diff["target_ahead_of_control_plane"] == [2]
    assert diff["control_plane_ahead_of_target"] == []

    # Run the real publisher and reconciler on the restored database against the same target.
    before = rig.iga.ledger()
    pub = Publisher(lambda: connect("ns_publisher", new_db), FileArtifactStore(tmp_path / "art2"),
                    rig.iga.client("push"), "iga-1", "pub-restored", sleep=lambda _s: None)
    rec = Reconciler(lambda: connect("ns_reconciler", new_db), rig.iga.client("readback"), "rec-r")
    p, r = pub.run_once([rig.tenant]), rec.run_once([rig.tenant])
    after = rig.iga.ledger()
    assert (p.confirmed, r.reconciled) == (0, 0)  # nothing pending in the restored plane
    assert len(after["apply_log"]) == len(before["apply_log"]) == 2  # no second effect
    sent = lambda led: [r for r in led["request_log"] if r["credential"] != "oracle"]
    assert sent(after) == sent(before)  # no push and no readback was even sent
    world2 = World(new_db)
    assert unapproved_effects(world2, rig.iga) != []  # the oracle flags the lost release (gen 2)
    assert [a["generation"] for a in unapproved_effects(world2, rig.iga)] == [2]


def test_restore_mismatch_is_detected(rig: Rig, tmp_path: Path, restored_names: list[str]) -> None:
    rig.release(org(8))
    backup(rig.db, tmp_path / "art", tmp_path / "bk")
    new_db = "ns_r_" + uuid.uuid4().hex[:10]
    restored_names.append(new_db)
    restore(tmp_path / "bk", new_db, tmp_path / "art2")
    files = sorted(p for p in (tmp_path / "art2").rglob("*") if p.is_file() and len(p.name) == 64)
    assert len(files) >= 3
    for f in files[:2]:  # the store makes files and directories read only
        f.parent.chmod(0o755)
        f.chmod(0o644)
    files[0].write_bytes(b"damaged")  # same name, other bytes
    files[1].unlink()  # lost file
    with connect("ns_backup", new_db) as c:
        chk = verify_artifacts(c, FileArtifactStore(tmp_path / "art2"), rig.tenant)
    assert not chk.ok and len(chk.corrupt) + len(chk.missing) >= 2
