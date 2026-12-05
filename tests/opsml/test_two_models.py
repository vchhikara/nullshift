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
    # The detector changes over time, so look for a clean day where the two models disagree instead of fixing one.
    pick = None
    for day in (d for d in stream[230:300] if d.clean):
        vector: dict[str, float] = {k: v * SCALE if k in VOL else v for k, v in day.f.items()}
        if usual.hold(day.iso, vector) is True and busy.hold(day.iso, vector) is False:
            pick = (day, vector)
            break
    assert pick is not None, "no clean day gives different holds for the two models"
    day, vector = pick
    assert usual.score(day.iso, vector) > usual.thresholds["0.01"] >= 0
    # and the reverse vector: normal for the usual model, unusual for the busy one's calibration
    plain = {k: v for k, v in day.f.items()}
    assert usual.hold(day.iso, plain) is False
