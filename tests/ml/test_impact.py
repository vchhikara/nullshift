"""ML-08: predicted effect set against the independent mock IGA ledger (own process)."""
import json
import uuid
from typing import Any

from igafix import MockIga
from nullshift.impact.evaluate import evaluate
from nullshift.twin.policy import POLICY_VERSION


def r(i: str, title: str = "Engineer L2", priv: bool = False, status: str = "active") -> dict[str, Any]:
    return {"id": i, "status": status, "manager_id": "M", "department": "D1", "title": title,
            "privileged": priv}


def body(rows: dict[str, Any]) -> bytes:
    return b"".join(json.dumps(v, sort_keys=True).encode() + b"\n" for _, v in sorted(rows.items()))


def test_predicted_effects_equal_target_ledger(iga: MockIga) -> None:
    base = {"A": r("A"), "B": r("B"), "C": r("C", "Ops L3", True)}
    cand = {**base, "B": r("B", "Ops L3", True), "D": r("D"), "C": r("C", status="terminated")}
    del cand["A"]
    dom = uuid.uuid4()
    c = iga.client("push", timeout=5)
    assert c.send(uuid.uuid4(), dom, 1, body(base)).status == 200
    before = len(iga.effects())
    pred = evaluate(base, cand)
    assert c.send(uuid.uuid4(), dom, 2, body(cand)).status == 200
    seen = {(e["subject"], e["action"]) for e in iga.effects()[before:]}
    assert seen == set(pred["effects"])  # no false and no missing effects
    assert pred["privileged_grants"] == ["B"] and pred["privileged_removals"] == ["C"]
    assert pred["flag_disagrees_with_policy"] == []


def test_stale_policy_is_not_predicted_and_unknown_titles_are_reported() -> None:
    assert evaluate({}, {}, "roles-0")["status"] == "stale"
    out = evaluate({}, {"X": r("X", "Wizard")})
    assert out["unknown_policy_coverage"] == ["X"] and out["policy_version"] == POLICY_VERSION
