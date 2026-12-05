"""Role policy and title format. One source for truth and for the corruption functions."""
from __future__ import annotations

import re
from typing import Any

POLICY_VERSION = "ent-1"  # F15: the catalog in impact/catalog-1.json replaced the title rule roles-1
_T = re.compile(r"^([A-Za-z]+) L(\d)")


def privileged(family: str, grade: int) -> bool:
    return (family == "Ops" and grade >= 3) or (family == "Finance" and grade >= 4) or grade >= 5


def role_policy() -> dict[str, Any]:
    return {"version": POLICY_VERSION, "rules": [
        {"family": "Ops", "min_grade": 3}, {"family": "Finance", "min_grade": 4},
        {"family": "*", "min_grade": 5}]}


def parse(title: str | None) -> tuple[str, int] | None:
    m = _T.match(title or "")
    return (m[1], int(m[2])) if m else None


def grade(row: dict[str, Any] | None) -> int:
    p = parse(row["title"]) if row else None
    return p[1] if p else 0
