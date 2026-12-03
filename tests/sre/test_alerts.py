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


def test_every_alert_has_a_real_metric_and_runbook() -> None:
    src = (ROOT / "src/nullshift/obs/metrics.py").read_text()
    assert len(RULES) == 5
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
    text = reg.render()
    fired = set()
    for name, expr, _ in RULES:
        metric, state, limit = threshold(expr)
        sel = f'{metric}{{state="{state}"}}' if state else metric
        m = re.search(rf"^{re.escape(sel)} ([\d.-]+)$", text, re.MULTILINE)
        if m and float(m.group(1)) > limit:
            fired.add(name)
    # no operation is uncertain in this fixture (that alert is not simulated here)
    assert fired == {"SourceStale", "ReviewBacklogOld", "ReconciliationStuck", "AssessmentMissingOrStale"}


def test_a_source_that_never_delivered_reports_minus_one_and_raises_no_alert(db: str, world: World) -> None:
    t = world.tenant()
    world.domain(t)
    reg = Registry()
    with connect("ns_release", db) as c:
        business_metrics(c, t, reg)
    assert "nullshift_source_freshness_seconds -1.0" in reg.render()  # known gap: SourceStale ignores it
