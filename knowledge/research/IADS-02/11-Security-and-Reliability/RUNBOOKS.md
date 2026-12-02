# Operational runbooks (production design)

## Triage quarantined batch

1. Read tenant/source, manifest, reason and exact affected scope; check for missing/inconsistent pages, schema violation, known source deployment or planned change. Keep source cursor and dependent releases held. Do not edit batch.
2. Obtain independent HR owner/ticket evidence and compare expected affected identities, attributes, effective date and policy; simulate access impact and check for privileged grants, SoD conflicts and leaver urgency. Verify reviewer identity and quorum.
3. If valid and policy permits, bind approvals to digest, versions and expiry. Release authority rechecks all guards. If invalid, reject and request corrected new revision. If ambiguous, hold/escalate. Record timeline and evidence. Approve release and label truth separately.
4. Monitor per-op receipt and target readback; reconcile before advancing cursor. If partial, use runbook below. Log final outcome and independently confirmed label only after maturity.

## ML outage / stale or poisoned model

Freeze champion promotion and training on suspect input. Alert model steward and identity operations; hold risky changes. Check model signature, compatible schema, registry availability, calibration support and feature drift. Roll back to previously approved compatible and sufficiently fresh model only after verification; otherwise maintain hold/manual evidence path. Re-assess held batches with new decision IDs, not reused approvals. Use protected urgent revocation path when verified. Record outage and review backlog. Investigate contamination in dataset lineage; rebuild from trusted checkpoint; do not erase incident artifacts.

## Partial/uncertain target state

Stop dispatch for affected dependency domain. Determine attempts/keys, target request IDs, responses and current versions. Query/read back target and compare intended vs observed entitlements; do not assume timeout means no mutation. Retry only known-safe idempotent operations; otherwise create explicit reviewed correction/compensation plan, simulate and apply through same gate. If privileged erroneous grant may persist, incident commander authorizes narrow emergency containment. Verify final actual state and record any irreversible exposure/downtime; advance cursor or explicit rebase only after reconciliation. Preserve original evidence.

## Disaster recovery / audit

Set agreed RPO/RTO before production. Restore DB and object artifacts to consistent checkpoint, verify manifest/digests and keys, restore model versions, fence old dispatcher/leader. Compare outbox/attempt ledger with target state; treat missing/unknown remote results as incident, do not simply replay all. Check audit external anchors and tenant isolation. Restore read-only first, then score-only shadow, then controlled dispatch after sign-off. Exercise failover and restore regularly with synthetic fixtures, capture actual recovery times.

## Metrics and alerting

OpenTelemetry signals (S24); counters by bounded tenant category or secure per-tenant dashboards, not raw ID labels. Monitor source freshness/coverage, staging/queue age, model support/version, score distribution, review backlog, release latency, unknown/partial effects, stale approvals, DB/outbox health, invalid attempts and audit gaps. Alert with incident links and owners; avoid alert spam from every employee. Define SLOs and page thresholds with business/IGA stakeholders; no universal fixed anomaly threshold. Review false quarantine and missed harm by confirmed outcomes; track on-call and reviewer capacity. Run tabletop for holiday outage, bulk HR error and conflicting source correction.
