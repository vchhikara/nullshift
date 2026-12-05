"""SRE-02: every alert names a real metric and a real runbook, and simulated faults cross the thresholds."""
import re
from pathlib import Path

from conftest import ROOT, World, connect
from nullshift.obs import Registry, business_metrics

RULES = re.findall(r"- alert: (\w+)\n\s+expr: (.+)\n\s+for: \S+\n\s+runbook: (\S+)",
                   (ROOT / "deploy" / "alerts.yml").read_text())


def threshold(expr: str) -> tuple[str, str, float]:
    m = re.fullmatch(r"(\w+)(\{state=\"(\w+)\"\})? > ([\d.]+)", expr)
    assert m, expr
    return m.group(1), m.group(3) or "", float(m.group(4))


def fired_alerts(text: str) -> set[str]:
    """An alert fires when any series of its metric (with its label, if any) is above the limit."""
    fired: set[str] = set()
    for name, expr, _ in RULES:
        metric, state, limit = threshold(expr)
        for m in re.finditer(rf"^{re.escape(metric)}(\{{([^}}]*)\}})? ([-\d.eE+]+)$", text, re.MULTILINE):
            if (not state or f'state="{state}"' in (m.group(2) or "")) and float(m.group(3)) > limit:
                fired.add(name)
    return fired


def test_every_alert_has_a_real_metric_and_runbook() -> None:
    src = (ROOT / "src/nullshift/obs/metrics.py").read_text()
    assert len(RULES) == 6
    for name, expr, rb in RULES:
        metric, _, _ = threshold(expr)
        assert f'"{metric}"' in src, name
        text = Path(ROOT / rb).read_text()
        assert name in text and "1." in text, rb  # the runbook names its alert and has steps


def test_simulated_faults_cross_the_alert_thresholds(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t, approved=4, reconciled=1)  # stuck reconciliation
    world.batch(t, d, state="held")  # held, no assessment
    with world.admin.transaction():  # test setup only: skip the version guard to age the row
        world.admin.execute("SET LOCAL session_replication_role = replica")
        world.admin.execute("UPDATE batch_manifest SET ingested_at = now() - interval '3 hours'"
                            " WHERE tenant_id = %s", (t,))
        world.admin.execute("UPDATE batch SET created_at = now() - interval '3 days' WHERE tenant_id = %s", (t,))
    reg = Registry()
    with connect("ns_release", db) as c:
        business_metrics(c, t, reg)
    # no operation is uncertain in this fixture (that alert is not simulated here)
    assert fired_alerts(reg.render()) == {"SourceStale", "ReviewBacklogOld", "ReconciliationStuck",
                                          "AssessmentMissingOrStale"}


def test_a_source_that_never_delivered_is_counted_and_raises_the_never_delivered_alert(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    world.source(t, d)  # registered source, no sealed batch
    reg = Registry()
    with connect("ns_release", db) as c:
        business_metrics(c, t, reg)
    text = reg.render()
    assert "nullshift_sources_never_delivered 1.0" in text
    assert "nullshift_source_freshness_seconds{" not in text  # no age for it, so SourceStale cannot see it
    assert fired_alerts(text) == {"SourceNeverDelivered"}


def test_a_stale_source_alerts_while_a_fresh_source_does_not(db: str, world: World) -> None:
    t = world.tenant()
    d = world.domain(t)
    stale_batch, _ = world.batch(t, d, state="assessing")  # manifest for source hr-1
    fresh_batch, _ = world.batch(t, d, state="assessing")  # moved to source hr-2 below
    fresh_src = world.source(t, d, "hr-2")
    with world.admin.transaction():  # test setup only: skip the append-only guard
        world.admin.execute("SET LOCAL session_replication_role = replica")
        world.admin.execute("UPDATE batch_manifest SET ingested_at = now() - interval '3 hours'"
                            " WHERE batch_id = %s", (stale_batch,))
        world.admin.execute("UPDATE batch_manifest SET source_id = %s WHERE batch_id = %s",
                            (fresh_src, fresh_batch))
    reg = Registry()
    with connect("ns_release", db) as c:
        business_metrics(c, t, reg)
    text = reg.render()
    ages = dict(re.findall(r'nullshift_source_freshness_seconds\{source="([^"]+)"\} ([-\d.eE+]+)', text))
    assert float(ages["hr-1"]) > 7200 and float(ages["hr-2"]) < 7200
    assert fired_alerts(text) == {"SourceStale"}


def test_review_metrics_count_decisions_by_verdict_and_measure_latency(db: str, world: World) -> None:
    from nullshift.obs.review_metrics import review_metrics
    t = world.tenant()
    d = world.domain(t)
    for verdict, age in (("approve", "2 hours"), ("approve", "4 hours"), ("reject", "10 minutes")):
        b, digest = world.batch(t, d, state="approved" if verdict == "approve" else "rejected")
        a = world.assessment(t, b, digest)
        with world.admin.transaction():
            world.admin.execute("SELECT set_config('app.tenant', %s, true)", (str(t),))
            world.admin.execute("INSERT INTO decision (tenant_id, batch_id, verdict, reviewer, batch_version,"
                                " candidate_digest, assessment_id) VALUES (%s,%s,%s,'rita',0,%s,%s)",
                                (t, b, verdict, digest, a))
        with world.admin.transaction():  # test setup only: age the batch row
            world.admin.execute("SET LOCAL session_replication_role = replica")
            world.admin.execute("UPDATE batch SET created_at = now() - interval '9 days' WHERE id = %s", (b,))
        with world.admin.transaction():  # the assessment time (held) differs from the creation time
            world.admin.execute("SET LOCAL session_replication_role = replica")
            world.admin.execute("UPDATE assessment SET created_at = now() - %s::interval WHERE batch_id = %s",
                                (age, b))
    reg = Registry()
    with connect("ns_release", db) as c:
        review_metrics(c, t, reg)
    text = reg.render()
    assert 'nullshift_review_decisions{verdict="approve"} 2.0' in text
    assert 'nullshift_review_decisions{verdict="reject"} 1.0' in text
    med = next(float(x.split()[-1]) for x in text.splitlines()
               if x.startswith('nullshift_review_latency_median_seconds{verdict="approve"}'))
    assert 10700 < med < 10900  # median of 2 h and 4 h is 3 h = 10800 s
    assert "tenant" not in text and "rita" not in text
