# ruff: noqa: F811  (the rig fixture is imported and used as an argument)
"""A2, A3, A4, A6, E2 (ADR-0015) on a real database and the separate mock HR and IGA processes."""
import uuid
from pathlib import Path

import psycopg
import pytest
from test_assessed_release import champion, rig, sealed  # noqa: F401

from conftest import connect
from hrfix import org, row
from nullshift.control.release import Refused
from nullshift.detect.features import digest
from nullshift.ingest.canon import ndjson
from nullshift.review import assess as asm
from nullshift.review import state as sv
from nullshift.training import first_model


def _label(rig, b: uuid.UUID, status: str = "verified_clean") -> None:  # type: ignore[no-untyped-def]
    rig.world.admin.execute(
        "INSERT INTO training_policy (tenant_id, label_delay) VALUES (%s, '0 seconds')"
        " ON CONFLICT DO NOTHING", (rig.tenant,))
    rig.world.admin.execute("INSERT INTO training_label (tenant_id, batch_id, status, method, verifier)"
                            " VALUES (%s,%s,%s,'human_check','vera')", (rig.tenant, b, status))


def _released(rig, rows) -> uuid.UUID:  # type: ignore[no-untyped-def]
    """Hold, assess for real, approve and reconcile one batch."""
    rig.hr.publish(rows, page_size=3)
    from nullshift.ingest.seal import seal
    with connect("ns_ingestion", rig.db) as c:
        b = seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1", rig.hr.client().fetch("snapshot")).batch_id
    with connect("ns_assessment", rig.db) as c:
        asm.hold_and_assess(c, rig.store, rig.tenant, b)
    d = rig.world.row("SELECT manifest_digest, version FROM batch_manifest m JOIN batch b ON b.id=m.batch_id"
                      " WHERE m.batch_id=%s", b)
    assert d is not None
    with connect("ns_release", rig.db) as c:
        from nullshift.control.release import approve
        a = rig.world.assessment(rig.tenant, b, d[0], d[1])
        approve(c, rig.tenant, b, d[1], d[0], "rev", a)
    p, r = rig.deliver()
    assert (p.confirmed, r.reconciled) == (1, 1)
    return b


def _advance(rig, b: uuid.UUID) -> bool:  # type: ignore[no-untyped-def]
    with connect("ns_assessment", rig.db) as c:
        return asm.advance(c, rig.store, rig.tenant, b)


def _held(rig, rows):  # type: ignore[no-untyped-def]
    rig.hr.publish(rows, page_size=3)
    from nullshift.ingest.seal import seal
    with connect("ns_ingestion", rig.db) as c:
        b = seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1", rig.hr.client().fetch("snapshot")).batch_id
    with connect("ns_assessment", rig.db) as c:
        asm.hold_and_assess(c, rig.store, rig.tenant, b)
    return b


def _ev(rig, b) -> dict:  # type: ignore[no-untyped-def,type-arg]
    with connect("ns_assessment", rig.db) as c:
        _v, a = asm.assess(c, rig.store, rig.tenant, b)
    return rig.world.row("SELECT evidence FROM assessment WHERE id=%s", a)[0]  # type: ignore[index,no-any-return]


def _titled(t: str, who: str = "e3") -> list[dict]:  # type: ignore[type-arg]
    rows = org(8)
    rows[int(who[1:])] = row(who, f"e{int(who[1:]) // 2}", title=t)
    return rows


def test_a_title_seen_in_an_earlier_checked_batch_is_not_novel(rig, stream) -> None:  # type: ignore[no-untyped-def]
    champion(rig, stream)
    b1 = _released(rig, org(8))
    _label(rig, b1)
    with connect("ns_assessment", rig.db) as c:
        assert asm.advance_pending(c, rig.store, rig.tenant) == 1  # the sweep advances it
        assert asm.advance_pending(c, rig.store, rig.tenant) == 0
    b2 = _released(rig, _titled("Engineer L9"))
    _label(rig, b2)
    b3 = _held(rig, _two(_titled("Engineer L9"), "e4", "Engineer L9"))
    assert _ev(rig, b3)["features"]["n_unseen"] == 1  # b2 is reconciled but not yet checked: the title is new
    assert _advance(rig, b2) is True
    after = _ev(rig, b3)
    assert after["features"]["n_unseen"] == 0
    assert after["state_note"] == "model trained on offline features"


def _two(rows, who: str, title: str):  # type: ignore[no-untyped-def]
    rows[int(who[1:])] = row(who, f"e{int(who[1:]) // 2}", title=title)
    return rows


def test_unchecked_batches_never_change_the_state(rig, stream) -> None:  # type: ignore[no-untyped-def]
    champion(rig, stream)
    held = _held(rig, org(8))
    with pytest.raises(psycopg.Error, match="not reconciled and verified clean"):
        _advance(rig, held)  # held, not reconciled
    rec = _released(rig, _titled("Engineer L9"))  # reconciled, no label
    with pytest.raises(psycopg.Error, match="not reconciled and verified clean"):
        _advance(rig, rec)
    _label(rig, rec, "verified_fault")
    with pytest.raises(psycopg.Error, match="not reconciled and verified clean"):
        _advance(rig, rec)
    assert rig.world.row("SELECT count(*) FROM scoring_state WHERE tenant_id=%s", rig.tenant) == (0,)
    _label(rig, rec)  # the latest label wins
    assert _advance(rig, rec) is True
    assert _advance(rig, rec) is False  # one advance per batch
    assert rig.world.row("SELECT count(*) FROM scoring_state WHERE tenant_id=%s", rig.tenant) == (1,)


def test_a_stale_previous_state_is_refused(rig, stream) -> None:  # type: ignore[no-untyped-def]
    champion(rig, stream)
    b = _released(rig, org(8))
    _label(rig, b)
    with connect("ns_assessment", rig.db) as c:
        s = sv.State(sv.Counter(), set())
        with pytest.raises(psycopg.Error, match="stale previous state"):
            sv.save(c, rig.store, rig.tenant, rig.domain, b, s, "f" * 64)


def test_a_plan_on_record_shows_in_the_evidence_and_the_impact(rig, stream) -> None:  # type: ignore[no-untyped-def]
    champion(rig, stream)
    _released(rig, org(8))
    b = _held(rig, _titled("Engineer L9"))
    plan = {"plan_id": "P1", "scope_digest": digest(["e3"]), "size": 1}
    with connect("ns_assessment", rig.db) as c:
        _v, a = asm.assess(c, rig.store, rig.tenant, b, plans=[plan])
    ev = rig.world.row("SELECT evidence FROM assessment WHERE id=%s", a)[0]  # type: ignore[index]
    assert ev["authorization"]["plans"] == [plan]
    assert ev["impact"]["plan_covered"] == ["e3"] and ev["features"]["n_chg"] == 0.0
    assert _ev(rig, b)["authorization"]["plans"] == [] and _ev(rig, b)["features"]["n_chg"] == 1.0


def test_drift_is_a_note_and_an_alert_and_never_changes_the_score(rig, stream, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    champion(rig, stream)
    _released(rig, org(8))
    b = _held(rig, _titled("Engineer L9"))
    quiet = _ev(rig, b)
    assert quiet["drift"]["alert"] is False
    monkeypatch.setattr(sv, "drift", lambda *a: {"value": 99.0, "days": 9, "alert": True})
    loud = _ev(rig, b)
    assert loud["drift"] == {"value": 99.0, "days": 9, "alert": True}
    assert any("slow drift running" in w for w in loud["warnings"])
    for k in ("score", "hold", "threshold", "features"):
        assert loud[k] == quiet[k]


def test_cusum_collects_a_slow_drift_over_days() -> None:
    import numpy as np
    hist = np.full(100, 3.0)
    s = sv.State(sv.Counter(), set())
    first = sv.drift(hist, s, 3.0)
    assert first["value"] == 0.0 and first["days"] == 0 and first["alert"] is False
    for n in range(1, 20):  # every day a little above the history
        d = sv.drift(hist, s, 5.0)
        s.cusum, s.drift_days = d["value"], d["days"]
        assert d["days"] == n
        if d["alert"]:
            break
    assert d["alert"] is True and d["days"] > 2


def test_elapsed_days_adds_a_warning_and_a_rate_and_leaves_the_score(rig, stream) -> None:  # type: ignore[no-untyped-def]
    champion(rig, stream)
    b1 = _released(rig, org(8))
    b2 = _held(rig, _titled("Engineer L9"))
    one = _ev(rig, b2)
    assert one["elapsed_days"] == 1 and one["rate_per_day"] is None and one["warnings"] == []
    rig.world.admin.execute("ALTER TABLE batch_manifest DISABLE TRIGGER USER")
    rig.world.admin.execute("UPDATE batch_manifest SET as_of = as_of - interval '3 days' WHERE batch_id=%s", (b1,))
    rig.world.admin.execute("ALTER TABLE batch_manifest ENABLE TRIGGER USER")
    three = _ev(rig, b2)
    assert three["elapsed_days"] == 4 and three["rate_per_day"] == pytest.approx(1 / 4)
    assert any("4 days" in w for w in three["warnings"])
    for k in ("score", "hold", "threshold", "features"):
        assert three[k] == one[k]


def _logins(rig):  # type: ignore[no-untyped-def]
    return first_model.Logins(connect("ns_training", rig.db), connect("ns_release", rig.db),
                              connect("ns_assessment", rig.db))


def _history(tmp: Path, days: int = 130) -> Path:
    from nullshift.twin.config import make
    from nullshift.twin.scenario import simulate
    for od, _ in simulate(make(1001, population=200)):
        if od.day >= days:
            break
        (tmp / f"{od.date}.ndjson").write_bytes(ndjson(od.rows))
    return tmp


def test_one_command_makes_the_first_model_and_a_sealed_batch_becomes_held(rig, tmp_path) -> None:  # type: ignore[no-untyped-def]
    hist = _history(tmp_path)
    b = _sealed(rig)
    with connect("ns_assessment", rig.db) as c, pytest.raises(Refused, match="no champion"):
        asm.hold_and_assess(c, rig.store, rig.tenant, b)
    assert rig.world.row("SELECT state FROM batch WHERE id=%s", b) == ("sealed",)
    argv = ["--tenant", str(rig.tenant), "--history", str(hist), "--actor", "mia"]
    assert first_model.main(argv, _logins(rig), rig.store) == 0
    with connect("ns_assessment", rig.db) as c:
        _v, a = asm.hold_and_assess(c, rig.store, rig.tenant, b)
    assert rig.world.row("SELECT state FROM batch WHERE id=%s", b) == ("held",)
    ev = rig.world.row("SELECT evidence FROM assessment WHERE id=%s", a)[0]  # type: ignore[index]
    assert ev["state_note"] == ""  # saved warm-up state and a live-shaped model
    assert first_model.main(argv, _logins(rig), rig.store) == 2  # a second run is refused


def test_the_first_model_command_refuses_a_short_history(rig, tmp_path) -> None:  # type: ignore[no-untyped-def]
    hist = _history(tmp_path, 40)
    assert first_model.main(["--tenant", str(rig.tenant), "--history", str(hist), "--actor", "mia"], _logins(rig), rig.store) == 2
    with connect("ns_assessment", rig.db) as c, pytest.raises(Refused, match="no champion"):
        asm.hold_and_assess(c, rig.store, rig.tenant, _sealed(rig))


def _sealed(rig) -> uuid.UUID:  # type: ignore[no-untyped-def]
    rig.hr.publish(org(8), page_size=3)
    from nullshift.ingest.seal import seal
    with connect("ns_ingestion", rig.db) as c:
        return seal(c, rig.store, rig.tenant, rig.domain, rig.source, "hr-1", rig.hr.client().fetch("snapshot")).batch_id

