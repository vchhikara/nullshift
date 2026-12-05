# G1 gateway page cache and the memory bound (measured 2026-12-05)

## Gateway page cache

Code: `src/nullshift/gateway/pages.py`, used in `src/nullshift/gateway/app.py`. Tests: `tests/perf/test_page_cache.py`, `tests/safety/test_pull_gateway.py`. Benchmark: `benchmarks/gateway_pages.py`.

Before: every page read the whole canonical artifact, checked its digest and split it into lines. After: the verified bytes and a line offset index stay in a bounded cache (default 256 MiB, least recently used out, an artifact above the budget is not kept). Bytes enter only through `store.get`, so the digest check still runs on every load. Cursor and reader lease checks run on every request, before the cache is asked.

Command and result lines (page of 1,000 lines, one process, no database, no HTTP):

```
uv run python benchmarks/gateway_pages.py 100000
{"artifact_mib": 5.2, "cache_off_first_pages": {"pages": 20, "pages_per_s": 54.9, "seconds": 0.36}, "cache_on_full_pull": {"pages": 100, "pages_per_s": 2347.9, "seconds": 0.04}, "page_rows": 1000, "peak_rss_mib": {"after_build": 51, "after_cached": 51, "after_uncached": 51}, "rows": 100000}
uv run python benchmarks/gateway_pages.py 1000000 --uncached-pages 5
{"artifact_mib": 52.5, "cache_off_first_pages": {"pages": 5, "pages_per_s": 8.4, "seconds": 0.6}, "cache_on_full_pull": {"pages": 1000, "pages_per_s": 3199.4, "seconds": 0.31}, "page_rows": 1000, "peak_rss_mib": {"after_build": 247, "after_cached": 247, "after_uncached": 247}, "rows": 1000000}
```

Reading: at 100,000 lines the page rate rises from 54.9 to 2,348 pages per second. At 1,000,000 lines it rises from 8.4 to 3,199 pages per second. A full pull of 1M lines in pages of 1,000 took 0.31 s with the cache. The uncached cost per page grows with the artifact, so a full pull was quadratic.
The RSS figure is the highest of the whole process including the data builder (247 MiB at 1M). The cache stage did not raise it. The 52 MiB artifact plus 8 MB of offsets is the cache cost at 1M lines.
Not measured: the gateway over HTTP with many readers.

## Memory bound of the pipeline (no streaming)

Materialization in seal and assess is not streamed. This item takes the "measured bound" route. Source: `docs/evidence/perf/tier-1000000.json` (run `m1m-20261204`, one run, extended limits) and the 100k tier.

| Rows | Peak RSS bench process (MiB) | Sum with mocks (MiB) |
|---|---|---|
| 1,000 | 233 | |
| 100,000 | 544 | |
| 1,000,000 | 2,591 (B_seal 2,428) | 3,643 (peak sum of the run, 3.7 GiB) |

Slope from the two larger tiers: (2,591 - 544) MiB / 900,000 rows = about 2.3 KiB per row (inferred, two points). A bound for planning: bench process RSS about 0.25 GiB + 2.3 KiB x rows. At 2,000,000 rows (the default Limits maximum) this predicts about 4.9 GiB for the process and more than 6 GiB with the mocks. That is an extrapolation and has no run behind it.
The review and publisher services do not materialize the batch: they read the database. The 8 GiB RSS guard of the long run and the host (15 GiB shared) are the real limits.
