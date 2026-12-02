# Threat model outline (SEC-01)

Status: outline. Full model and independent review are tasks in M5. Each row needs a control and a test before it counts.

Trusted base: PostgreSQL administrators, the host OS and the key store. Compromise of these ends the guarantees. State this in every release report.

| ID | Threat | Planned control | Planned test | Milestone |
|---|---|---|---|---|
| T01 | Source forgery or replay | Source authentication, sequence and generation checks, payload-bound idempotency | Replay, reorder, forged-source tests | M1 |
| T02 | Payload tamper after assessment or approval | Digest check at approval and at publication | Mutate artifact between steps | M1 |
| T03 | Reviewer abuse (self-approval, stale review, wrong scope) | Separation of duties, version-bound decision, quorum policy | Negative auth tests | M1/M4 |
| T04 | Connector bypass (raw or candidate path to the IGA) | Separate credentials, publisher reads approved plan only | Direct publish attempt with each credential | M1 |
| T05 | Model or training poisoning | Eligibility gate, protected anchor, isolated training | Contaminated-label tests | M4 |
| T06 | Audit tamper | Append-only by privilege, off-host backup | Update/delete attempts as each role | M1 |
| T07 | Cross-tenant read | RLS, composite keys, pool reset, per-tenant artifact paths | Direct SQL, API, pooled-connection tests | M1 |
| T08 | Denial of service (oversize, decompression, queue flood) | Size and rate bounds, backpressure, fair scheduling | Fuzz and overload tests | M1/M5 |
| T09 | Ambiguous delivery | `uncertain` state, readback, no blind retry | Lost-ack and 202 tests | M1 |
| T10 | Secrets in logs or artifacts | Redaction, secret scan, file modes | Log sample scan, `detect-secrets` | M5 |
| T11 | Urgent revocation abuse | Scoped role, revoke-only, audit | Attempt to release a batch through the path | M1 |
| T13 | Compromised service sets an arbitrary tenant value in the session variable | Tenant derived from the validated token in the application layer. Per-service DB roles. Residual risk: a fully compromised service can still act as itself | Forged-tenant request tests | M1 |
| T12 | Restore mismatch | Backup manifest pairing, post-restore target readback | Restore drill | M5 |
