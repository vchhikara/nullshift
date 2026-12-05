"""C8: the health window follows the real cycle time."""
from nullshift.health import check_doc, cycle_bound

BASE = {"interval": 5, "consecutive_failures": 0}


def test_old_rule_would_fail_a_slow_but_healthy_worker() -> None:
    # cycle takes 100 s, so 110 s pass between two records. 3 * 5 + 30 = 45 s would call this dead.
    d = {**BASE, "last_cycle": 1000.0, "last_duration": 100.0, "busy_since": None}
    assert check_doc(d, now=1110.0)[0]


def test_running_slow_cycle_is_healthy_and_a_hung_one_is_not() -> None:
    d = {**BASE, "last_cycle": 1000.0, "last_duration": 100.0, "busy_since": 1005.0}
    assert check_doc(d, now=1200.0)[0]  # 195 s into a cycle that usually takes 100 s
    assert not check_doc(d, now=1005.0 + 3 * 100 + 30 + 5 + 1)[0]  # hung


def test_idle_worker_with_fast_cycles_still_fails_after_the_short_window() -> None:
    d = {**BASE, "last_cycle": 1000.0, "last_duration": 0.1, "busy_since": None}
    assert check_doc(d, now=1040.0)[0]
    assert not check_doc(d, now=1060.0)[0]


def test_repeated_failures_are_unhealthy() -> None:
    d = {**BASE, "last_cycle": 1000.0, "last_duration": 1, "busy_since": None, "consecutive_failures": 3}
    assert not check_doc(d, now=1001.0)[0]


def test_first_cycle_with_a_big_backlog_is_not_hung_inside_the_settings_bound() -> None:
    d = {**BASE, "last_cycle": 1000.0, "last_duration": 0.0, "busy_since": 1000.0}
    assert not check_doc(d, now=1100.0)[0]  # no bound: 100 s is over 3 * 0 + 30 + 5
    assert check_doc(d, now=1100.0, bound=cycle_bound({"NS_IGA_TIMEOUT": "10", "NS_WORKER_BUDGET": "10"}))[0]
    assert not check_doc(d, now=1300.0, bound=200.0)[0]
