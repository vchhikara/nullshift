# NullShift | Source section 10.4

### 10.4 Common contract and safety architecture

| API or event | Essential fields and semantics |
|---|---|
| `POST /v1/batches` | Tenant/source scope from authenticated identity, source sequence, source contract version, snapshot/delta type, expected count and content digest where available; idempotency key |
| `PUT /v1/batches/{id}/parts/{part}` | Part number, range/cursor, content hash, schema version; repeat same digest is idempotent, conflicting digest fails closed |
| `POST /v1/batches/{id}/seal` | Manifest, expected count, source watermark, full-source snapshot token or ordered delta end marker; validate before transition; immutable content hash |
| `GET /v1/batches/{id}/evidence` | Redacted expected/observed features, baseline interval, uncertainty, reasons, policy impact, model/policy versions and hash |
| `POST /v1/batches/{id}/decisions` | Decision, payload hash, expected state version, base generation, reviewer identity from auth, reason/ticket, evidence version; reject stale decision |
| `GET /v1/approved/{source}/snapshots/{generation}` | Approved immutable snapshot, generation-bound cursor; authentic target identity; no raw/quarantined content |
| `batch.approved.v1` | Outbox event, unique release ID, exact payload hash, prior approved generation, sequence, model and policy version; consumers verify authorization and deduplicate |
| `delivery.receipt.v1` | Target, release and operation IDs, status, target reference, observed state/version, timestamps, error/retry class; authenticated and idempotent |

These are **proposed** APIs, not vendor APIs. A client-chosen idempotency key alone is insufficient. Bind source identity, request body digest, tenant and operation. A payload hash proves byte integrity only, not correctness, origin or approval. Use TLS, trusted source credentials and auditable access; canonicalize JSON according to a declared deterministic scheme if using signatures/digests [S09]. Persist normalization/mapping version, feature extraction version, source evidence and exact input digest. Prohibit arbitrary executable content in ingestion and use parameterized queries. A raw data service and publisher must be separately authorized; access controls cannot rely solely on UI visibility.

```mermaid
stateDiagram-v2
  [*] --> Receiving
  Receiving --> Sealed: Verified complete manifest
  Receiving --> Invalid: Incomplete or inconsistent
  Sealed --> Evaluating
  Evaluating --> Quarantined: Risk, uncertainty or error
  Evaluating --> Approved: Policy permits
  Quarantined --> Approved: Authorized exact release
  Quarantined --> Rejected: Authorized reject
  Quarantined --> Superseded: Replacement received and linked
  Approved --> Publishing: Durable outbox and worker lease
  Publishing --> Reconciled: All effects confirmed
  Publishing --> DeliveryUncertain: Unknown or partial effects
  DeliveryUncertain --> Publishing: Safe retry or reconciliation
  DeliveryUncertain --> ManualRecovery: Cannot determine effects
```

**Invariant:** a target-bound operation must reference a durable approval for its exact batch digest, approved base generation and current release eligibility. Serialize by tenant/source and shared identity domain; reject or re-evaluate when upstream changes supersede the base. Recheck time-sensitive policy at publication. If a batch is rejected, source history and the approved projection must remain distinct: a later delta might depend on rejected data. Pause dependent releases until an authorized corrected full snapshot or explicitly rebased delta resolves the divergence. Never automatically apply the next delta against an incompatible base. Outbox insertion, generation change and approval state transition are atomic in the domain database; network calls are not. If the target may apply a request but the reply is lost, reconcile actual state or use a verified target idempotency mechanism before retrying. For a pull target, generation pointer changes only after approval; prevent mixing generations across pages, and verify aggregation completion. Rejection is not post-release undo. Compensation is separately reviewed using current policy and fresh state; automatic inversion of a destructive change is unsafe.

