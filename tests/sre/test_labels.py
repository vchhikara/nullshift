"""Both screens use the same plain words. A raw name never reaches a reviewer."""
import re
from pathlib import Path

import pytest

from nullshift.review import labels

RUST = (Path(__file__).resolve().parents[2] / "ui-rs" / "ns-ui" / "src" / "labels.rs").read_text()


def rust_map(fn: str) -> dict[str, str]:
    body = re.search(rf"pub fn {fn}\(k: &str\) -> String \{{\s*match k \{{(.*?)other =>", RUST, re.DOTALL)
    assert body, fn
    out: dict[str, str] = {}
    for keys, text in re.findall(r'((?:"[a-z_]+"\s*\|?\s*)+)=>\s*"([^"]+)"', body.group(1)):
        for k in re.findall(r'"([a-z_]+)"', keys):
            out[k] = text
    return out


@pytest.mark.parametrize("fn, table", [("measure", labels.MEASURE), ("field", labels.FIELD),
                                       ("action", labels.ACTION), ("event", labels.EVENT),
                                       ("state", labels.STATE)])
def test_python_and_rust_say_the_same_words(fn: str, table: dict[str, str]) -> None:
    assert rust_map(fn) == table


def test_unknown_names_become_readable_words() -> None:
    assert labels.measure("n_odd_thing") == "Number of odd thing"
    assert labels.field("cost_center") == "Cost center" and labels.state("brand_new") == "Brand new"


def test_no_label_looks_like_code() -> None:
    for t in (labels.MEASURE, labels.FIELD, labels.ACTION, labels.EVENT, labels.STATE):
        for text in t.values():
            assert "_" not in text and text[0].isupper(), text
