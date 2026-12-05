"""Helpers for downgrades: read the SQL text an earlier migration wrote, so a downgrade restores it exactly."""
import importlib.util
import re
from pathlib import Path

VERSIONS = Path(__file__).with_name("versions")


def src(mod: str, attr: str) -> str:
    spec = importlib.util.spec_from_file_location(mod, VERSIONS / f"{mod}.py")
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return str(getattr(m, attr))


def func(mod: str, attr: str, name: str) -> str:
    """The `CREATE FUNCTION name(...) ... $$;` block, as CREATE OR REPLACE."""
    hit = re.search(rf"CREATE (?:OR REPLACE )?FUNCTION {name}\(.*?\$\$;", src(mod, attr), re.S)
    assert hit, name
    return hit.group(0).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION")


def view(mod: str, attr: str, name: str) -> str:
    hit = re.search(rf"CREATE (?:OR REPLACE )?VIEW {name} AS.*?;\n", src(mod, attr), re.S)
    assert hit, name
    return hit.group(0).replace("CREATE VIEW", "CREATE OR REPLACE VIEW")


def mod(name: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, VERSIONS / f"{name}.py")
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
