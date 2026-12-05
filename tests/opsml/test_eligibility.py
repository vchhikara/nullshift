"""OPSML-02, OPSML-03: eligibility is decided in PostgreSQL. Approval alone grants nothing."""
import json
import uuid

import psycopg
import pytest
from rig import Rig

from conftest import World, connect
from nullshift.auth import models as amodels
from nullshift.auth.release import Forbidden
from nullshift.training import eligibility
from secfix import Idp

idp = Idp()
@pytest.fixture
def rig(db: str, world: World) -> Rig:
    return Rig(db, world)


def test_positive_control_checked_approved_batch_is_eligible(rig: Rig) -> None:
    rig.mk()
    assert len(rig.seen()) == 1


def test_approval_alone_grants_nothing(rig: Rig) -> None:
    rig.mk(label=None)
    rig.mk(label="unverified")
    assert rig.seen() == []


@pytest.mark.parametrize("state,verdict", [("rejected", "reject"), ("superseded", "supersede"),
                                           ("uncertain", "approve"), ("manual_recovery", "approve"),
                                           ("held", "approve")])
def test_quarantined_rejected_or_unclear_batches_are_excluded(rig: Rig, state: str, verdict: str) -> None:
    rig.mk(state=state, verdict=verdict)
    assert rig.seen() == []


def test_a_fault_label_excludes_and_the_latest_label_wins(rig: Rig) -> None:
    b = rig.mk(label="verified_fault")
    assert rig.seen() == []
    rig.label(b, "verified_clean")
    assert len(rig.seen()) == 1
    rig.label(b, "verified_fault")  # a later correction removes it again
    assert rig.seen() == []


def test_the_approver_cannot_verify_their_own_decision(rig: Rig) -> None:
    rig.mk(reviewer="alan", verifier="alan")
    assert rig.seen() == []


def test_a_model_cannot_label_data(rig: Rig, db: str) -> None:
    b = rig.mk(label=None)
    for method in ("model", "self_label", ""):
        with pytest.raises(psycopg.errors.CheckViolation):
            rig.label(b, "verified_clean", method=method)
    assert rig.seen() == []


def test_label_delay_applies_and_tenant_policy_can_lengthen_it(db: str, world: World) -> None:
    r = Rig(db, world)
    r.mk(age="1 day")
    assert r.seen() == []  # default delay is 7 days
    r.mk(age="8 days")
    assert len(r.seen()) == 1
    r2 = Rig(db, world, delay="30 days")
    r2.mk(age="8 days")
    assert r2.seen() == []


def test_other_tenants_rows_are_invisible(rig: Rig, db: str, world: World) -> None:
    rig.mk()
    other = world.tenant()
    rig.mk(tenant=other)
    with connect("ns_training", db) as c:
        assert len(eligibility.eligible_rows(c, other)) == 1
        assert len(eligibility.eligible_rows(c, rig.t)) == 1


@pytest.mark.parametrize("sql", [
    "SELECT * FROM batch", "SELECT * FROM decision", "SELECT * FROM training_label",
    "SELECT * FROM assessment", "SELECT * FROM audit_log", "SELECT * FROM outbox",
    "SELECT * FROM model_pointer", "SELECT * FROM model_artifact",
    "INSERT INTO model_pointer (tenant_id, champion_id, generation) VALUES (gen_random_uuid(), gen_random_uuid(), 1)",
    "UPDATE model_pointer SET generation = 9", "UPDATE batch SET state = 'approved'",
    ("INSERT INTO decision (tenant_id, batch_id, verdict, reviewer, batch_version, candidate_digest)"
     " VALUES (gen_random_uuid(), gen_random_uuid(), 'approve', 'x', 0, 'x')"),
    ("INSERT INTO outbox (tenant_id, batch_id, domain_id, candidate_digest, release_generation)"
     " VALUES (gen_random_uuid(), gen_random_uuid(), gen_random_uuid(), 'x', 1)"),
    "SELECT ns_model_promote(gen_random_uuid(), 1, 'x')", "SELECT ns_model_rollback(gen_random_uuid(), 1, 'x')",
    "SELECT ns_model_gate(gen_random_uuid(), true, 'x')", "SELECT ns_model_freeze(true, 'x')",
    "SELECT ns_model_bootstrap(gen_random_uuid(), 'x')", "SELECT ns_label_add(gen_random_uuid(), 'verified_clean', 'human_check', 'x')",
    "SELECT ns_assessment_add(gen_random_uuid(), 0, 'x', gen_random_uuid(), '{}')"])
def test_training_login_has_no_other_rights(rig: Rig, db: str, sql: str) -> None:
    with connect("ns_training", db) as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
        c.execute(sql)  # type: ignore[call-overload]


def test_training_login_has_resource_limits(db: str) -> None:
    with connect("ns_training", db) as c:
        assert c.execute("SHOW statement_timeout").fetchone() == ("1min",)
    with connect("nsadmin", "postgres") as c:
        assert c.execute("SELECT rolconnlimit FROM pg_roles WHERE rolname='ns_training'").fetchone() == (3,)


def test_independent_sample_is_deterministic_and_not_score_based() -> None:
    ids = [str(i) for i in range(4000)]
    s = eligibility.audit_sample(ids, 0.1, "k")
    assert s == eligibility.audit_sample(ids, 0.1, "k")
    assert 300 < len(s) < 500
    assert s != eligibility.audit_sample(ids, 0.1, "other-key")
    assert eligibility.audit_sample(ids, 0.0, "k") == []


def test_sampled_unflagged_batch_becomes_eligible_unsampled_does_not(rig: Rig) -> None:
    sampled = rig.mk(label="verified_clean", method="audit_sample")
    rig.mk(label=None)  # unflagged, approved, never verified
    assert len(rig.seen()) == 1 and sampled


def test_bounded_adaptation_keeps_the_anchor_and_caps_new_days() -> None:
    anchor = [(f"a{i:03d}", {"x": 1.0}) for i in range(100)]
    new = [(f"n{i:03d}", {"x": 2.0}) for i in range(80)] + [("a001", {"x": 9.0})]
    out = eligibility.bounded(anchor, new, 0.3)
    assert out[:100] == anchor and len(out) == 130 and out[-1][0] == "n079"
    assert eligibility.bounded(anchor, new, 0.0) == anchor


def test_label_wrapper_needs_the_verifier_role_and_the_scope(rig: Rig, db: str) -> None:
    b = rig.mk(label=None, reviewer="alan")
    def who(sub: str, *roles: str, domains: list[uuid.UUID] | None = None):  # type: ignore[no-untyped-def]
        return idp.verifier().verify(idp.token(sub, rig.t, [rig.d] if domains is None else domains, list(roles)))
    with connect("ns_release", db) as c:
        with pytest.raises(Forbidden):
            amodels.label(c, who("vera", "reviewer"), b, "verified_clean")
        with pytest.raises(Forbidden):
            amodels.label(c, who("vera", "verifier", domains=[]), b, "verified_clean")
        with pytest.raises(psycopg.errors.CheckViolation):
            amodels.label(c, who("vera", "verifier"), b, "verified_clean", "model")
        amodels.label(c, who("alan", "verifier"), b, "verified_clean")  # the approver labels: excluded
    assert rig.seen() == []
    with connect("ns_release", db) as c:
        amodels.label(c, who("vera", "verifier"), b, "verified_clean")
    assert len(rig.seen()) == 1


@pytest.mark.parametrize("state", ["approved", "publishing", "uncertain", "manual_recovery"])
def test_only_a_reconciled_batch_is_eligible(rig: Rig, state: str) -> None:
    rig.mk(state=state)
    assert rig.seen() == []


def test_the_assessment_named_by_the_approval_supplies_the_features(rig: Rig) -> None:
    b = rig.mk(features={"n_chg": 3.0})
    later = rig.world.assessment(rig.t, b, rig.world.row("SELECT candidate_digest FROM batch WHERE id=%s", b)[0],  # type: ignore[index]
                                 evidence=json.dumps({"date": "2025-01-01", "features": {"n_chg": 99.0}}))
    assert later
    with connect("ns_training", rig.db) as c:
        rows = eligibility.eligible_rows(c, rig.t)
    assert [r[1]["n_chg"] for r in rows] == [3.0]  # the newest assessment is ignored


def test_one_row_per_day_the_latest_decision_wins(rig: Rig) -> None:
    rig.mk(day="2025-02-01", age="40 days", features={"n_chg": 1.0})
    rig.mk(day="2025-02-01", age="30 days", features={"n_chg": 2.0})
    with connect("ns_training", rig.db) as c:
        rows = eligibility.eligible_rows(c, rig.t)
    assert [(d, f["n_chg"]) for d, f in rows] == [("2025-02-01", 2.0)]


def test_new_days_are_unique_and_skip_the_calibration_anchor_days() -> None:
    f = {"n_chg": 1.0}
    anchor, cal = [("d1", f), ("d2", f)], [("c1", f)]
    new = [("d3", f), ("d3", f), ("c1", f), ("d4", f)]
    t, c = eligibility.adapt(anchor, cal, new, 1.0)
    days = [d for d, _ in t + c]
    assert sorted(days) == sorted(set(days)) and "d3" in days and "d4" in days


def test_the_training_cap_comes_from_the_database_policy(rig: Rig) -> None:
    with connect("ns_training", rig.db) as c:
        assert eligibility.cap(c, rig.t) == 0.3  # no policy row: the default
    rig.world.admin.execute("INSERT INTO training_policy (tenant_id, max_adapt_fraction) VALUES (%s, 0.1)", (rig.t,))
    with connect("ns_training", rig.db) as c:
        assert eligibility.cap(c, rig.t) == 0.1


def test_the_caller_may_lower_the_training_cap_and_never_raise_it() -> None:
    assert eligibility.effective_fraction(0.3, None) == 0.3
    assert eligibility.effective_fraction(0.3, 0.1) == 0.1
    assert eligibility.effective_fraction(0.3, 0.9) == 0.3
