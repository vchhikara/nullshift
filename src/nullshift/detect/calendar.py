"""Synthetic holiday and promotion calendar (F11). Version `cal-1`.

The dates are invented for the synthetic twin. A real tenant needs its own calendar. The twin
(`twin/config.py`) reads the same list, so the generator and the detector share one source.
"""
from __future__ import annotations

from datetime import date

CALENDAR_VERSION = "cal-1"
HOLIDAYS = frozenset({(1, 1), (5, 27), (7, 4), (9, 2), (11, 28), (12, 25)})  # (month, day)
PROMO_MONTHS = (4, 10)  # promotion cycle: the first three working days of these months
CONTEXTS = ("regular", "off", "promo")


def is_off(d: date) -> bool:
    return d.weekday() >= 5 or (d.month, d.day) in HOLIDAYS


def is_promo(d: date) -> bool:
    return d.month in PROMO_MONTHS and d.day <= 3 and not is_off(d)


def context(iso: str) -> str:
    """One of three weekday contexts: off (weekend or holiday), promo, regular."""
    d = date.fromisoformat(iso)
    return "off" if is_off(d) else ("promo" if is_promo(d) else "regular")

