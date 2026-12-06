"""Family router (PLAN 2026-12-06): any fired check holds, the fired names are reported, an artifact
without a router keeps the old budget rule, and a changed router is refused on load."""
import hashlib
import json
from typing import Any

import pytest

from nullshift.training import artifact
from nullshift.training.artifact import ArtifactRejected
from opfix import Day


def _rows(days: list[Day], lo: int, hi: int, clean: bool = False) -> list[tuple[str, dict[str, float]]]:
    return [(d.iso, d.f) for d in days[lo:hi] if d.clean or not clean]


def _load(data: bytes) -> artifact.Loaded:
    return artifact.load(data, hashlib.sha256(data).hexdigest())


def _build(stream: list[Day], router: dict[str, Any] | None) -> bytes:
    return artifact.build(_rows(stream, 0, 150), _rows(stream, 150, 230, True), 0, router=router)


def test_router_holds_on_any_check_and_names_it(stream: list[Day]) -> None:
    m = _load(_build(stream, artifact.ROUTER_V2))
    assert m.router is not None
    base = dict(stream[200].f)
    status = {**base, "n_status": 1e6}
    assert "mass_status" in m.route(stream[200].iso, status) and m.hold(stream[200].iso, status)
    assert "mapping_change" in m.route(stream[200].iso, {**base, "n_unseen": 1e6})  # few calibration days: lowest rate
    assert m.route(stream[200].iso, base, rule=True)[-1] == "graph_corruption"
    assert m.hold(stream[200].iso, base, rule=True)  # the integrity rule alone holds


def test_privileged_check_on_n_priv_fires_when_the_score_is_low(stream: list[Day]) -> None:
    """Router v2: the second privileged_exposure check does not depend on the shared score."""
    m = _load(_build(stream, artifact.ROUTER_V2))
    day = stream[200]
    quiet = {**day.f, "n_priv": 1e6}
    assert "privileged_exposure_n_priv" in m.route(day.iso, quiet) and m.hold(day.iso, quiet)


def test_router_v1_artifact_still_loads_and_names_its_checks(stream: list[Day]) -> None:
    m = _load(_build(stream, artifact.ROUTER_V1))
    assert m.router is not None and m.router["version"] == 1
    assert "privileged_exposure_n_priv" not in m.route(stream[200].iso, {**stream[200].f, "n_priv": 1e6})


def test_old_artifact_without_router_keeps_budget_rule(stream: list[Day]) -> None:
    old = _load(_build(stream, None))
    assert old.router is None and "router" not in old.meta["params"]
    day = stream[200]
    assert old.route(day.iso, day.f) == []
    assert old.hold(day.iso, day.f) == (old.score(day.iso, day.f) > old.thresholds["0.01"])


def test_changed_router_is_refused(stream: list[Day]) -> None:
    doc = json.loads(_build(stream, artifact.ROUTER_V2))
    doc["params"]["router"]["checks"]["mass_status"]["alpha"] = 0.5  # loosened without new cuts
    data = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(ArtifactRejected):
        _load(data)
    doc["params"]["router"]["checks"]["mass_status"]["signal"] = "no_such_feature"
    with pytest.raises(ArtifactRejected):
        _load(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode())
