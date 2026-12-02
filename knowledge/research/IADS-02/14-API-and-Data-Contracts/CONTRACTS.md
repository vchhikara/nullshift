# API and data contracts (design v0.1)

This is a proposed production contract, not a deployed HTTP server. `openapi.json`, `batch-manifest.schema.json`, `delta-event.schema.json` and `control-plane.sql` are starter templates. The original local Python gate uses a smaller SQLite schema and trusted calls. All production operations require server-verified tenant identity and purpose-specific authorization. Tenant must be derived from trusted principal/connector binding, never accepted solely from user JSON. Endpoint paths include tenant-scoped opaque IDs; object existence should not leak across tenants.

## Interface semantics

| Method / path | Auth and purpose | Request / response |
|---|---|---|
| POST /v1/batches | source connector | manifest + immutable raw artifact reference; 202 staged job or 200 existing same key/hash; 409 conflict; incomplete batch not accepted as sealed |
| GET /v1/batches/{batch_id} | scoped reviewer/operator/audit | state, revision, digest, versions, summary and ETag; redact payload by role |
| GET /v1/batches/{batch_id}/assessment | scoped reviewer/audit | pinned features, reasons, anomaly rank/support, impact, policy and decision; 409 if not ready |
| POST /v1/batches/{batch_id}/reviews | authenticated human, authorized tenant | If-Match on version; digest, decision, reason, ticket and evidence refs; 201 audit event; no direct dispatch |
| POST /v1/batches/{batch_id}/release | internal authority role only | If-Match, pinned decision/plan digest, current source/target and policy versions; 202 authorized intent; never means applied; 409 stale/sequence/quorum |
| GET /v1/batches/{batch_id}/operations | scoped reviewer/dispatcher/audit | paginated per-operation ledger, masked identifiers and status |
| POST /v1/batches/{batch_id}/reassessments | internal/scoped operator | request new assessment, no overwrite; 202 |
| POST /v1/batches/{batch_id}/corrections | authorized source/operator | new manifest and lineage/rebase proposal, not mutable old batch; 202 |

Use HTTPS, OAuth/OIDC short-lived scoped tokens or mTLS for service identity. Source collector must prevalidate endpoint, size and digest and fetch object via configured internal storage, not arbitrary URI (SSRF). All mutation operations require an idempotency key bound to tenant+method+resource+canonical body; same key same digest returns original result, conflict -> 409. Conditional `If-Match` on versioned mutable control resource; exact expected version CAS in SQL. Use standard problem details (type, title, status, code, correlation_id) without raw PII. Return 401 invalid identity, 403 unauthorized, 404 scoped not found, 409 conflict/stale/sequence, 413 size limit, 422 schema/semantic invalid, 429 bounded rate limit, 503 temporary hold. Never retry conflict blindly; read state and reassess. All async mutation responses provide state and polling location. API role names are abstract, enforce full object + function + field authorization. No generic user-facing endpoint changes score/approval/authorization state directly.

## Core entities / grain

| Entity / PK | Key attributes and invariant |
|---|---|
| tenant / tenant_id | configuration, residency, active policy, approved model aliases; isolated key/scope |
| source_stream / tenant_id+source_id | last reconciled sequence/base version; lease/fence; allowed mapping |
| artifact / tenant_id+artifact_id | URI (internal), raw SHA256, size, content type, schema, creation, retention; immutable |
| batch / tenant_id+batch_id | source+sequence unique, raw/canonical digest, base state, scope, manifest, state/version, lineage |
| delta / tenant+batch+event_id | employee token, attr, old/new typed values, effective/arrival, expected old revision; unique canonical event key |
| identity_state / tenant+employee_id+revision | effective/known timestamps, canonical state, target reconciliation version; bitemporal if corrections |
| feature_set / tenant+batch+feature_schema | as-of time, feature vector, denominators/support, immutable artifact hash |
| model_version / tenant+model_id+version | train dataset hash, train end, config/code/schema, artifact digest, calibration reference, approval/expiry |
| assessment / tenant+assessment_id | batch hash/base, exact model/calibrator, policy and target versions, reasons/support/impact, signed digest; immutable |
| review / tenant+review_id | actor principal, role at time, decision, reason/evidence, assessment/plan hash, expiry; no self approval; unique principal per decision |
| release_plan / tenant+plan_id | immutable operation set digest, authorization version, approval scope, expected target versions; committed with outbox |
| operation / tenant+plan+op_id | per-op idempotency key, target connector, expected version, intended effect, receipt/unknown status; reconcile |
| outbox / tenant+outbox_id | committed plan ID, sequence, payload reference, available time, lease/fence, attempt count; never send uncommitted |
| audit / tenant+event_id | actor/service, action, old/new state, hashes, model/policy versions, reason, timestamp, correlation ID, prior hash and external checkpoint |
| verified_label / tenant+label_id | batch/event scope, HR truth label, verification time/evidence, adjudication, reconciliation, eligibility separate from approval |

Every cross-table reference includes tenant. Separate data storage and DB roles, row policies, field ACL and tests. Use tenant-aware key/foreign keys in SQL and object storage prefix/ACL; DB superusers and table owners may bypass RLS unless controlled; RLS is defense in depth, not sole control. Never let client set trusted tenant session context. Authority uses source row lock/serializable transaction (retry serialization failures with revalidation), reads locked current versions, validates quorum/evidence and no unresolved predecessor, writes plan and operations/outbox/audit atomically; rollback if any step fails. No network call inside transaction. Dispatcher takes lease and fence, verifies committed plan and digest, records attempt, calls target, records receipt/reconciles. Actual remote side-effect idempotency conditional on target capability, not guaranteed by unique SQL key alone.

### Target adapter interface (pseudocode)

```text
capabilities() -> {bulk, version_preconditions, idempotency_key, readback, dry_run, max_ops, rate_limit}
preview(plan, target_base_version, policy_version) -> effect_vector, support, unresolved_refs
apply(op, stable_key, expected_resource_version) -> {status, request_id, target_version, outcome}
readback(resource_id, operation_key?) -> current_state/version/known_outcome
reconcile(plan, operation_ledger) -> {complete, partial, unknown, differences}
```

Never presume SCIM bulk supports atomic transactions: RFC 7644 section 3.7 permits partial success and optional `failOnErrors` (S05). Probe target capability safely in authorized sandbox. On partial outcome track per-operation status and preserve audit. SCIM ETag and bulk are capability-dependent. No unreviewed compensating operation. Use stable operation key (tenant+plan+canonical op identity/digest) and reconcile before reusing across retries. Replayed correction has new plan but no duplicate effect for already-reconciled operation.
