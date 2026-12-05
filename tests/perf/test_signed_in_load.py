"""G8: signed-in browsing and decisions under concurrent load (in process, real PostgreSQL).

Reviewers here are scripts. Many threads list and open batches while other threads recommend and approve
them. The service must answer only 200 or 409, never 5xx, record exactly one decision per batch, and
refuse a second approval of the same batch. Bounds are loose: this is a smoke of concurrency, not a speed claim."""
import hashlib
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from conftest import ROOT

sys.path.insert(0, str(ROOT / "tests" / "sre"))
from test_review_ui import UI, loaded, ui  # type: ignore[import-not-found]  # noqa: F401

BATCHES, BROWSERS, ROUNDS = 24, 8, 6


def test_signed_in_browsing_and_decisions_under_concurrency(ui: UI) -> None:  # noqa: F811
    items = []
    doms = []
    for _ in range(BATCHES):  # one domain each, and one champion model for each domain (models are per domain)
        d = ui.world.domain(ui.t)
        m = uuid.uuid4()
        ui.world.admin.execute("INSERT INTO model_artifact (tenant_id, id, domain_id, digest, feature_version,"
                               " policy_version, proposer, state) VALUES (%s,%s,%s,%s,'f1','p1','trainer','champion')",
                               (ui.t, m, d, hashlib.sha256(m.bytes).hexdigest()))
        ui.world.admin.execute("INSERT INTO model_pointer (tenant_id, domain_id, champion_id, generation)"
                               " VALUES (%s, %s, %s, 1)", (ui.t, d, m))
        ui.world.admin.execute("INSERT INTO model_event (tenant_id, kind, model_id, generation, actor)"
                               " VALUES (%s, 'bootstrap', %s, 1, 'fixture')", (ui.t, m))
        ui.world.champion = lambda _t, m=m: m  # type: ignore[method-assign]  # the fixture asks for the tenant's model
        doms.append(d)
        items.append(ui.batch(30, domain=d))
    rita, alan = ui.h("rita", "reviewer", domains=doms), ui.h("alan", "approver", domains=doms)
    lat: list[float] = []
    codes: list[int] = []

    def browse(i: int) -> None:
        for r in range(ROUNDS):
            b = items[(i + r) % BATCHES][0]
            for path in ("/batches", f"/batches/{b}"):
                t = time.perf_counter()
                codes.append(ui.client.get(path, headers=rita).status_code)  # a decided batch still opens
                lat.append(time.perf_counter() - t)

    def decide(item: tuple) -> list[int]:  # type: ignore[type-arg]
        b, digest, a = item
        body = ui.form(b, digest, a)
        out = [ui.client.post(f"/batches/{b}/recommend", content=body, headers=rita).status_code]
        out.append(ui.client.post(f"/batches/{b}/approve", content=body, headers=alan).status_code)
        out.append(ui.client.post(f"/batches/{b}/approve", content=body, headers=alan).status_code)  # a second try
        return out

    with ThreadPoolExecutor(BROWSERS + 4) as pool:
        browsers = [pool.submit(browse, i) for i in range(BROWSERS)]
        decisions = [pool.submit(decide, it) for it in items]
        for f in browsers:
            f.result()
        results = [f.result() for f in decisions]

    assert all(r == [200, 200, 409] for r in results), results  # recommend, approve, refuse the repeat
    assert set(codes) == {200}, set(codes)
    n = ui.world.row("SELECT count(*) FROM decision WHERE tenant_id=%s AND verdict='approve'", ui.t)
    assert n == (BATCHES,)
    assert statistics.quantiles(lat, n=20)[18] < 5.0  # p95 of a request, loose bound


def test_two_batches_of_one_domain_get_one_approval_under_a_race(ui: UI) -> None:  # noqa: F811
    pair = [ui.batch(10), ui.batch(10)]  # same domain, same base generation
    rita, alan = ui.h("rita", "reviewer"), ui.h("alan", "approver")
    for b, digest, a in pair:
        assert ui.client.post(f"/batches/{b}/recommend", content=ui.form(b, digest, a), headers=rita).status_code == 200

    def approve(item: tuple) -> int:  # type: ignore[type-arg]
        b, digest, a = item
        return ui.client.post(f"/batches/{b}/approve", content=ui.form(b, digest, a), headers=alan).status_code

    with ThreadPoolExecutor(2) as pool:
        got = sorted(pool.map(approve, pair))
    assert got == [200, 409]
    assert ui.world.row("SELECT count(*) FROM decision WHERE tenant_id=%s AND verdict='approve'", ui.t) == (1,)


def test_saturation_with_more_signed_in_clients_than_database_connections(ui: UI) -> None:  # noqa: F811
    """G3: 150 threads browse for 6 seconds. PostgreSQL allows fewer connections than that when each request
    opens one. The service must answer 200 or a clear 503, never hang, and answer normally afterwards."""
    ui.batch(30)
    rita = ui.h("rita", "reviewer")
    before = ui.world.row("SELECT count(*), count(*) FILTER (WHERE state = 'held') FROM batch")
    end = time.perf_counter() + 6
    codes: dict[int, int] = {}
    worst = [0.0]

    def hammer(_: int) -> None:
        while time.perf_counter() < end:
            t = time.perf_counter()
            try:
                c = ui.client.get("/batches", headers=rita).status_code
            except Exception:  # noqa: BLE001 - counted, then judged below
                c = -1
            worst[0] = max(worst[0], time.perf_counter() - t)
            codes[c] = codes.get(c, 0) + 1

    with ThreadPoolExecutor(150) as pool:
        list(pool.map(hammer, range(150)))
    print("saturation", codes, round(worst[0], 2))
    assert set(codes) <= {200, 429, 503}, codes  # the G3 stop rule: only these answers
    assert ui.world.row("SELECT count(*), count(*) FILTER (WHERE state = 'held') FROM batch") == before  # no batch lost or moved
    assert worst[0] < 30
    assert ui.client.get("/batches", headers=rita).status_code == 200  # it recovers
