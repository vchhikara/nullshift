# ruff: noqa: F811
"""REV-NAMES: placeholder names exist only in demo evidence. The screens show them only when the evidence carries a
valid one, as "name (emp-code)". Without a name, or with a bad one, they show the code alone.
The real producer never emits a name: see tests/safety/test_assessed_release.py."""
import re

from fastapi.testclient import TestClient
from test_review_ui import UI, loaded, ui  # noqa: F401  (fixtures)

from opfix import stream  # noqa: F401  (fixture)

CODE = r"emp-[0-9a-f]{8}"


def seed_names(n: int) -> dict[str, object]:
    return {f"E{i:05d}": f"Sample Person {i:04d}" for i in range(n)}


def test_a_name_shows_before_the_code_in_json_and_html(ui: UI) -> None:
    b, _, _ = ui.batch(4, names=seed_names(4))
    h = ui.h("rita", "reviewer")
    a = ui.client.get(f"/api/batches/{b}", headers=h).json()["assessment"]
    assert [c["name"] for c in a["changes"]] == [f"Sample Person {i:04d}" for i in range(4)]
    assert [e["name"] for e in a["impact"]["effects"]] == [c["name"] for c in a["changes"]]  # same id, same name
    html = ui.client.get(f"/batches/{b}", headers=h).text
    cells = re.findall(rf"Sample Person \d{{4}} \({CODE}\)", html)
    assert len(cells) == 8  # four in the effects table, four in the changes table
    assert not re.search(r"E0000\d", html)  # the raw id never shows


def test_without_a_name_only_the_code_shows(ui: UI) -> None:
    b, _, _ = ui.batch(4)
    h = ui.h("rita", "reviewer")
    a = ui.client.get(f"/api/batches/{b}", headers=h).json()["assessment"]
    assert all("name" not in x for x in a["changes"] + a["impact"]["effects"])
    html = ui.client.get(f"/batches/{b}", headers=h).text
    assert "Sample Person" not in html and len(re.findall(CODE, html)) >= 4


def test_a_bad_name_is_dropped_and_html_is_escaped(ui: UI) -> None:
    bad: dict[str, object] = {"E00000": "<script>alert(1)</script>", "E00001": "x" * 41, "E00002": 7,
                              "E00003": "Line\nBreak", "E00004": "O'Neil Sample"}
    b, _, _ = ui.batch(5, names=bad)
    h = ui.h("rita", "reviewer")
    a = ui.client.get(f"/api/batches/{b}", headers=h).json()["assessment"]
    assert [c.get("name") for c in a["changes"]] == [None, None, None, None, "O'Neil Sample"]
    html = ui.client.get(f"/batches/{b}", headers=h).text
    assert "<script>alert" not in html and "xxxxxxxx" not in html
    assert "O&#x27;Neil Sample (emp-" in html


def test_names_follow_the_same_scope_rules(ui: UI) -> None:
    b, _, _ = ui.batch(2, names=seed_names(2))
    other = TestClient(ui.client.app, raise_server_exceptions=False)
    assert other.get(f"/api/batches/{b}").status_code == 401  # no token, no names
