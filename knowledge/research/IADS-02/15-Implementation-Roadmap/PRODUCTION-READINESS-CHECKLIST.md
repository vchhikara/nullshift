# Production readiness checklist

Status: **research prototype only**. Checked items mean verified in local synthetic tests, not validated in production. Unchecked items are release blockers where applicable.

## Research evidence
- [x] Original Python reference code, seeded generator and direct dependency pins delivered.
- [x] Nine completed main sparse delta experiments across 1k/10k/100k, three seeds each; preliminary run retained.
- [x] 14 local unit tests passed; mock sink retry after lost acknowledgement and restart tested.
- [ ] Complete million-employee benchmark (attempt timed out; no result) and full snapshot benchmark.
- [ ] Full synthetic graph/role/impact, dynamic population, transport and realistic persistence implemented; matched counterfactuals.
- [ ] Fresh preregistered held-out evaluation, hierarchical baselines/ablation, uncertainty, harmful-batch metrics and calibration study.

## Identity correctness and security
- [ ] HR source contract complete; revision/cursor/page semantics, explicit deletion and mapping validated.
- [ ] Sole gate controls downstream IGA path; direct paths disabled or vendor-native equivalent, verified negative tests.
- [ ] Immutable raw/canonical artifact and manifest, signed and independently protected; encrypted store and retention approved.
- [ ] Tenant authorization enforced in APIs, jobs, queries, exports, backup; cross-tenant penetration and negative tests.
- [ ] Strong identity and SoD; distinct principal approvals, digest/version binding, expiry, evidence, revocation path and break-glass approved.
- [ ] Production transactional authority/outbox and per-operation ledger verified under concurrent writers, crash, failover; idempotency/version support of actual target verified.
- [ ] Real IGA policy dry-run matches applied effects; per-op partial/unknown reconciliation and correction runbook tested in sandbox.
- [ ] Protected independently verified urgent revocation lane; no generic fail-open or mass emergency bypass.
- [ ] Model registry with signed versions, point-in-time eligibility and delayed labels, drift/poison monitoring, shadow and rollback.
- [ ] Audit append-only controls and independent retention/checkpoints, alert on gaps; key rotation and restore test.
- [ ] Privacy/data governance, approved legal basis, minimization/retention, incident plan and data residency reviewed.
- [ ] Resolved dependency locks/hash, SBOM, license and vulnerability checks; hardened images, secrets and network segregation.
- [ ] Independent security review/penetration test and remediation; no untrusted model serialization.

## Operational validation
- [ ] Agreed workload, latency, throughput, RPO/RTO, urgent revocation and review SLA; realistic concurrent tenants and target quota measured.
- [ ] Fault injection of all FMEA cases and restore/failover drills with target reconciliation; alerting/on-call ownership.
- [ ] Authorized real historical and prospective shadow validation, independent random pass labels, reviewer usability, harm and workload tolerances approved.
- [ ] Deployment/canary/rollback and operator training; sign-off by HR, IGA, security, privacy, SRE and model owner; controlled enablement per tenant.

No automatic production release should occur before required checks are complete. Local tests do not establish enterprise-scale reliability, security, compliance, or ML efficacy.
