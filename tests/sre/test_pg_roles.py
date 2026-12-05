"""pg.sh knows every login (ns_revoker included) and `roles` can run twice (a scratch cluster, never the main one)."""
import os
import socket
import subprocess
from pathlib import Path

from conftest import ROOT

PG = str(ROOT / "scripts/pg/pg.sh")


def test_roles_lists_ns_revoker_and_is_safe_to_run_twice(tmp_path: Path) -> None:
    assert " ns_revoker" in next(ln for ln in Path(PG).read_text().splitlines() if ln.startswith("ROLES="))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "NS_PG_DATA": str(tmp_path / "data"), "NS_PG_PORT": str(port),
           "NS_SECRETS": str(tmp_path / "sec"), "NS_PG_TOOLS": str(ROOT / ".tools/pg")}
    env.pop("NS_PG_WAL", None)
    try:
        subprocess.run([PG, "init"], env=env, check=True, capture_output=True)
        sec = tmp_path / "sec" / "ns_revoker"
        assert sec.is_file() and (sec.stat().st_mode & 0o777) == 0o600
        first = sec.read_text()
        for _ in range(2):
            r = subprocess.run([PG, "roles"], env=env, check=True, capture_output=True, text=True)
            assert "created role" not in r.stdout  # nothing is missing, so nothing is created
        assert sec.read_text() == first  # the secret is kept
    finally:
        subprocess.run([PG, "stop"], env=env, check=False, capture_output=True)
