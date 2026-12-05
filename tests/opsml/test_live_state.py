"""A1, A5 (ADR-0015): the live path with saved state gives the same features as the offline Stream."""
from dataclasses import replace

from nullshift.detect import bank
from nullshift.review import state as sv
from nullshift.twin.config import make
from nullshift.twin.scenario import simulate

DAYS = 120  # crosses the train and calibration split of the twin


def _live_days(seed: int):  # type: ignore[no-untyped-def]
    st = bank.Stream()
    state: sv.State | None = None
    base: dict = {}
    for od, _ in simulate(make(seed)):
        if od.day >= DAYS:
            break
        od = replace(od, split="train")  # every checked batch advances the state, whatever the twin split
        want, _n = st.features(od)
        s = sv.load(sv.dump(state)) if state else None  # the saved bytes, as `assess` loads them
        got, _ids, ex = sv.features(s, base, od.rows, od.plans, od.date)  # the function assess and advance call
        yield od.day, want, got
        state = sv.State(ex.trans, ex.seen, ex.prev_orphans, ex.prev_cycles)  # advance saves this
        base = od.rows


def test_live_features_with_saved_state_equal_the_stream_every_day() -> None:
    n = 0
    for day, want, got in _live_days(1001):
        if day == 0:
            continue  # day 0 has no base: the stream sees the first snapshot as baseline, the live path as additions
        assert got == want, f"day {day}: {[k for k in want if want[k] != got[k]]}"
        n += 1
    assert n == DAYS - 1


def test_a_fresh_extractor_every_batch_does_not_match_the_stream() -> None:
    """The defect of the old live path (A1): counts that start empty give other features."""
    from nullshift.detect.features import Extractor
    st, base, diff = bank.Stream(), {}, 0
    for od, _ in simulate(make(1001)):
        if od.day >= DAYS:
            break
        od = replace(od, split="train")
        want, _n = st.features(od)
        ex = Extractor()
        if base:
            ex.step(replace(od, split="live", rows=base, changes={}))
        got = ex.step(replace(od, split="live"))
        diff += got != want
        base = od.rows
    assert diff >= 1
