# ruff: noqa: F811
"""GOV-04: a worker keeps its lease while it works, and never gets back a lease that ran out."""
import time
import uuid
from typing import Any

import psycopg
import pytest
from test_push_delivery import clean, expire_lease, rig  # noqa: F401

from conftest import connect
from delfix import Rig
from nullshift.control.release import tenant_tx


def lease_row(rig: Rig) -> tuple[Any, ...]:
    r = rig.world.row("SELECT domain_id, token, extract(epoch from expires_at - clock_timestamp())"
                      " FROM lease WHERE tenant_id=%s", rig.tenant)
    assert r is not None
    return r


def test_a_slow_send_keeps_its_lease_and_confirms(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    pub = rig.publisher(lease_ttl=2)
    real = pub.target.send
    seen: list[float] = []

    def slow_send(*a: Any) -> Any:
        time.sleep(3.2)  # longer than the lease time of 2 s
        seen.append(lease_row(rig)[2])  # the lease is still alive in the database
        # another worker cannot take the domain while the first one works
        with connect("ns_publisher", rig.db) as c, tenant_tx(c, rig.tenant) as cur:
            cur.execute("SELECT ns_acquire_lease(%s, 'other-worker', 2) AS t", (lease_row(rig)[0],))
            seen.append(cur.fetchone()["t"] or 0)  # type: ignore[index]
        return real(*a)

    pub.target.send = slow_send  # type: ignore[method-assign]
    rep = pub.run_once([rig.tenant])
    assert rep.confirmed == 1 and not rep.refused, rep
    assert seen[0] > 0 and seen[1] == 0, seen
    assert len(rig.iga.ledger()["apply_log"]) == 1
    clean(rig)


def test_the_renewal_stops_after_the_work_ends(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    assert rig.publisher(lease_ttl=2).run_once([rig.tenant]).confirmed == 1
    time.sleep(2.5)
    assert lease_row(rig)[2] <= 0, "the lease is dropped and nothing renews it"


def test_a_lease_that_ran_out_is_never_revived(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    pub = rig.publisher(lease_ttl=3)
    real = pub.target.send

    def send(*a: Any) -> Any:
        expire_lease(rig)  # the lease ran out
        time.sleep(1.6)  # the heartbeat tries once and must be refused
        return real(*a)

    pub.target.send = send  # type: ignore[method-assign]
    rep = pub.run_once([rig.tenant])
    assert rep.confirmed == 0 and rep.refused, rep
    assert lease_row(rig)[2] <= 0
    rig.reconciler(manual_after=1).run_once([rig.tenant])
    assert rig.pointers() == (1, 1)
    clean(rig)


def renew(rig: Rig, role: str, domain: Any, fence: int, ttl: int) -> Any:
    with connect(role, rig.db) as c, tenant_tx(c, rig.tenant) as cur:
        cur.execute("SELECT ns_renew_lease(%s, %s, %s) AS ok", (domain, fence, ttl))
        return cur.fetchone()["ok"]  # type: ignore[index]


def test_the_renew_function_checks_token_expiry_time_and_role(rig: Rig) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    domain = rig.world.row("SELECT domain_id FROM batch WHERE id=%s", b)[0]  # type: ignore[index]
    with connect("ns_publisher", rig.db) as c, tenant_tx(c, rig.tenant) as cur:
        cur.execute("SELECT ns_acquire_lease(%s, 'w1', 30) AS t", (domain,))
        token = cur.fetchone()["t"]  # type: ignore[index]
    assert renew(rig, "ns_publisher", domain, token, 30) is True
    assert renew(rig, "ns_publisher", domain, token + 1, 30) is False, "a wrong token never renews"
    assert renew(rig, "ns_publisher", uuid.uuid4(), token, 30) is False, "a wrong domain never renews"
    for bad in (0, -5, 301):
        with pytest.raises(psycopg.errors.RaiseException):
            renew(rig, "ns_publisher", domain, token, bad)
    for role in ("ns_release", "ns_ingestion", "ns_gateway", "ns_training"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            renew(rig, role, domain, token, 30)
    # another tenant cannot renew this lease even with the right token
    other = rig.world.tenant()
    with connect("ns_publisher", rig.db) as c, tenant_tx(c, other) as cur:
        cur.execute("SELECT ns_renew_lease(%s, %s, 30) AS ok", (domain, token))
        assert cur.fetchone()["ok"] is False  # type: ignore[index]
    expire_lease(rig)
    assert renew(rig, "ns_publisher", domain, token, 30) is False, "an expired lease stays expired"
