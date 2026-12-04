"""API-02: the layers stay apart. These rules hold today. A new import that breaks one fails here.

Rules (checked on the import statements of every module, with `ast`):
1. Pure code does not touch a network, a web framework or a database: detect, impact, twin.
2. The release kernel (`control`) does not import the screens, the delivery code or the gateway.
3. The screens do not import the delivery code (they only read what the database shows).
4. `ingest` does not import the screens or the delivery code.
5. Nothing under src imports from tests or scripts."""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "nullshift"
IO = {"psycopg", "httpx", "fastapi", "starlette", "uvicorn", "requests", "socket", "subprocess", "sqlalchemy"}


def imports(f: Path) -> set[str]:
    out: set[str] = set()
    for n in ast.walk(ast.parse(f.read_text())):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            base = ("." * n.level) + (n.module or "")
            out.add(base)
            out |= {f"{base}.{a.name}" for a in n.names}
    return out


def of(pkg: str) -> dict[str, set[str]]:
    return {str(f.relative_to(SRC)): imports(f) for f in sorted((SRC / pkg).rglob("*.py"))}


def hits(pkg: str, banned: set[str]) -> list[str]:
    bad = []
    for name, imps in of(pkg).items():
        for i in imps:
            top = i.lstrip(".")
            if any(top == b or top.startswith(b + ".") for b in banned):
                bad.append(f"{name} imports {i}")
    return bad


def test_pure_packages_have_no_io_imports() -> None:
    for pkg in ("detect", "impact", "twin"):
        assert hits(pkg, IO) == [], pkg


def test_the_release_kernel_does_not_reach_up() -> None:
    up = {"nullshift.review", "nullshift.delivery", "nullshift.gateway", "nullshift.worker", "fastapi", "httpx"}
    assert hits("control", up) == []


def test_the_screens_do_not_import_delivery_code() -> None:
    assert hits("review", {"nullshift.delivery", "nullshift.gateway", "nullshift.worker"}) == []


def test_ingest_does_not_import_screens_or_delivery() -> None:
    assert hits("ingest", {"nullshift.review", "nullshift.delivery", "nullshift.gateway"}) == []


def test_nothing_in_src_imports_tests_or_scripts() -> None:
    bad = [f"{f.relative_to(SRC)}: {i}" for f in SRC.rglob("*.py") for i in imports(f)
           if i.split(".")[0] in ("tests", "scripts", "conftest", "benchmarks")]
    assert bad == []
