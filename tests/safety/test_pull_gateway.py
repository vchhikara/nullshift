"""GOV-03, API-03, API-04 (pull mode): approved-only gateway, activation fence, signed cursors,
pinned generations. The mock IGA pulls over real HTTP and keeps its own ledger."""
import hashlib
import json
from pathlib import Path
from typing import Any

import psycopg
import pytest

from conftest import World, connect
from delfix import Rig, model_invariants, unapproved_effects
from gwfix import Gateway, gateway
from hrfix import MockHr, org, row
from igafix import MockIga
from nullshift.control.release import Refused
from nullshift.control.release import tenant_tx as tx
from nullshift.gateway.app import sign


@pytest.fixture
def rig(db: str, world: World, hr: MockHr, iga: MockIga, tmp_path: Path) -> Rig:
    return Rig(db, world, hr, iga, tmp_path / "art")


def pull(rig: Rig, gw: Gateway, who: str = "a") -> dict[str, Any]:
    s = rig.iga.pull_start(gw.url, gw.tokens[who], rig.domain)
    assert s["ok"], s
    return rig.iga.pull_continue(s["session"])


def test_positive_control_pull_import_and_reconcile(rig: Rig, db: str) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    with gateway(db, rig.store.root, {"a": (rig.tenant, rig.domain)}) as gw:
        out = pull(rig, gw)
    assert out["done"] and rig.state(b) == "uncertain"  # exposed, not yet reconciled
    assert rig.pointers() == (1, 0)
    r = rig.reconciler().run_once([rig.tenant])
    assert r.reconciled == 1 and rig.pointers() == (1, 1)
    led = rig.iga.ledger()
    assert [a["via"] for a in led["apply_log"]] == ["pull"] and len(led["effect"]) == 8
    assert unapproved_effects(rig.world, rig.iga) == []
    model_invariants(rig.world, rig.iga, rig.tenant)
    assert rig.op("mode, state") == ("pull", "CONFIRMED")


def test_only_approved_generations_are_served(rig: Rig, db: str) -> None:
    b, _d, _v = rig.held()  # held, never approved
    with gateway(db, rig.store.root, {"a": (rig.tenant, rig.domain)}) as gw:
        assert gw.open(rig.domain).status_code == 404
        assert gw.pages("x.y").status_code == 400
        assert gw.get("/v1/pages", "a").status_code == 422  # no cursor
        assert gw.post(f"/v1/domains/{rig.domain}/open", "a").status_code == 404
        assert gw.get("/v1/domains", "a").status_code == 404  # no listing route
    assert rig.state(b) == "held" and rig.iga.ledger()["apply_log"] == []


def test_gateway_role_has_no_raw_access(rig: Rig, db: str) -> None:
    rig.held()
    with connect("ns_gateway", db) as c:
        for t in ("batch", "batch_manifest", "batch_part", "decision", "outbox", "operation",
                  "effect_receipt", "lease"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), tx(c, rig.tenant) as cur:
                cur.execute(f"SELECT * FROM {t}")  # type: ignore[call-overload]
        with pytest.raises(psycopg.errors.InsufficientPrivilege), tx(c, rig.tenant) as cur:
            cur.execute("UPDATE batch SET state='publishing'")
        with pytest.raises(psycopg.errors.RaiseException, match="not released"), \
                tx(c, rig.tenant) as cur:
            cur.execute("SELECT ns_gw_view(%s)", (rig.world.row(
                "SELECT id FROM batch WHERE tenant_id=%s", rig.tenant)[0],))  # type: ignore[index]


def test_credentials_are_scoped_to_one_tenant_and_domain(db: str, world: World, hr: MockHr,
                                                         iga: MockIga, tmp_path: Path) -> None:
    a, b = Rig(db, world, hr, iga, tmp_path / "art"), Rig(db, world, hr, iga, tmp_path / "art")
    for r in (a, b):
        x, y, z = r.held()
        r.approve(x, y, z)
    with gateway(db, a.store.root, {"a": (a.tenant, a.domain), "b": (b.tenant, b.domain)}) as gw:
        assert gw.open(b.domain, "a").status_code == 403  # A's token, B's domain
        assert gw.post(f"/v1/domains/{a.domain}/open", "nobody").status_code == 401
        ca = gw.open(a.domain, "a").json()["cursor"]
        assert gw.pages(ca, "b").status_code == 403  # B's token with A's cursor
        assert gw.pages(ca, "a").status_code == 200
    assert a.state(world.row("SELECT id FROM batch WHERE tenant_id=%s", a.tenant)[0]) == "uncertain"  # type: ignore[index]


def test_cursors_are_signed_scoped_and_expire(rig: Rig, db: str) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    with gateway(db, rig.store.root, {"a": (rig.tenant, rig.domain)}) as gw:
        c = gw.open(rig.domain).json()["cursor"]
        raw, _sig = c.split(".")
        assert gw.pages(raw + "." + "0" * 64).status_code == 400  # bad signature
        assert gw.pages(raw).status_code == 400
        forged = sign(b"not the key", {"t": str(rig.tenant), "tg": "iga-a", "d": str(rig.domain),
                                       "g": 99, "b": str(b), "l": "x", "o": 0, "e": 9e12})
        assert gw.pages(forged).status_code == 400
        assert gw.pages(c).json()["generation"] == 1
    with gateway(db, rig.store.root, {"a": (rig.tenant, rig.domain)}, NS_GW_CURSOR_TTL=-1) as gw:
        c = gw.open(rig.domain).json()["cursor"]
        assert gw.pages(c).status_code == 410  # expired cursor
    with gateway(db, rig.store.root, {"a": (rig.tenant, rig.domain)}, NS_GW_READER_TTL=0) as gw:
        c = gw.open(rig.domain).json()["cursor"]
        assert gw.pages(c).status_code == 410  # expired reader lease


def test_activation_fence_expired_approval_serves_nothing_or_previous(rig: Rig, db: str) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    rig.world.admin.execute("UPDATE outbox SET expires_at = now() - interval '1 second'"
                            " WHERE tenant_id=%s", (rig.tenant,))
    with gateway(db, rig.store.root, {"a": (rig.tenant, rig.domain)}) as gw:
        assert gw.open(rig.domain).status_code == 404
    assert rig.state(b) == "approved" and rig.iga.ledger()["apply_log"] == []


def test_tamper_after_approve_is_not_exposed(rig: Rig, db: str) -> None:
    b, d, v = rig.held()
    rig.approve(b, d, v)
    cd = rig.world.row("SELECT canonical_digest FROM batch_manifest WHERE batch_id=%s", b)[0]  # type: ignore[index]
    path = rig.store._path(rig.tenant, cd)
    path.chmod(0o644)
    path.write_bytes(b'{"id":"evil"}\n')
    with gateway(db, rig.store.root, {"a": (rig.tenant, rig.domain)}) as gw:
        assert gw.open(rig.domain).status_code == 404
    assert rig.state(b) == "approved"
    assert rig.world.row("SELECT count(*) FROM audit_log WHERE event='tamper_detected'"
                         " AND tenant_id=%s", rig.tenant) == (1,)


def test_new_generation_does_not_mix_into_an_open_import(rig: Rig, db: str) -> None:
    """A reader that started on generation 1 keeps reading generation 1 after generation 2
    is activated. A new reader gets generation 2. Dependent releases waited for reconciliation."""
    b1, d1, v1 = rig.held()
    rig.approve(b1, d1, v1)
    with gateway(db, rig.store.root, {"a": (rig.tenant, rig.domain)}, NS_GW_PAGE_ROWS=2) as gw:
        first = gw.open(rig.domain).json()
        assert first["generation"] == 1
        slow = first["cursor"]  # reader A: has not read anything yet
        # while generation 1 is exposed but unreconciled, the next release cannot be approved
        rows2 = org(8)
        rows2[2] = row("e2", "e0", dept="legal")
        b2, d2, v2 = rig.held(rows2)
        with pytest.raises(Refused):
            rig.approve(b2, d2, v2)
        # reader B completes the import of generation 1 and the reconciler confirms it
        out = pull(rig, gw)
        assert out["done"]
        assert rig.reconciler().run_once([rig.tenant]).reconciled == 1
        # now generation 2 can be approved and activated
        b2, d2, v2 = rig.held(rows2)
        assert rig.approve(b2, d2, v2) == 2
        second = gw.open(rig.domain).json()
        assert second["generation"] == 2 and second["canonical_digest"] != first["canonical_digest"]
        # reader A still gets generation 1, whole, with the generation-1 digest
        lines, gens = gw.drain(slow)
        assert gens == {1}
        assert hashlib.sha256(("".join(x + "\n" for x in lines)).encode()).hexdigest() \
            == first["canonical_digest"]
        # reader C gets generation 2
        lines2, gens2 = gw.drain(second["cursor"])
        assert gens2 == {2} and any(json.loads(x)["department"] == "legal" for x in lines2)
        assert gw.post("/v1/readers/close", "a", params={"cursor": slow}).status_code == 200
        assert gw.pages(slow).status_code == 410  # lease closed
    assert unapproved_effects(rig.world, rig.iga) == []
    model_invariants(rig.world, rig.iga, rig.tenant)


def test_manifest_row_and_manifest_text_must_agree_before_exposure(rig: Rig, db: str) -> None:
    """The row's canonical digest differs from the sealed manifest text (a stored artifact
    that exists but was never reviewed). The gateway must not expose it."""
    b, d, v = rig.held()
    rig.approve(b, d, v)
    a = rig.world.admin
    a.execute("ALTER TABLE batch_manifest DISABLE TRIGGER manifest_append_only")
    a.execute("UPDATE batch_manifest SET canonical_digest = diff_digest WHERE batch_id=%s", (b,))
    a.execute("ALTER TABLE batch_manifest ENABLE TRIGGER manifest_append_only")
    with gateway(db, rig.store.root, {"a": (rig.tenant, rig.domain)}) as gw:
        assert gw.open(rig.domain).status_code == 404
    assert rig.state(b) == "approved"
    assert rig.world.row("SELECT count(*) FROM generation_activation WHERE tenant_id=%s",
                         rig.tenant) == (0,)
    assert rig.iga.ledger()["apply_log"] == []
