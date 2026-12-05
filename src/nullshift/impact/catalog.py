"""Role-to-entitlement catalog (F15, ADR-0017). It replaces the title rule `roles-1`.

SYNTHETIC entitlement model for the twin. It does not replace a real IGA entitlement model and no
real system was mapped. The file has a version and a digest. A changed byte fails to load.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from nullshift.twin.policy import POLICY_VERSION, parse

PATH = Path(__file__).with_name("catalog-1.json")


class CatalogError(Exception):
    """The catalog file is changed, stale or malformed. Nothing may be evaluated with it."""


def digest_of(doc: dict[str, Any]) -> str:
    body = {k: v for k, v in doc.items() if k != "digest"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Catalog:
    version: str
    digest: str
    tiers: dict[str, int]
    ladders: dict[str, list[list[Any]]]  # family -> [[min_grade, max_grade, [entitlements]], ...]
    sod: tuple[tuple[str, str], ...]

    def for_role(self, family: str, grade: int) -> frozenset[str]:
        return frozenset(e for lo, hi, es in self.ladders.get(family, []) if lo <= grade <= hi for e in es)

    def entitlements(self, row: dict[str, Any] | None) -> frozenset[str]:
        """Entitlements of an active person: the title role, plus an optional second role in
        `custom["extra_role"]` (for example "Finance-L3"). Unparseable titles give none."""
        if not row or row["status"] != "active":
            return frozenset()
        out: set[str] = set()
        if p := parse(row["title"]):
            out |= self.for_role(*p)
        fam, _, g = str((row.get("custom") or {}).get("extra_role", "")).partition("-L")
        if g.isdigit():
            out |= self.for_role(fam, int(g))
        return frozenset(out)

    def tier3(self, ents: frozenset[str]) -> frozenset[str]:
        return frozenset(e for e in ents if self.tiers[e] >= 3)


def load(path: Path = PATH) -> Catalog:
    doc = json.loads(path.read_text())
    if doc.get("digest") != digest_of(doc):
        raise CatalogError("catalog digest does not match the file content")
    if doc["version"] != POLICY_VERSION:
        raise CatalogError(f"catalog version {doc['version']!r} is not the policy version {POLICY_VERSION!r}")
    tiers: dict[str, int] = doc["tiers"]
    used = {e for lad in doc["ladders"].values() for _, _, es in lad for e in es}
    pairs = tuple((a, b) for a, b in doc["separation_of_duty"])
    if not used <= set(tiers) or not {e for p in pairs for e in p} <= set(tiers):
        raise CatalogError("an entitlement has no tier")
    return Catalog(doc["version"], doc["digest"], tiers, doc["ladders"], pairs)


CATALOG = load()
