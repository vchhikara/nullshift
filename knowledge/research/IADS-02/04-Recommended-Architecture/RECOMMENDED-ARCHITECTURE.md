# Recommended architecture and deployment

## Components and trust boundaries

| Component | Input -> output | Owns | Explicitly not allowed |
|---|---|---|---|
| Source collector | authenticated REST pages -> raw artifact + manifest | connector cursor, complete fetch, checksum | change IGA, accept missing page as delete |
| Canonicalizer | raw + schema + reconciled state -> candidate delta | mapping version, canonical snapshot, diff | modify raw data; use unverified staged state as truth |
| Validator | manifest/delta + proposed graph -> invariant findings | required fields, scope, graph and completeness | override violated invariants |
| Feature worker | sealed delta + frozen baseline -> feature vectors | deterministic feature definitions and support | mutate history or use future records |
| Detector bank | features + pinned model -> assessment | component scores, calibration, reason codes | approve or dispatch |
| Impact simulator | diff + current IGA policy/role graph -> impact vector | versioned effect simulation, uncertainty | execute changes or claim exact impact without target evidence |
| Release authority | assessment + policy + reviewer evidence -> committed decision | authorization, ordering, dependency, state and audit | act as HR source, bypass hard constraints |
| Reviewer UI/API | tenant-bound evidence -> signed decisions | verified identity, approval scope/reason, SLA | client-side policy, raw unrestricted exports |
| Dispatcher | committed outbox -> target operation attempts | idempotency ledger, retries, receipts, reconciliation | read arbitrary staged payload, consume uncommitted decisions |
| Reconciler | receipts + target readback -> applied/partial/unknown | expected state and observed state versions | mark applied on HTTP 200 alone |
| Trainer/registry | verified labels + eligible history -> signed model release | dataset lineage, train/val/test, artifact metadata | update champion without approval; execute untrusted model pickle |

One logical application, separate processes/service identities. MVP uses CLI and local files/SQLite. Production runs collector/canonicalizer and scoring workers with staging-write and baseline-read permissions; release API with policy and approval tables; dispatcher with read-only released plans and scoped target credentials; trainer with no target network access. PostgreSQL is authoritative for transactional state; raw and processed snapshots are encrypted immutable object artifacts referenced by digest. Use separate DB roles, tenant scoping and network policies. DB transaction creates release plan/outbox and audit. Worker claims committed work (lease, retry, fencing token); external call outside SQL transaction. Job recovery must not release twice or skip an uncertain outcome. See diagrams and contracts.

## Sequence and versioning

1. Collector fetches source generation g, checks stable cursor/snapshot token, page count, record count and last page marker, then finalizes manifest. A fetch failure stays incomplete. Use ETag/If-Match or vendor snapshot token where available; without consistency mechanism request bounded staging plus consistency checks and hold ambiguous generations.
2. Candidate includes source revision, previous committed revision, schema/mapping version, raw hash, normalized hash and state base version. No inference from missing row unless full authoritative coverage established.
3. Compute proposed full graph and features from fixed pre-state. Record model and calibration artifact IDs and hashes. Score may be computed concurrently, but only complete generation can enter release authority.
4. Evaluate policy with simulated impact against exact policy and target baseline. Record policy version and signed assessment. Risky, uncertain or invalid work remains in staging. An operator can see queue and impact estimates without seeing all PII.
5. In the authority transaction, lock source/affected domain, check expected state version, no predecessor in doubt, policy/evidence freshness and quorum; persist approved plan, ledger and outbox. Reject stale assessment and rescore if any input version changes. Auto-release only in enabled tenant policy for well-supported low-impact valid batches. Review approval cannot waive hard errors.
6. Dispatcher verifies digest/signature and operation membership, writes attempt record, issues scoped call, records per-op response. If result is ambiguous, check target state and idempotency semantics before retry. Reconcile all intended effects before advancing committed source cursor.
7. Store outcomes independently of approval. Feedback labels require HR verification and downstream reconciliation plus maturation delay; approved anomalies are not immediately incorporated.

## Deployment progression

Local: one process invoking modules, SQLite gate with mock sink, direct dependency pins. Production: Linux containers on supported host or managed container platform, replicated DB if recovery objectives require; isolated worker/service accounts; object bucket, secret store, private network. TLS/mTLS, IdP OIDC, encrypted backups, access logs. Use rolling deploy with schema compatibility; deploy model independently of code through versioned registry. Separate dev/staging/prod datasets and credentials; non-production never writes live IGA.

Enterprise: horizontally partition by tenant/source and batch IDs; stateless scoring workers with read-only artifact cache, chunk-level parallel extraction, aggregate final reduce. Hot tenant isolated to dedicated worker/DB shard if contention, dedicated keys and backup boundaries if required. Optional durable event bus and Flink only when justified by arrival SLA or throughput. Stream provisional features with watermarks; batch seal remains authoritative. Multi-region deployment must choose a single writer or consensus/fenced leader per tenant/source; avoid split-brain release. Data sovereignty and failover scope negotiated with tenant; measure recovery objectives.

## Observability objectives (proposed, not promises)

Measure p50/p95/p99 completion-to-assessment, hold-to-review, release-to-reconciliation, per-stage failures and data freshness. Define explicit deadline from source expected delivery and separate urgent-revocation SLA. Alert on stalled sequence, missing data, stale models, unacknowledged delivery, policy mismatch and audit failures. Every decision has correlation ID but no raw identity data in metric labels or traces. Suggested pilot: assess 99% of sealed batches within 15 minutes at target load, zero known unauthorized dispatches in fault injection, and recover all committed outbox intents after restart. Establish actual SLO and error budgets with owners; target policy and quota may make those timing goals infeasible. Zero observed violations is not proof of zero probability.
