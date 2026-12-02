# Failure mode analysis

Severity terms are qualitative: critical = possible unauthorized access or irreversible broad loss; high = significant correctness/revocation delay; medium = workload/limited delay. No fabricated probabilities/RPN. All retries bounded and audited. Invariant failures block dispatch, not just alert.

| Failure | Severity / detection | Default action | Recovery and validation |
|---|---|---|---|
| ML unavailable or timeout | high; heartbeat and assessment deadline | HOLD, no stale pass | restore signed compatible model, re-score immutable batch; verified urgent revocations separately |
| Confidence/support insufficient or stale baseline | high; age, coverage, drift and sample size | HOLD or review under approved manual evidence policy | verify source/impact, rebuild eligible history; don't train on held batch |
| Missing pages or upstream pipeline failure | critical if treated as deletes; manifest gap | HOLD_INCOMPLETE, cursor unchanged | retry source generation; never infer absent employees; verify counts/token |
| Duplicate same key/hash | medium; unique constraint | return current state, no duplicate outbox | inspect ledger; test repeat delivery after crash |
| Same key/different hash | critical; conflict | quarantine stream; source incident | obtain new authoritative revision; never overwrite |
| Out-of-order/replayed events | high; expected revision/old values | hold dependent successor | retrieve missing predecessor or approved rebase, re-score and audit |
| Reviewer incorrectly approves | critical; independent evidence and target mismatch may reveal | release limits/quorum; freeze next work on suspicion | incident, verify actual state, contain new grants, approve correction; can't undo exposure |
| IGA partial outage/429 | high/critical; receipts/latency | retry known-safe pending ops with jitter; unknown hold | target readback/version; reconcile partial state, pause dependent batches; approved compensation |
| Request times out after remote apply | critical; unknown status | do not blindly repeat non-idempotent call | lookup target or idempotency token; reconcile; escalate if ambiguous |
| Crash before authority commit | high; no committed outbox | no dispatch | repeat policy transaction after checking current versions |
| Crash after authority commit before dispatch | high; pending outbox age | durable pending | reclaim lease, verify plan and current validity; do not lose intent |
| Crash after remote commit before ack | critical; attempt without receipt | UNKNOWN or idempotent retry only | reconcile with target; mock test verifies same key, real connector must prove semantics |
| Multiple concurrent batches interact | critical; source and dependency versions | serialize per source by default; lock domains | rebase later work after predecessor, recompute graph/impact; test interleavings |
| Policy/model version changes after approval | high; version mismatch | invalidate approval / hold before dispatch | create fresh assessment/authorization; if already applying reconcile, don't rewrite plan |
| Database failover/network partition | critical if split-brain; writer fencing | pause authority when no durable quorum | restore single writer and outbox/ledger; reconcile unknowns; exercise DR |
| Audit persistence unavailable | high; audit append failed | fail authority transaction | restore durable audit; ensure no orphan release |
| Gradual corruption split across batches | critical; residual/window alarms | review across rolling window; gate cumulative impact | independent source investigation, freeze training, rebuild corrected history |
| Emergency revocation delayed by hold | critical; SLA alert | verified independently authorized narrow revocation path | reconcile with queued HR batch; revoke only confirmed target identities, no automatic mass revoke |
| Malicious/oversized payload or hot tenant | high; quotas/backpressure | reject malformed/incomplete; preserve status | safe retry with limits, isolate tenant worker; monitor no silent drop |

Fail-open not recommended. Degraded operation must be explicitly approved and bounded; high-risk changes remain held. Availability risk of withholding legitimate changes is real and must be managed operationally rather than hidden. Test FMEA using fake IGA with partial replies, duplicate responses, timeouts and version conflicts, then authorized vendor sandbox, not live employee access. Prototype tests only a subset; see evidence log.
