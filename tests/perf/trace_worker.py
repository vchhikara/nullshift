"""Debug wrapper: run a worker mode under tracemalloc and save heap snapshots at given seconds.

    python tests/perf/trace_worker.py <mode>      env: NS_TRACE_DIR, NS_TRACE_AT="300,650,900"
Used by the soak test when NS_SOAK_TRACE=1. It is a test helper: the shipped worker has no profiling code."""
import os
import runpy
import sys
import threading
import time
import tracemalloc

tracemalloc.start(int(os.environ.get("NS_TRACE_FRAMES", "3")))
out, mode = os.environ["NS_TRACE_DIR"], sys.argv[1]
t0 = time.time()


def dump() -> None:
    for at in (float(x) for x in os.environ.get("NS_TRACE_AT", "300,900").split(",")):
        time.sleep(max(0.0, at - (time.time() - t0)))
        tracemalloc.take_snapshot().dump(f"{out}/{mode}-{int(at)}.snap")


threading.Thread(target=dump, daemon=True).start()
sys.argv = ["nullshift.worker", mode]
runpy.run_module("nullshift.worker", run_name="__main__")
