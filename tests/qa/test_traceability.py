"""QA-04: every requirement has a row in the map, and the map names files that exist. No fake status."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DETAIL = (ROOT / "docs" / "plan-detail.md").read_text()
REQS = ROOT / "knowledge" / "engineering" / "requirements"


def required_ids() -> set[str]:
    ids: set[str] = set()
    for f in REQS.glob("*.md"):
        ids |= set(re.findall(r"^\| ([A-Z]+-\d\d) \|", f.read_text(), re.MULTILINE))
    return ids


def rows() -> dict[str, list[str]]:
    sec = DETAIL[DETAIL.index("## 8. Requirement-to-test map"):DETAIL.index("## 9.")]
    out: dict[str, list[str]] = {}
    for m in re.finditer(r"^\| ([A-Z]+-\d\d) \|(.*)\|\s*$", sec, re.MULTILINE):
        out[m.group(1)] = [c.strip() for c in m.group(2).split("|")]
    return out


def test_every_requirement_id_has_exactly_one_row() -> None:
    ids = required_ids()
    assert len(ids) == 62, len(ids)
    assert set(rows()) == ids
    assert len(re.findall(r"^\| [A-Z]+-\d\d \|", DETAIL, re.MULTILINE)) == 62


def test_every_row_has_a_status() -> None:
    for i, cells in rows().items():
        assert len(cells) >= 3 and cells[-1], f"{i} has no status"


def test_every_named_file_exists() -> None:
    pat = re.compile(r"\b((?:tests|docs|scripts|runbooks|src|benchmarks|deploy|migrations|services)/[\w./-]*\.(?:py|md|yml|json|sh|toml|rs|tla))")
    missing = []
    for i, cells in rows().items():
        for p in pat.findall(" ".join(cells[1:])):
            if not (ROOT / p).exists():
                missing.append(f"{i}: {p}")
    assert missing == []


def test_a_row_that_claims_a_pass_names_a_test_or_a_document() -> None:
    for i, cells in rows().items():
        status = cells[-1].lower()
        if status.startswith(("not started", "not done")) or "blocked" in status:
            continue
        assert re.search(r"(tests|docs|scripts|runbooks|src|benchmarks|deploy)/", cells[-1]), f"{i}: status names no evidence"
