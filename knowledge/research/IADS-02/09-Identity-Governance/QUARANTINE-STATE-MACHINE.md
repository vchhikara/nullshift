# Pre-provisioning quarantine and release

## Safety invariants

1. Only the dispatcher has scoped downstream provisioning rights. All normal source paths are mediated; detect/configure bypass routes. Neither ML, ingestion nor reviewer can call IGA. Authorization is a persisted state, not a boolean in a request. No release from incomplete, unvalidated, invalid, stale or uncertain assessment.
2. Each authorization binds tenant/source, batch ID+digest, base revision, exact operation plan digest, model/calibration, policy, impact assessment, evidence, reviewer identity/scope/quorum and expiry. Release worker validates current versions and predecessor/dependencies atomically; stale approval invalidated, new decision record. Mandatory hard rules cannot be bypassed by human approval.
3. Write authorized immutable plan, outbox and audit in one SQL transaction. Delivery uses stable idempotency keys and expected resource versions; distinguish no attempt, acknowledged, failed, unknown and reconciled applied. Local atomicity does not imply remote atomicity (S04,S05). No next dependent release until predecessor fully reconciled or explicit authorized rebase.
4. Raw payload never edited. Corrections are new linked artifacts and versions. Replay only through gate with fresh assessment and version/operation reconciliation. Approval does not change training eligibility.

## State and transitions

| From | Event / guard | To | Action |
|---|---|---|---|
| RECEIVING | complete signed manifest; all pages verified | STAGED | seal immutable raw/canonical artifacts |
| RECEIVING | missing/corrupt/timeout | HOLD_INCOMPLETE | keep cursor, retry fetch/reconcile |
| STAGED | deterministic validation | INVALID or VALIDATED | persist findings; invalid requires correction |
| VALIDATED | pinned model and policy, adequate support | ASSESSED_PASS or QUARANTINED | store assessment, reasons and impact |
| VALIDATED | unavailable, stale, insufficient support | HOLD | no dispatch; page operator |
| HOLD | new evidence/model/retry | STAGED/VALIDATED | new versioned assessment; no old approval reuse |
| QUARANTINED | reviewer rejects | REJECTED | reason, independently confirm source repair; block dependent successor |
| QUARANTINED | valid evidence, required distinct approvers | APPROVED_PENDING_RELEASE | signed approvals bound to plan/version; expiry |
| ASSESSED_PASS | authorized auto policy | APPROVED_PENDING_RELEASE | system policy decision (not human approval) |
| APPROVED_PENDING_RELEASE | lock, current versions, dependency/sequence, all hard rules | RELEASE_AUTHORIZED | atomic outbox+audit+authorization |
| APPROVED_PENDING_RELEASE | any version/evidence stale | HOLD | invalidate approvals, reassess |
| RELEASE_AUTHORIZED | worker lease and verify | APPLYING | per-op attempt ledger, stable keys |
| APPLYING | all effects confirmed | APPLIED | reconcile, advance cursor; outcomes not instant training labels |
| APPLYING | partial failure/unknown | PARTIAL or UNKNOWN | freeze dependent operations, reconcile by readback |
| PARTIAL/UNKNOWN | verified safe retry / compensating plan | APPLYING or REMEDIATION | new attempt or approved correction with lineage |
| REMEDIATION | validated and reconciled correction | RESOLVED | update cursor via authorized rebase; do not erase incident |
| INVALID/REJECTED | corrected source artifact | new RECEIVING | immutable old state retained, explicit rebase decision |

The production design has more states than the local prototype. Reference code implements STAGED, ASSESSED_PASS, QUARANTINED, HOLD, INVALID, REJECTED, RELEASE_AUTHORIZED, APPLIED, two approvals, predecessor gate and mock sink. It deliberately has no unblock/rebase mechanism for rejected predecessor, no expiry or independently verified identity, no live IGA, and uses trusted local calls. It is not production authentication or complete state machine.

## Review and authorization

Roles: source operator (submit/correct, no approval), HR owner (verify source intent), security/IGA reviewer (evaluate access impact), release service (policy enforcement only), dispatcher (execute authorized plan), audit reader, model steward (train/promote, no release). Authenticate via trusted IdP and service identity; require tenant-bound object and function authorization and step-up MFA for high impact. Distinct principals, no self-approval and no same person acting through two accounts; enforce SoD through authoritative personnel identity. Quorum by policy; example two independent approvers for bulk risky changes, one HR and one security. Require reason, ticket, evidence, expiry, current hashes; no blanket or transferable approvals. High-impact approval plus constrained dry-run and canary where supported. Audit all denials and overrides; emergency action still separate governed signed plan. Human error: detect drift between approved and actual, target reconciliation, independent confirmation, incident response, reversible compensation where possible; previous exposure cannot be undone.

### Partial release

Default whole candidate batch authorization. Only if dependency graph is known, subset is dependency-closed and independently valid (manager changes, role conflicts, lifecycle order, source sequencing), simulate impact and re-score subset and remaining batch under pinned base. New subset plan digest and approval, record lineage. No cherry-picking to evade aggregate risk: parent hold persists, cumulative window monitors include all subsets. If target cannot atomically commit, track per-operation ledger. Never state whole batch APPLIED until reconciliation. If source is snapshot and partial apply alters base, next source generation must be rebased explicitly; block by default.

### Failure policies

Fail-open during ML outage maximizes flow but violates primary mission and can create irreversible exposure; reject as default. Fail-closed protects grants/privileges but can delay joiners and revocation of departed staff; holds must have SLA, alert and escalation. Degraded mode: independently verified revocation path with narrow target scope, separate authorization and audit, not a generic bypass or automatic mass deprovisioning from corrupt HR. Tenant-specific validated low-risk allowlist and fresh deterministic checks may permit limited degraded operations only if formally approved, with finite expiry and independent risk guardrail. Default all uncertain batches held. ML availability does not waive schema completeness or governance. Outage and backlog handling in failure analysis and runbook.
