"""Worker health rule (C8). The window follows the real cycle time.

The record holds `last_cycle` (end of the last cycle), `last_duration` (seconds that cycle took) and
`busy_since` (start of the running cycle, or null). A slow cycle is healthy while it runs for no more
than 3 times its last duration plus 30 seconds. A hung cycle is not."""
from __future__ import annotations

from typing import Any

MAX_FAILS = 3  # same value as worker.MAX_FAILS


def window(interval: float, last_duration: float) -> float:
    return 3 * interval + 30 + 2 * last_duration


def check_doc(d: dict[str, Any], now: float, max_fails: int = MAX_FAILS) -> tuple[bool, str]:
    interval = float(d.get("interval", 5))
    dur = float(d.get("last_duration", 0))
    busy = d.get("busy_since")
    if busy is not None and now - float(busy) > 3 * dur + 30 + interval:
        return False, f"cycle running for {now - float(busy):.0f} seconds (last cycle took {dur:.0f})"
    age = now - float(d.get("last_cycle", 0))
    if busy is None and age > window(interval, dur):
        return False, f"last cycle was {age:.0f} seconds ago"
    if int(d.get("consecutive_failures", 0)) >= max_fails:
        return False, f"{d['consecutive_failures']} cycles failed in a row"
    return True, f"ok, last cycle {age:.0f} seconds ago"
