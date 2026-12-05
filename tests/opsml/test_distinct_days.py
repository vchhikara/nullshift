"""F13: the 60-day minimum of the model counts distinct days, not rows."""
import hashlib

from nullshift.detect import bank
from nullshift.training import artifact


def _loaded(train, cal):  # type: ignore[no-untyped-def]
    data = artifact.build(train, cal)
    return artifact.load(data, hashlib.sha256(data).hexdigest())


def test_repeated_days_do_not_reach_the_minimum(stream) -> None:  # type: ignore[no-untyped-def]
    cal = [(d.iso, d.f) for d in stream[150:230] if d.clean]
    days = [(d.iso, d.f) for d in stream[:40]]
    thin = _loaded(days * 3, cal)  # 120 rows, 40 distinct days
    assert len(days * 3) >= bank.MIN_HISTORY and thin.model.n_days == 40
    iso, f = cal[0]
    assert thin.hold(iso, f) is True  # thin history holds
    full = _loaded([(d.iso, d.f) for d in stream[:bank.MIN_HISTORY + 5]], cal)
    assert full.model.n_days == bank.MIN_HISTORY + 5
