## SRE - operability and review experience

| ID | Required implementation | Acceptance evidence |
|---|---|---|
| SRE-01 | Structured correlated redacted logs, trace IDs, bounded metric labels, stage latency, queue and error metrics, DB/worker saturation | Trace complete batch lifecycle through target receipt; verify no raw sensitive values in telemetry; no employee IDs as metric labels |
| SRE-02 | Business/model metrics: source freshness, false holds, review backlog/age, unsupported cohorts, drift, delivery uncertainty and unreconciled effects | Simulate missing source delivery, failed model, backlog and stuck reconciliation; alerts with actionable runbooks |
| SRE-03 | Health/readiness and safe degraded states, graceful shutdown, restart, backup/restore across control and artifact planes, post-restore target reconciliation | Actual failure drills and declared RPO/RTO measurements, durable committed decisions, no auto-release on dependency failure |
| SRE-04 | Accessible reviewer workspace: observed/expected, explanation, uncertainty, impact, cohort/identity drill-down, authorization evidence, version-bound decision and audit history | Authenticated UI/API tests, stale review, redaction, keyboard/accessibility and large-result pagination; measure scripted review workload, distinguish synthetic reviewer evidence from real study |
| SRE-05 | Reproducible local deploy and test commands; validated configuration, isolated dev/test, pinned images and nonroot services, migration/rollback/runbooks | Clean environment reproduction where feasible, actual integration test, upgrade/rollback verification; no production-ready claim solely from container startup |

