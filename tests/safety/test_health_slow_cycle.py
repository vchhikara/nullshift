"""C8: the real worker loop with a slow cycle. `check` called in the middle of the cycle and after it."""
import threading
import time
from pathlib import Path

from nullshift import worker


def test_slow_cycle_is_healthy_while_it_runs_and_a_hung_one_is_not(tmp_path: Path) -> None:
    env = {"NS_RUN_DIR": str(tmp_path), "NS_IGA_TIMEOUT": "1", "NS_WORKER_BUDGET": "1"}  # bound 2 s
    hp = worker.health_path(env, "publish")
    stop, calls = threading.Event(), []

    def cycle() -> None:
        calls.append(1)
        time.sleep(1.5 if len(calls) < 3 else 60)  # two slow cycles, then a hung one

    t = threading.Thread(target=worker.loop, args=("publish", cycle, 0.2, stop, hp), daemon=True)
    t.start()
    time.sleep(0.8)
    assert worker.check(env, "publish")[0]  # inside the first cycle: busy, within the bound
    time.sleep(1.2)
    assert worker.check(env, "publish")[0]  # between or inside the second
    time.sleep(2.0)  # now inside the hung third cycle
    ok, why = worker.check(env, "publish", now=time.time() + 100)  # 100 s into a cycle that should take 2 s
    assert not ok and "running for" in why
    stop.set()
