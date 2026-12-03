"""What a detector may see. No truth field exists here (SIM-02)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ObservedDay:
    day: int
    date: str
    split: str
    rows: dict[str, dict[str, Any]]  # full observed state after the day
    changes: dict[str, dict[str, Any] | None]  # id -> new row, None = removed
    plans: list[dict[str, Any]] = field(default_factory=list)  # authenticated plan records
