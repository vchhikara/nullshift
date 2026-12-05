"""OPSML-01, OPSML-04: the registered artifact pins every fit input and refuses tampering."""
import json

import numpy as np
import pytest

from nullshift.detect import bank
from nullshift.training import artifact
from nullshift.training.artifact import ArtifactRejected, load
from opfix import Day


def rows(days: list[Day], a: int, b: int, clean: bool = True) -> artifact.Rows:
    return [(d.iso, d.f) for d in days[a:b] if (d.clean or not clean)]


@pytest.fixture(scope="module")
def built(stream: list[Day]) -> tuple[bytes, str]:
    data = artifact.build(rows(stream, 0, 300, clean=False), rows(stream, 300, 400), seed=0)
    import hashlib
    return data, hashlib.sha256(data).hexdigest()


def test_artifact_is_json_and_pins_every_fit_input(built: tuple[bytes, str]) -> None:
    doc = json.loads(built[0])
    router = doc["params"].pop("router")  # versioned key: checks and the cuts pinned from the calibration rows
    assert router["version"] == 1 and set(router["cuts"]) == set(router["checks"])
    assert doc["params"] == {"seed": 0, "n_estimators": 200, "budgets": [0.005, 0.01, 0.02, 0.05],
                             "min_history": bank.MIN_HISTORY, "feature_shape": "offline"}
    assert set(doc) == artifact.KEYS
    assert doc["detector_hash"] == artifact.detector_hash()
    assert doc["libs"]["numpy"] == np.__version__ and len(doc["cal"]) > 0
    assert set(doc["thresholds"]) == {"0.005", "0.01", "0.02", "0.05"}
    assert not built[0].startswith(b"\x80")  # not a pickle


def test_load_reproduces_decisions_and_is_deterministic(stream: list[Day],
                                                         built: tuple[bytes, str]) -> None:
    a, b = load(*built), load(*built)
    for d in stream[400:470]:
        assert a.hold(d.iso, d.f) == b.hold(d.iso, d.f)
        assert abs(a.score(d.iso, d.f) - b.score(d.iso, d.f)) < 1e-12


def test_serving_matches_the_training_pipeline(stream: list[Day], built: tuple[bytes, str]) -> None:
    """Training-serving parity: the loaded artifact scores like a direct fit with the same inputs."""
    m = bank.fit(rows(stream, 0, 300, clean=False), 0)
    cal = rows(stream, 300, 400)
    raw = [bank.score_raw(m, i, f) for i, f in cal]
    calh = {k: np.array([s[k] for s in raw]) for k in bank.COMBINED}
    thr = float(np.quantile([bank.combine(calh, s) for s in raw], 0.99, method="higher"))
    ld = load(*built)
    assert abs(ld.thresholds["0.01"] - thr) < 1e-9
    d = stream[450]
    assert abs(ld.score(d.iso, d.f) - bank.combine(calh, bank.score_raw(m, d.iso, d.f))) < 1e-9


def test_tampered_bytes_are_refused(built: tuple[bytes, str]) -> None:
    data, digest = built
    with pytest.raises(ArtifactRejected, match="digest"):
        load(data[:-1] + b" ", digest)
    with pytest.raises(ArtifactRejected, match="digest"):
        load(b"\x80\x04pickle", digest)


def test_consistent_but_wrong_content_is_refused_by_refit(built: tuple[bytes, str]) -> None:
    """An attacker fixes the digest too. The refit still disagrees with the pinned scores."""
    import hashlib
    doc = json.loads(built[0])
    doc["thresholds"]["0.01"] += 0.5
    bad = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(ArtifactRejected, match="reproduce"):
        load(bad, hashlib.sha256(bad).hexdigest())
    doc = json.loads(built[0])
    doc["params"]["seed"] = 7
    bad = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(ArtifactRejected, match="reproduce"):
        load(bad, hashlib.sha256(bad).hexdigest())


@pytest.mark.parametrize("edit", [
    lambda d: d.update(extra=1), lambda d: d.update(detector_hash="0" * 64),
    lambda d: d.update(feature_version="f-other"), lambda d: d["libs"].update(sklearn="0.0"),
    lambda d: d.update(anchor_digest="0" * 64), lambda d: d.pop("fingerprint")])
def test_unknown_stale_or_incompatible_artifacts_are_refused(built: tuple[bytes, str], edit) -> None:  # type: ignore[no-untyped-def]
    import hashlib
    doc = json.loads(built[0])
    edit(doc)
    bad = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(ArtifactRejected):
        load(bad, hashlib.sha256(bad).hexdigest())


def test_thin_history_holds(stream: list[Day]) -> None:
    import hashlib
    data = artifact.build(rows(stream, 0, 30, clean=False), rows(stream, 30, 60), seed=0)
    ld = load(data, hashlib.sha256(data).hexdigest())
    assert all(ld.hold(d.iso, d.f) for d in stream[100:110])
