# G2 worker timeout and service memory limits at 1M scale (measured 2026-12-05)

## Publisher under its memory limit (tested)

Test: `tests/perf/test_worker_memory.py`. It seals a batch of N rows, approves it, then starts the real `python -m nullshift.worker publish` inside `systemd-run --user --scope -p MemoryMax=512M -p MemorySwapMax=0` (the limit of `deploy/systemd/nullshift-publish.service`) and waits for the reconciler to confirm. The peak is the kernel's VmHWM of the worker. Host jobs ran under `flock var/heavy.lock`.

Commands and results (one run each):

```
NS_G2_ROWS=100000 NS_G2_OUT=g2-100000.json uv run pytest tests/perf/test_worker_memory.py
{ "rows": 100000, "limit": "512M", "publisher_peak_rss_mib": 82, "seconds": 3, "effects_created_in_target": 100000, "delivered_and_reconciled": true, "publisher_exit": 0, "killed_by_limit": false}
NS_G2_ROWS=1000000 NS_G2_OUT=g2-1000000.json uv run pytest tests/perf/test_worker_memory.py
{ "rows": 1000000, "limit": "512M", "publisher_peak_rss_mib": 368, "seconds": 29, "effects_created_in_target": 1000000, "delivered_and_reconciled": true, "publisher_exit": 0, "killed_by_limit": false}
```

Reading: the publisher delivered 1,000,000 effects with a peak of 368 MiB, below the 512 MiB limit, and no kill. It reads the artifact in memory, so the peak grows with the batch (82 MiB at 100k, 368 MiB at 1M, about 0.3 KiB per row). Linear extrapolation reaches 512 MiB near 1.4M rows (inferred, two points). The default row limit is 2,000,000, so a 2M batch may exceed the limit. Raise `MemoryMax` to 1 GiB for the publisher before batches above 1.4M rows.
The earlier worry (the benchmark process reached 507 MiB in B_publish) was the whole benchmark process. The publisher alone needs 368 MiB at 1M.
Not tested at 1M: the reconciler and the review service under their limits. The review service does not read batch payloads.

## Worker timeout

- Setting: `NS_IGA_TIMEOUT` (1 to 300 seconds, default 10) is the time the IGA may take for one HTTP phase. A send that times out after the IGA applied it becomes `uncertain` and the reconciler reads it back. No blind resend.
- Measured send times for one batch: with the test mock IGA (`tests/igafix.py`) 1,000,000 effects took 29 s. With the benchmark mock IGA (`services/mock_iga`, a SQLite ledger row per effect) the same size took 1,966 s in the run of 2026-12-05 (1,928 s on 2026-12-04) and 100,000 rows took 192 s. So the send time is a property of the target. The mock rate was about 510 effects per second.
- Limit written: a target at that rate finishes a batch of about 150,000 changed rows inside the 300 s maximum (inferred from the 100k and 1M mock runs, not from a real IGA). A larger batch ends `uncertain` and needs reconciliation, which is safe but slow. For a real IGA, measure its rate and split the batch or use a target that accepts the batch and applies it later.
- The 1M run of the benchmark used a 6 hour client timeout (an extended limit, owner decision of 2026-12-04). The worker cannot be set above 300 s.
- Not tested: a worker send that really times out at 1M. The lost-answer path (a send whose answer is lost after the effect) is tested at small size in `tests/safety/test_push_delivery.py::test_lost_ack_after_effect_is_uncertain_then_reconciled`.
