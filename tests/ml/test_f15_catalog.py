"""F15: the role-to-entitlement catalog replaces the title rule roles-1. SYNTHETIC entitlement
model for the twin. It does not replace a real IGA model."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from nullshift.impact import catalog
from nullshift.impact.catalog import CATALOG, CatalogError
from nullshift.impact.evaluate import evaluate
from nullshift.twin.policy import POLICY_VERSION


def r(title: str, **kw: Any) -> dict[str, Any]:
    return {"id": "a", "status": "active", "manager_id": None, "department": "D1", "title": title,
            "privileged": False, **kw}


def test_catalog_has_version_digest_tiers_and_pairs() -> None:
    assert CATALOG.version == POLICY_VERSION == "ent-1"
    assert len(CATALOG.digest) == 64 and CATALOG.sod and set(CATALOG.tiers.values()) == {1, 2, 3}
    assert json.loads(catalog.PATH.read_text())["synthetic"] is True


def test_a_changed_byte_fails_to_load(tmp_path: Path) -> None:
    p = tmp_path / "catalog-1.json"
    shutil.copy(catalog.PATH, p)
    assert catalog.load(p).digest == CATALOG.digest
    p.write_text(p.read_text().replace('"fin.payment-approve": 3', '"fin.payment-approve": 1', 1))
    with pytest.raises(CatalogError):
        catalog.load(p)


def test_a_wrong_version_fails_to_load(tmp_path: Path) -> None:
    doc = json.loads(catalog.PATH.read_text())
    doc["version"] = "roles-1"
    doc["digest"] = catalog.digest_of(doc)
    p = tmp_path / "c.json"
    p.write_text(json.dumps(doc))
    with pytest.raises(CatalogError):
        catalog.load(p)


def test_forbidden_pair_from_a_second_role_is_flagged() -> None:
    out = evaluate({"a": r("Finance L4")}, {"a": r("Finance L4", custom={"extra_role": "Finance-L3"})})
    assert out["sod_violations"] == [{"id": "a", "pair": ["fin.payment-create", "fin.payment-approve"]}]


def test_a_pair_the_base_already_had_is_not_a_new_flag() -> None:
    both = r("Finance L4", custom={"extra_role": "Finance-L3"})
    assert evaluate({"a": both}, {"a": dict(both)})["sod_violations"] == []


def test_title_only_changes_do_not_form_a_pair_and_a_different_family_pair_is_found() -> None:
    assert evaluate({"a": r("Finance L3")}, {"a": r("Finance L4")})["sod_violations"] == []
    out = evaluate({"a": r("Ops L4")}, {"a": r("Ops L4", custom={"extra_role": "Engineer-L4"})})
    assert [v["pair"] for v in out["sod_violations"]] == [["ops.prod-admin", "eng.prod-deploy"]]


def test_tier3_grant_is_listed_only_when_a_new_tier3_entitlement_appears() -> None:
    assert evaluate({"a": r("Ops L3")}, {"a": r("Ops L4")})["tier3_grants"] == ["a"]
    assert evaluate({"a": r("Ops L4")}, {"a": r("Ops L4")})["tier3_grants"] == []
    assert evaluate({"a": r("Engineer L1")}, {"a": r("Engineer L2")})["tier3_grants"] == []
    assert evaluate({}, {"a": r("Finance L4")})["tier3_grants"] == ["a"]  # a new person
    assert evaluate({"a": r("Ops L4")}, {"a": r("Ops L4", status="terminated")})["tier3_grants"] == []


def test_report_names_the_catalog_and_a_stale_policy_version_is_refused() -> None:
    out = evaluate({}, {})
    assert out["catalog"] == {"version": "ent-1", "digest": CATALOG.digest, "synthetic": True}
    assert evaluate({}, {}, "roles-1")["status"] == "stale"
