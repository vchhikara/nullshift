"""G1 benchmark: pull N lines in pages through the gateway page cache, cache on and off.

    uv run python benchmarks/gateway_pages.py ROWS [--page-rows 1000]

Builds one canonical artifact of ROWS lines in a temp store, then reads it page by page the way the gateway does
after its cursor checks. Prints one JSON line: seconds, pages per second and peak RSS (MiB) for each mode.
"""
import argparse
import json
import resource
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from nullshift.artifacts import FileArtifactStore
from nullshift.gateway.pages import PageCache


def pull(cache: PageCache, store: FileArtifactStore, t: uuid.UUID, d: str, page_rows: int, cap: int) -> dict[str, float]:
    t0, n, pos = time.perf_counter(), 0, 0
    while pos < cap:
        part, total = cache.page(store, t, d, pos, page_rows)
        n += 1
        pos += len(part)
        if pos >= total:
            break
    dt = time.perf_counter() - t0
    return {"pages": n, "seconds": round(dt, 2), "pages_per_s": round(n / dt, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("rows", type=int)
    ap.add_argument("--page-rows", type=int, default=1000)
    ap.add_argument("--uncached-pages", type=int, default=20, help="the uncached mode reads only this many pages")
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="ns-gwpages-"))
    try:
        t = uuid.uuid4()
        store = FileArtifactStore(tmp)
        d = store.put(t, b"".join(f'{{"id":"E{i:07d}","dept":"d{i % 50}","mgr":"E{i // 2:07d}"}}\n'.encode()
                                  for i in range(a.rows)))
        rss0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        off = pull(PageCache(0), store, t, d, a.page_rows, a.uncached_pages * a.page_rows)
        rss1 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        on = pull(PageCache(), store, t, d, a.page_rows, a.rows)
        rss2 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        print(json.dumps({"rows": a.rows, "page_rows": a.page_rows, "artifact_mib": round(a.rows * 55 / 2**20, 1),
                          "cache_off_first_pages": off, "cache_on_full_pull": on,
                          "peak_rss_mib": {"after_build": round(rss0), "after_uncached": round(rss1),
                                           "after_cached": round(rss2)}}, sort_keys=True))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
