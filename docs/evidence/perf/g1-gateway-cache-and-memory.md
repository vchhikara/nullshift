# G1 gateway page cache and the memory bound (measured 2026-12-05)

## Closing measurement: gateway reader peak RSS at 1M rows (limit 1 GiB)

Limit documented: the gateway reader process stays at or below 1,024 MiB (1 GiB) for a cached full scan of 1,000,000 lines in pages of 1,000. The cache default is 256 MiB, and an artifact above that budget is not kept (it is read per page, as before the cache).
The script builds the artifact in the parent process. A fresh child process then imports `nullshift.gateway.app`, scans every page with the cache on and reports its own peak RSS (VmHWM from `/proc`, so the builder is excluded).

Command (under the heavy lock and a 1 GiB memory scope with no swap):

```
flock var/heavy.lock systemd-run --user --scope -q -p MemoryMax=1G -p MemorySwapMax=0 \
  uv run python benchmarks/gateway_pages.py 1000000 --uncached-pages 5 --limit-mib 1024
```

Result (exit status 0, one run):

```
"gateway_reader_child": {"baseline_rss_mib": 66.6, "pages": 1000, "pages_per_s": 4269.4, "peak_rss_mib": 120.3, "seconds": 0.23}
```

Measured peak: 120.3 MiB (baseline 66.6 MiB after imports, so the scan adds about 54 MiB: the 52.5 MiB artifact and 8 MB of offsets). This is 12% of the limit, so streaming is not needed for the gateway read path.
Test that reproduces the check at 200,000 lines: `tests/perf/test_page_cache.py::test_gateway_reader_peak_rss_stays_under_the_documented_limit`.
Limits of this measurement: one process, no HTTP, no database, one scan at a time. Many parallel readers of different artifacts each add their artifact size to the cache, up to the 256 MiB budget. The sealing and assessment stages of the pipeline are a separate matter (section below).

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
