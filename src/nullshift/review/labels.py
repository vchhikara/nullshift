"""Plain-language names for the raw names in the evidence. The Rust screen has the same words in
`ui-rs/ns-ui/src/labels.rs`. `tests/sre/test_labels.py` fails when the two lists differ.
An unknown name falls back to a readable form of itself, so a new field never shows as code."""
from __future__ import annotations

MEASURE = {
    "n_add": "New people added", "n_rem": "People removed", "n_chg": "People whose records changed",
    "n_changes": "People whose records changed", "n_dept": "Department changes",
    "n_dept_moves": "Department changes", "n_title": "Job title changes", "n_mgr": "Manager changes",
    "n_status": "Employment status changes", "n_priv": "Privileged access changes",
    "n_cross_mgr": "Moves to a manager in another group",
    "n_cycle": "Reporting loops (A reports to B, B to A)", "n_orphan": "People left without a manager",
    "n_rare_dept": "Departments rarely seen before", "n_rare_title": "Job titles rarely seen before",
    "n_unseen": "Values never seen before", "n_fam_mis": "Job titles that do not fit the department",
    "n_pol_viol": "Policy rule violations",
}
FIELD = {"id": "Employee", "status": "Employment status", "manager_id": "Manager", "department": "Department",
         "title": "Job title", "privileged": "Privileged access"}
ACTION = {"update": "Change existing access", "add": "Give new access", "create": "Give new access",
          "grant": "Give new access", "remove": "Remove access", "delete": "Remove access",
          "revoke": "Remove access", "disable": "Remove access"}
EVENT = {"review_recommend": "Recommended for approval", "decision_approve": "Approved",
         "decision_reject": "Rejected", "decision_supersede": "Replaced by a newer batch",
         "approve": "Approval written to the audit log", "reject": "Rejection written to the audit log"}
STATE = {"held": "Waiting for a decision", "approved": "Approved, not yet delivered", "rejected": "Rejected",
         "superseded": "Replaced by a newer batch", "publishing": "Being delivered",
         "reconciled": "Delivered and checked", "uncertain": "Delivery result unclear",
         "manual_recovery": "Needs manual recovery", "receiving": "Being prepared", "sealed": "Being prepared",
         "assessing": "Being prepared"}


def humanize(k: str) -> str:
    t = f"number of {k[2:]}" if k.startswith("n_") else k
    t = t.replace("_", " ")
    return t[:1].upper() + t[1:]


def _of(table: dict[str, str], k: str) -> str:
    return table.get(k) or humanize(k)


def measure(k: str) -> str:
    return _of(MEASURE, k)


def field(k: str) -> str:
    return _of(FIELD, k)


def action(k: str) -> str:
    return _of(ACTION, k)


def event(k: str) -> str:
    return _of(EVENT, k)


def state(k: str) -> str:
    return _of(STATE, k)

NO_REASON = "no single reason found"  # B6: shown when no single measure explains a hold
