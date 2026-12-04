"""Load check for the two review screens. Run only against your own local stack.

    uv run python benchmarks/http_load.py URL [--clients 50] [--seconds 10] [--pid PID]

Many clients send GET requests at once for a fixed time. The report shows requests per second, the
answer codes, and the 50th, 95th and 99th percentile of the time per request. With --pid it also shows the
memory of that process before and after. Only unsigned-in paths are used (such as /readyz), so the
check needs no password. It tells how the server behaves when it is overloaded: it must answer 200 or
a clear 503, never hang and never crash.
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import json
import statistics
import time
from pathlib import Path

import httpx


def rss_mib(pid: int) -> float:
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return 0.0


async def run(url: str, clients: int, seconds: float) -> dict[str, object]:
    codes: collections.Counter[str] = collections.Counter()
    times: list[float] = []
    end = time.perf_counter() + seconds

    async def one(c: httpx.AsyncClient) -> None:
        while time.perf_counter() < end:
            t = time.perf_counter()
            try:
                r = await c.get(url)
                codes[str(r.status_code)] += 1
                if r.status_code == 503 and "retry-after" not in r.headers:
                    codes["503 without Retry-After"] += 1
            except httpx.HTTPError as e:
                codes[type(e).__name__] += 1
            times.append(time.perf_counter() - t)

    limits = httpx.Limits(max_connections=clients, max_keepalive_connections=0)
    async with httpx.AsyncClient(timeout=10, limits=limits) as c:
        t0 = time.perf_counter()
        await asyncio.gather(*(one(c) for _ in range(clients)))
        wall = time.perf_counter() - t0
    q = statistics.quantiles(times, n=100) if len(times) > 100 else [max(times or [0])] * 99
    return {"url": url, "clients": clients, "seconds": round(wall, 1), "requests": len(times),
            "per_second": round(len(times) / wall, 1), "codes": dict(codes),
            "ms_p50": round(q[49] * 1000, 1), "ms_p95": round(q[94] * 1000, 1), "ms_p99": round(q[98] * 1000, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--clients", type=int, default=50)
    ap.add_argument("--seconds", type=float, default=10)
    ap.add_argument("--pid", type=int)
    a = ap.parse_args()
    before = rss_mib(a.pid) if a.pid else None
    out = asyncio.run(run(a.url, a.clients, a.seconds))
    if a.pid:
        out["rss_mib_before"], out["rss_mib_after"] = round(before or 0, 1), round(rss_mib(a.pid), 1)
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
