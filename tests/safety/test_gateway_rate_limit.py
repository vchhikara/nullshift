# ruff: noqa: F811
"""B10 for the gateway: a per-client rate limit on the data routes. A 429 answers before any database call
and releases nothing. Two clients have two budgets. Health paths are not limited."""

from test_pull_gateway import rig  # noqa: F401

from delfix import Rig
from gwfix import gateway
from nullshift.gateway.app import DEFAULT_RATE


def test_a_client_over_its_budget_gets_a_plain_429_and_another_client_is_unaffected(rig: Rig, db: str) -> None:
    other = rig.world.tenant()
    other_dom = rig.world.domain(other)
    with gateway(db, rig.store.root, {"a": (rig.tenant, rig.domain), "b": (other, other_dom)},
                 NS_GW_RATE_LIMIT="5") as gw:
        codes = [gw.pages("bad.cursor", "a").status_code for _ in range(8)]
        assert codes[:5] == [400] * 5  # inside the budget: the normal answer (a bad cursor)
        assert codes[5:] == [429] * 3
        r = gw.pages("bad.cursor", "a")
        assert r.status_code == 429 and "Too many requests" in r.json()["detail"] and "retry-after" in r.headers
        assert gw.open(rig.domain, "a").status_code == 429  # every data route shares the budget
        assert gw.pages("bad.cursor", "b").status_code == 400  # another token has its own budget


def test_the_default_budget_is_high_enough_for_a_big_pull() -> None:
    assert DEFAULT_RATE >= 6000  # one request per page: 1M lines at 1,000 per page need 1,000 requests
