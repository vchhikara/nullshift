"""SRE-05, SEC-03: the operator scripts and the deploy files do what the runbooks say.

install.sh runs against a fake XDG folder and a fake systemctl, so nothing in the real home folder
and no real user service changes.
rotate_secret.sh and add_tenant.py run against throwaway roles and a throwaway database."""
import os
import re
import shutil
import stat
import subprocess
import uuid
from pathlib import Path

import psycopg
import pytest

from conftest import PORT, ROOT, SECRETS, dsn


def run(cmd: list[str], env: dict[str, str] | None = None, cwd: Path = ROOT, stdin: str | None = None
        ) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, input=stdin, check=False,
                          env={**os.environ, **(env or {})})


# ---- install.sh ----------------------------------------------------------------------------------

def fake_systemctl(tmp_path: Path) -> dict[str, str]:
    """A systemctl that does nothing, first on PATH. systemd-analyze stays real."""
    bin_dir = tmp_path / "fakebin"; bin_dir.mkdir()
    (bin_dir / "systemctl").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "systemctl").chmod(0o755)
    return {"PATH": f"{bin_dir}:{os.environ['PATH']}"}


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze is not installed")
def test_install_writes_checked_units_a_closed_env_file_and_keeps_edits(tmp_path: Path) -> None:
    xdg = tmp_path / "xdg"
    fake = {"XDG_CONFIG_HOME": str(xdg), **fake_systemctl(tmp_path)}
    r = run(["scripts/install.sh"], fake)
    assert r.returncode == 0, r.stderr + r.stdout
    units = sorted(p.name for p in (xdg / "systemd" / "user").iterdir())
    assert units == sorted(p.name for p in (ROOT / "deploy" / "systemd").iterdir())
    env_file = xdg / "nullshift" / "env"
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    assert stat.S_IMODE(env_file.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE((ROOT / "var").stat().st_mode) == 0o700, "var/ holds logs and artifacts"
    for f in [env_file, *(xdg / "systemd" / "user").iterdir()]:
        text = f.read_text()
        assert "@ROOT@" not in text, f"{f.name} still has the placeholder"
        assert str(ROOT) in text or f.name.endswith(".timer"), f.name
    # a second run keeps an edited env file
    env_file.write_text(env_file.read_text() + "\nNS_WORKER_TENANTS=11111111-1111-1111-1111-111111111111\n")
    assert run(["scripts/install.sh"], fake).returncode == 0
    assert "NS_WORKER_TENANTS=1111" in env_file.read_text()
    # uninstall removes the units and keeps the settings
    u = run(["scripts/install.sh", "--uninstall"], fake)
    assert u.returncode == 0, u.stderr
    assert not list((xdg / "systemd" / "user").glob("nullshift-*")) and env_file.exists()


def test_install_refuses_an_unknown_option() -> None:
    r = run(["scripts/install.sh", "--bogus"])
    assert r.returncode == 2 and "usage" in r.stderr


def test_units_run_without_root_with_limits_and_a_closed_file_system() -> None:
    for f in (ROOT / "deploy" / "systemd").glob("*.service"):
        t = f.read_text()
        assert "User=root" not in t, f.name
        if f.name == "nullshift-postgres.service":
            continue
        for must in ("NoNewPrivileges=yes", "PrivateTmp=yes"):
            assert must in t, (f.name, must)
        assert not re.search(r"^Environment=.*(PASSWORD|TOKEN|KEY)=", t, re.MULTILINE), f.name


def test_the_env_example_names_every_setting_the_services_read() -> None:
    """A setting that is read but not shown in env.example is a setting the operator will not find."""
    shown = set(re.findall(r"^#?(NS_[A-Z0-9_]+)=", (ROOT / "deploy" / "env.example").read_text(), re.MULTILINE))
    used: set[str] = set()
    for pat in ("src/**/*.py", "ui-rs/ns-ui/src/*.rs"):
        for f in ROOT.glob(pat):
            used |= set(re.findall(r"\bNS_[A-Z0-9_]+", f.read_text()))
    other_programs = {"NS_GW_CURSOR_TTL", "NS_GW_DSN", "NS_GW_DSN_FILE", "NS_GW_GRANTS", "NS_GW_KEY", "NS_GW_KEY_FILE",
                      "NS_GW_PAGE_ROWS", "NS_GW_PORT", "NS_GW_RATE_LIMIT", "NS_GW_READER_TTL", "NS_GW_STORE",  # pull gateway: own runbook
                      "NS_KC_GATE_PORT", "NS_KC_UPSTREAM"}  # LAN mode of the dev launcher
    assert sorted(used - shown - other_programs) == []
    assert not (shown - used), f"env.example shows settings no program reads: {shown - used}"


def test_env_example_holds_no_secret_value() -> None:
    for line in (ROOT / "deploy" / "env.example").read_text().splitlines():
        if line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        assert not re.search(r"(PASSWORD|TOKEN|KEY|PEPPER)$", k) or k.endswith("_KEY") and "TLS" in k, line
        assert not re.fullmatch(r"[0-9a-f]{32,}", v), f"{k} looks like a secret"


# ---- rotate_secret.sh ----------------------------------------------------------------------------

@pytest.fixture
def throwaway_role(tmp_path: Path):  # type: ignore[no-untyped-def]
    name = "ns_rot_" + uuid.uuid4().hex[:8]
    sec = tmp_path / "sec"
    sec.mkdir(mode=0o700)
    shutil.copy(SECRETS / "nsadmin", sec / "nsadmin")
    (sec / "nsadmin").chmod(0o600)
    (sec / name).write_text("oldpassword\n")
    (sec / name).chmod(0o600)
    with psycopg.connect(dsn("nsadmin", "postgres"), autocommit=True) as a:
        a.execute(f"CREATE ROLE {name} LOGIN PASSWORD 'oldpassword'")  # type: ignore[call-overload]
        yield name, sec
        a.execute(f"DROP ROLE IF EXISTS {name}")  # type: ignore[call-overload]


def can_login(role: str, pw: str) -> bool:
    try:
        psycopg.connect(f"host=127.0.0.1 port={PORT} dbname=postgres user={role} password={pw}").close()
        return True
    except psycopg.OperationalError:
        return False


def test_rotate_changes_the_password_and_the_file_together(throwaway_role: tuple[str, Path]) -> None:
    role, sec = throwaway_role
    assert can_login(role, "oldpassword")
    r = run(["scripts/rotate_secret.sh", role, str(sec)], {"NS_PG_PORT": str(PORT)})
    assert r.returncode == 0, r.stderr
    new = (sec / role).read_text().strip()
    assert new != "oldpassword" and len(new) >= 32
    assert stat.S_IMODE((sec / role).stat().st_mode) == 0o600
    assert not can_login(role, "oldpassword") and can_login(role, new)
    assert new not in r.stdout + r.stderr, "the new password was printed"
    assert not [p for p in sec.iterdir() if p.name.startswith(".rot")], "a temporary file was left"


@pytest.mark.parametrize("args, code, words", [
    (["nsadmin"], 2, "by hand"), (["Bad-Name"], 2, "bad role"), (["ns_no_such_file_x"], 2, "no secret file"),
    ([], 2, "usage"),
])
def test_rotate_refuses_bad_requests(throwaway_role: tuple[str, Path], args: list[str], code: int, words: str) -> None:
    _role, sec = throwaway_role
    r = run(["scripts/rotate_secret.sh", *args[:1], str(sec)] if args else ["scripts/rotate_secret.sh"],
            {"NS_PG_PORT": str(PORT)})
    assert r.returncode == code and words in r.stderr


def test_a_failed_database_change_keeps_the_old_secret_file(throwaway_role: tuple[str, Path]) -> None:
    _role, sec = throwaway_role
    (sec / "ns_ghost_role").write_text("keep-me\n")  # a file for a role that does not exist
    (sec / "ns_ghost_role").chmod(0o600)
    r = run(["scripts/rotate_secret.sh", "ns_ghost_role", str(sec)], {"NS_PG_PORT": str(PORT)})
    assert r.returncode != 0
    assert (sec / "ns_ghost_role").read_text() == "keep-me\n"
    assert not [p for p in sec.iterdir() if p.name.startswith(".rot")]


# ---- add_tenant.py -------------------------------------------------------------------------------

def test_add_tenant_dry_run_creates_one_tenant_and_is_idempotent(db: str) -> None:
    name = "Acme " + uuid.uuid4().hex[:6]
    base = ["uv", "run", "python", "scripts/add_tenant.py", "--name", name, "--source-id", "hr-acme", "--db", db]
    env = {"NS_PG_PORT": str(PORT)}
    count = "SELECT count(*) FROM tenant WHERE name = %s"
    with psycopg.connect(dsn("nsadmin", db), autocommit=True) as c:
        dry = run([*base, "--dry-run"], env)
        assert dry.returncode == 0 and '"created": "dry-run"' in dry.stdout, dry.stderr
        assert c.execute(count, (name,)).fetchone() == (0,), "a dry run wrote a row"  # type: ignore[call-overload]
        first = run(base, env)
        assert first.returncode == 0 and '"created": "yes"' in first.stdout, first.stderr
        again = run(base, env)
        assert '"created": "no"' in again.stdout
        assert c.execute(count, (name,)).fetchone() == (1,)  # type: ignore[call-overload]
        assert c.execute("SELECT count(*) FROM identity_domain d JOIN tenant t ON t.id = d.tenant_id"
                         " WHERE t.name = %s", (name,)).fetchone() == (1,)  # type: ignore[call-overload]
        bad = run([*base[:-2], "--db", db, "--name", "   "], env)
    assert bad.returncode == 2 and "refuse" in bad.stderr


def test_services_survive_a_database_stop_and_uninstall_disables_every_unit() -> None:
    """Found by the real systemd drill: Requires= stopped the review app with the database,
    and --uninstall left nullshift-postgres running."""
    for name in ("review", "publish", "reconcile"):
        t = (ROOT / "deploy" / "systemd" / f"nullshift-{name}.service").read_text()
        assert "Wants=nullshift-postgres.service" in t and "Requires=" not in t, name
    script = (ROOT / "scripts" / "install.sh").read_text()
    disable = next(line for line in script.splitlines() if "disable --now" in line)
    for unit in ("backup.timer", "ui", "postgres", "review", "publish", "reconcile"):
        assert f"nullshift-{unit}" in disable, unit
