# ruff: noqa: F811
"""G3 (2): saturation of the pull gateway over real HTTP (its own process, real PostgreSQL, mock IGA process).

Stop rule (ADR-0017): under load the gateway answers only with the normal answer, 429 or 503, no other 5xx,
a 429 or 503 carries Retry-After, and no batch is lost: an approved batch is still pulled in full afterwards
and the target ledger holds exactly one apply. NS_SAT_CLIENTS (default "20,60") lists the client counts of the
ramp. NS_SAT_SECONDS (default 3) is the length of each step. NS_SAT_RATE is the per-client budget per minute."""
import collections
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "safety"))
from test_pull_gateway import pull, rig  # noqa: F401

from delfix import Rig, model_invariants, unapproved_effects
from gwfix import Gateway, gateway

NORMAL = {200, 400}  # 400: the probe sends a bad cursor, which is a normal answer and needs no data


def hammer(gw: Gateway, who: str, clients: int, seconds: float) -> dict[str, Any]:
    codes: collections.Counter[int] = collections.Counter()
    bad_retry = [0]
    first: dict[int, float] = {}
    t0 = time.perf_counter()
    end = t0 + seconds

    def one(_: int) -> None:
        with httpx.Client(timeout=20, headers={"Authorization": f"Bearer {gw.tokens[who]}"}) as c:
            while time.perf_counter() < end:
                try:
                    r = c.get(gw.url + "/v1/pages", params={"cursor": "bad.cursor"})
                    code = r.status_code
                    if code in (429, 503) and "retry-after" not in r.headers:
                        bad_retry[0] += 1
                except httpx.HTTPError as e:
                    code = -1 if not isinstance(e, httpx.ConnectError) else -2
                codes[code] += 1
                first.setdefault(code, round(time.perf_counter() - t0, 2))

    with ThreadPoolExecutor(clients) as pool:
        list(pool.map(one, range(clients)))
    return {"clients": clients, "codes": dict(codes), "first_seen_s": first, "no_retry_after": bad_retry[0],
            "requests": sum(codes.values())}


def test_gateway_stop_rule_under_ramped_load_and_no_batch_lost(rig: Rig, db: str) -> None:
    ramp = [int(x) for x in os.environ.get("NS_SAT_CLIENTS", "20,60").split(",")]
    seconds = float(os.environ.get("NS_SAT_SECONDS", "3"))
    rate = os.environ.get("NS_SAT_RATE", "400")
    b, d, v = rig.held()
    rig.approve(b, d, v)
    with gateway(db, rig.store.root, {"a": (rig.tenant, rig.domain), "c": (rig.tenant, rig.domain)},
                 NS_GW_RATE_LIMIT=rate) as gw:
        steps = []
        for n in ramp:  # token "a" takes the whole load, so its budget is spent in the first step
            steps.append(hammer(gw, "a", n, seconds))
            print("saturation step", steps[-1])
        out = pull(rig, gw, "c")  # token "c" has its own budget: the batch must still be served in full
    seen = {k for s in steps for k in s["codes"]}
    assert seen <= NORMAL | {429, 503}, steps  # no other 5xx, no error and no hang (a timeout counts as -1)
    assert all(s["no_retry_after"] == 0 for s in steps), steps
    assert out["done"], out
    r = rig.reconciler().run_once([rig.tenant])
    assert r.reconciled == 1 and rig.pointers() == (1, 1)
    assert len(rig.iga.ledger()["apply_log"]) == 1  # exactly the approved batch, once
    assert unapproved_effects(rig.world, rig.iga) == []
    model_invariants(rig.world, rig.iga, rig.tenant)
