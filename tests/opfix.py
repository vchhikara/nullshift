"""Feature streams from the twin for model lifecycle tests. Development seed only, days 0-574
(train, calibration, development). No test split and no hidden config is read here."""
from dataclasses import dataclass
from typing import Any

import pytest

from nullshift.detect import bank
from nullshift.twin.config import make
from nullshift.twin.scenario import simulate

ML = ("bulk_designation", "correlated_org", "privileged_exposure", "mass_status",
      "graph_corruption", "gradual", "mapping_change")
LAST_DAY = 574


@dataclass
class Day:
    day: int
    iso: str
    f: dict[str, float]
    fault: bool
    clean: bool  # no label of any kind


@pytest.fixture(scope="session")
def stream() -> list[Day]:
    st = bank.Stream()
    days: list[Day] = []
    labs: list[Any] = []
    for od, ls in simulate(make(1001)):
        if od.day > LAST_DAY:
            break
        f, _ = st.features(od)
        days.append(Day(od.day, od.date, f, False, True))
        labs += ls
    for lb in labs:
        span = range(lb.day, lb.day + (lb.extra.get("days", 1) if lb.kind == "gradual" else 1))
        for x in span:
            if x < len(days):
                days[x].clean = False
                if lb.cls == "fault" and lb.kind in ML:
                    days[x].fault = True
    return days
