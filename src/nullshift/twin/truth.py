"""Truth labels. Only the evaluator and the scenario writer import this module."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from typing import Any

FAULT_FAMILIES = ("bulk_designation", "correlated_org", "privileged_exposure", "mass_status",
                  "graph_corruption", "gradual", "integrity", "mapping_change")
LEGIT_KINDS = ("reorg", "title_revision", "promotion_burst", "relocation", "acquisition")


@dataclass
class Label:
    day: int
    cls: str  # "fault", "legit" or "repair"
    kind: str  # fault family, legit kind, or "repair"
    episode: str
    n_ids: int
    ids_digest: str
    evidence: bool = False  # legit only: a plan record exists
    mock_fault: str | None = None  # integrity family: fault to set on the mock source
    extra: dict[str, Any] = field(default_factory=dict)

    def dict(self) -> dict[str, Any]:
        return asdict(self)


def ids_digest(ids: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()
