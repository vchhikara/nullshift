"""F14: one feature vector, two models, different holds. The model decides, so the hold follows the model
that the tenant and domain use, and a change of champion can change the decision for the same input."""
import hashlib

from nullshift.training import artifact
from nullshift.training.artifact import Loaded
from opfix import Day

SCALE = 4.0
VOL = ("n_chg", "n_add", "n_rem", "n_status", "n_title", "n_dept", "n_mgr", "n_priv",
       "n_rare_dept", "n_rare_title", "n_cross_mgr")


def fit(stream: list[Day], scale: float) -> Loaded:
    def up(d: Day) -> dict[str, float]:
        return {k: v * scale if k in VOL else v for k, v in d.f.items()}
    data = artifact.build([(d.iso, up(d)) for d in stream[:150]],
                          [(d.iso, up(d)) for d in stream[150:230] if d.clean], 0)
    return artifact.load(data, hashlib.sha256(data).hexdigest())


def test_one_vector_is_held_by_one_model_and_not_by_the_other(stream: list[Day]) -> None:
    usual, busy = fit(stream, 1.0), fit(stream, SCALE)  # the second tenant is four times busier
    day = next(d for d in stream[230:300] if d.clean)
    # Volume between the two populations: unusual for the first model, normal for the second.
    # The detector is retuned from time to time, so the test looks for such a vector instead of fixing one.
    found = []
    for k in (2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0):
        v = {n: x * k if n in VOL else x for n, x in day.f.items()}
        found.append((k, usual.hold(day.iso, v), busy.hold(day.iso, v)))
    assert any(a and not b for _k, a, b in found), found  # same vector, different holds
