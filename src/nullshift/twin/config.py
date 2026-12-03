"""Generator configuration, calendar and the frozen chronology (plan-detail section 9)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta

START = date(2024, 1, 1)  # a Monday
SPLITS = {"train": (0, 364), "calibration": (365, 514), "development": (515, 574),
          "test": (575, 729)}
DEV_SEEDS = (1001, 1002, 1003, 1004, 1005)
HOLIDAYS = {(1, 1), (5, 27), (7, 4), (9, 2), (11, 28), (12, 25)}
FAMILIES = ("Engineer", "Analyst", "Sales", "Ops", "Finance", "Support")
VARIANTS: dict[str, dict[str, float]] = {
    "A": {},
    "B": {"hire_rate": 0.0013, "leave_rate": 0.0012, "move_rate": 0.0007, "span": 9.0},
}


@dataclass(frozen=True)
class Config:
    tenant: str = "synthetic-01"
    population: int = 1000
    seed: int = 1001
    days: int = 730
    variant: str = "A"
    hire_rate: float = 0.0008
    leave_rate: float = 0.0007
    move_rate: float = 0.0004
    promo_rate: float = 0.0003
    fault_rate: float = 0.04  # per family per day, development and test only
    legit_rate: float = 0.03  # per day
    span: float = 14.0  # soft cap on direct reports
    version: str = "twin-1"

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()


def make(seed: int, variant: str = "A", population: int = 1000, **kw: object) -> Config:
    return replace(Config(seed=seed, variant=variant, population=population),
                   **{**VARIANTS[variant], **kw})  # type: ignore[arg-type]


def split_of(day: int) -> str:
    return next(n for n, (a, b) in SPLITS.items() if a <= day <= b)


def date_of(day: int) -> date:
    return START + timedelta(days=day)


def calendar(day: int) -> dict[str, float | bool]:
    """Activity factors for one day: weekend, holiday, month start and end, seasons."""
    d = date_of(day)
    off = d.weekday() >= 5 or (d.month, d.day) in HOLIDAYS
    nxt = d + timedelta(days=1)
    while nxt.weekday() >= 5 or (nxt.month, nxt.day) in HOLIDAYS:
        nxt += timedelta(days=1)
    prev = d - timedelta(days=1)
    while prev.weekday() >= 5 or (prev.month, prev.day) in HOLIDAYS:
        prev -= timedelta(days=1)
    return {
        "off": off,
        "month_start": (not off) and prev.month != d.month,
        "month_end": (not off) and nxt.month != d.month,  # payroll cycle
        "hire_season": 1.5 if d.month in (1, 9) else 1.0,
        "promo_cycle": (d.month in (4, 10)) and d.day <= 3 and not off,
    }
