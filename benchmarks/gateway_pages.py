"""G1 benchmark: pull N lines in pages through the gateway page cache, cache on and off.

    uv run python benchmarks/gateway_pages.py ROWS [--page-rows 1000] [--limit-mib N]

Builds one canonical artifact of ROWS lines in a temp store, then reads it page by page the way the gateway does
after its cursor checks. Prints one JSON line: seconds, pages per second and peak RSS (MiB) for each mode.

The cached full scan runs in a fresh child process that imports the gateway app module, so its peak RSS (read from
VmHWM in /proc) is the gateway reader's own peak and excludes the data builder. With --limit-mib the script exits
with status 1 when that peak is above the limit.
"""
import argparse
import json
import resource
import shutil
import subprocess
import sys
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


def peak_mib() -> float:
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmHWM:"):
            return int(line.split()[1]) / 1024
    raise RuntimeError("VmHWM missing")


def child(root: str, tenant: str, digest: str, page_rows: int, rows: int) -> None:
    import nullshift.gateway.app  # noqa: F401  the real module set of the gateway process
    base = peak_mib()
    r = pull(PageCache(), FileArtifactStore(Path(root)), uuid.UUID(tenant), digest, page_rows, rows)
    print(json.dumps({**r, "peak_rss_mib": round(peak_mib(), 1), "baseline_rss_mib": round(base, 1)}))


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--child":
        child(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6]))
        return
    ap = argparse.ArgumentParser()
    ap.add_argument("rows", type=int)
    ap.add_argument("--page-rows", type=int, default=1000)
    ap.add_argument("--uncached-pages", type=int, default=20, help="the uncached mode reads only this many pages")
    ap.add_argument("--limit-mib", type=float, default=0, help="exit 1 when the cached scan peak RSS is above this")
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
        out = subprocess.run([sys.executable, __file__, "--child", str(tmp), str(t), d, str(a.page_rows), str(a.rows)],
                             check=True, capture_output=True, text=True).stdout
        reader = json.loads(out)
        print(json.dumps({"rows": a.rows, "page_rows": a.page_rows, "artifact_mib": round(a.rows * 55 / 2**20, 1),
                          "cache_off_first_pages": off, "cache_on_full_pull": on, "gateway_reader_child": reader,
                          "peak_rss_mib": {"after_build": round(rss0), "after_uncached": round(rss1),
                                           "after_cached": round(rss2)}}, sort_keys=True))
        if a.limit_mib and reader["peak_rss_mib"] > a.limit_mib:
            sys.exit(1)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
