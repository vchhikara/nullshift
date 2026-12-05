"""G5: the audit export is a hash chain and the verify command finds every kind of edit."""
import json
import subprocess
import sys
from pathlib import Path

from conftest import PORT, ROOT, World
from nullshift.obs.auditchain import verify


def _export(db: str, out: Path) -> dict[str, object]:
    r = subprocess.run([sys.executable, str(ROOT / "scripts/export_audit.py"), str(out), "--db", db],
                       capture_output=True, text=True, env={"NS_PG_PORT": str(PORT), "PATH": "/usr/bin",
                       "NS_SECRETS": str(ROOT / "var/secrets")}, check=True)
    return json.loads(r.stdout)  # type: ignore[no-any-return]


def test_export_verify_and_every_edit_is_found(db: str, world: World, tmp_path: Path) -> None:
    t = world.tenant()
    for i in range(4):
        world.admin.execute("INSERT INTO audit_log (tenant_id, actor, event, detail) VALUES (%s, 'x', %s, '{}')",
                            (t, f"event-{i}"))
    out = tmp_path / "a.ndjson"
    res = _export(db, out)
    lines = out.read_text().splitlines()
    assert res["lines"] == len(lines) >= 4 and (out.stat().st_mode & 0o777) == 0o600
    assert verify(lines) == (True, len(lines), res["head"])
    cli = [sys.executable, str(ROOT / "scripts/verify_audit_chain.py")]
    assert subprocess.run([*cli, str(out), "--head", str(res["head"])], check=False).returncode == 0
    i = next(n for n, x in enumerate(lines) if "event-0" in x)  # other tests may have written audit rows before ours
    edited = [*lines[:i], lines[i].replace("event-0", "event-9"), *lines[i + 1:]]
    assert not verify(edited)[0]
    assert not verify(lines[:1] + lines[2:])[0]  # a removed line
    assert not verify([lines[1], lines[0], *lines[2:]])[0]  # reordered
    assert verify(lines[:-1])[0]  # a cut tail is valid alone ...
    bad = tmp_path / "cut.ndjson"
    bad.write_text("\n".join(lines[:-1]) + "\n")
    assert subprocess.run([*cli, str(bad), "--head", str(res["head"])], check=False).returncode == 1  # ... but not with the head
