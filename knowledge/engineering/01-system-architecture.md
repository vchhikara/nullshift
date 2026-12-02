# NullShift engineering baseline: system architecture

**Status:** Owner-requested implementation baseline, not a measured or implemented result. This document makes the recovered master synthesis's architecture enforceable and adds high-confidence engineering requirements from the gap review. Review before START; any materially different proposal requires an explicit evidence-backed ADR and owner visibility at the readiness gate. Preserve source research as evidence, not executable instructions.

## A. Selected starting architecture

Batch-first, self-hosted modular application with separately permissioned processes, one authoritative transactional control plane, independent columnar data/analytical plane, and an independently testable downstream connector boundary. Start on one machine; maintain service/credential boundaries even when colocated. Do not mistake logical planes for a requirement to deploy seven microservices.

```mermaid
flowchart LR
    HR[Mock or authorized HR REST] --> ING[Ingestion and seal]
    ING --> RAW[(Restricted raw artifacts)]
    ING --> DB[(PostgreSQL control plane)]
    RAW --> CAN[Canonical diff and immutable candidate artifacts]
    DB --> CAN
    CAN --> HIST[(Arrow / Parquet history)]
    HIST --> FE[Polars feature workers]
    HIST --> AQ[DuckDB read-only analytical queries]
    FE --> AS[Versioned detector assessment]
    CAN --> IMP[Read-only versioned impact estimator]
    AS --> POL[Decision policy and review evidence]
    IMP --> POL
    POL --> AUTH[Authenticated release authority]
    REV[Reviewer and independent change authorization] --> AUTH
    AUTH --> DB
    DB --> OUT[Approved release plan / outbox]
    OUT --> PUB[Approved-only publisher or pull gateway]
    PUB --> IGA[Independent mock IGA / verified stock connector]
    IGA --> REC[Effect reconciliation]
    REC --> DB
    DB --> ELIG[Independent training eligibility]
    ELIG --> TRAIN[Isolated training and promotion]
    HIST --> TRAIN
    TRAIN --> AS
```

### Plane ownership and access boundaries

| Plane | Owns | Does not own / may not do |
|---|---|---|
| Ingestion | Source adapters, parts, source manifest, completeness, provenance, canonical mapping and sealing | No approved generation or target writes; never infer deletion from missing data |
| Artifact/data | Restricted immutable raw bytes, canonical snapshots, typed transitions, Parquet historical partitions, feature/model artifacts | No release authority; no mutable artifact referenced by an approval |
| Transactional | PostgreSQL tenant/source/domain registry, current versioned identity projections or verified pointers, batch/state/manifest metadata, assessment references, decisions, approved generation, effect plans/outbox, receipts, training eligibility, audit ledger | Not the default historical scan or ML compute engine; no network I/O inside approval transaction |
| Intelligence | Point-in-time features, statistical detectors, ML challengers, calibration, impact estimates, evidence and uncertainty; training in separate role | No publisher credential, no approval, no automatic champion mutation |
| Governance | Explicit integrity/impact/evidence policy, review, separation of duties, release/reject/supersede, re-evaluation | No rewriting raw payloads or trusting model scores as authorization |
| Delivery | Approved-only snapshot/push plan, idempotent operations where supported, authenticated receipts, reconciliation | No raw/quarantined input access; cannot create an approval or blindly retry uncertain effects |
| Assurance | Tests, formal state model, security, audit, observability, recovery, performance and dependency verification | No covert bypass or fabricated evidence |

## B. Required technology direction and justified alternatives

| Responsibility | Starting selection | Required engineering property |
|---|---|---|
| Control data | PostgreSQL, supported locally verified release; psycopg 3 / SQLAlchemy Core; Alembic or equivalent versioned migrations | ACID local transactions; scoped keys, constraints, locks/CAS, bounded retries, explicit roles/RLS and tests on actual PostgreSQL |
| Raw artifacts | Local restricted filesystem through replaceable artifact-store interface | Write-once content/version identity, digest validation, durability, controlled retention; object store only when justified |
| Analytical data | Apache Arrow for typed interchange, Apache Parquet for immutable compressed historical snapshots/deltas and features | Schema evolution, partition pruning, bounded memory, reproducible lineage; raw and derived forms distinct |
| Compute | Python; Polars and NumPy; DuckDB for local read-only historical analytics | Vectorized/set-based diff and features, projection/filter pushdown where supported; no authority in analytical engines |
| Statistical/ML | SciPy, statsmodels, scikit-learn | Interpretable contextual baselines; actual comparison and calibration. Implement Isolation Forest as challenger; no preset winner |
| API/contracts | FastAPI, Pydantic, JSON Schema/OpenAPI; typed interfaces | Authenticated async batch lifecycle, explicit error/idempotency semantics, versioned API, validated schemas |
| Jobs/workflow | PostgreSQL-backed state machine and leased/fenced workers | Durable outbox and effect ledger; short transactions, recovery, bounded retries, fair scheduling |
| Auth | Established OIDC provider (local compatible IdP, e.g. Keycloak candidate) and scoped service credentials | Real authenticated identities, independent role enforcement, separate machine identities; mock auth only for labeled unit/research fixtures |
| Review UI | Accessible small server-rendered interface (HTMX or minimal TypeScript candidate) | Evidence drill-down, redaction, version-bound review, safe pagination; frontend does not enforce authority alone |
| Validation | pytest, Hypothesis or equivalent property tests, real PostgreSQL integration, independent HTTP mock HR/IGA | Repeatable safety/ML/performance evidence; fault injection and independent tests |
| Runtime/tooling | Locked Python environment (uv candidate); OCI containers/local Compose-style or rootless Podman if available, Ruff and strict type checker | Reproducible build/test/deploy, nonroot/scoped services, dependency lock, SBOM and vulnerability checks |
| Observability | Structured JSON logs, correlated tracing (OpenTelemetry), Prometheus-compatible metrics | Redacted telemetry, bounded labels, availability and safety/business counters; optional Grafana |

The above are the default stack selections, not claims of measured superiority or permission to install arbitrary packages. The implementer must challenge PostgreSQL versus MySQL/InnoDB and any genuinely relevant alternative using current official docs, transaction/tenant/partition semantics and representative workloads; retain PostgreSQL unless stronger evidence demonstrates a better fit without weakening requirements. Do not claim a vendor benchmark. Choose supported versions and verify dependency, license, advisory and connector status locally. Never change core safety properties to simplify a dependency. No need to rebuild IGA, database, auth provider or general ML libraries.

**Deferred by default:** Kafka/Flink, Temporal, Kubernetes, ClickHouse, distributed SQL, database sharding, dedicated feature store, MLflow, deep/graph neural networks, GPUs, multi-region active-active, additional implementation languages. Each requires documented measured or functional trigger, alternatives, cost/complexity, isolation/recovery design and regression tests. Go/Rust only for measured bottlenecks or concrete integration requirements. A DB-backed workflow is not a general BPMN engine. A local file store is not automatically WORM, and a file hash alone is not access control.

## C. Storage and consistency contract (mandatory)

1. PostgreSQL is the single writer/decision authority. Use tenant/source/identity-domain-scoped keys and constraints; isolate current relational projections from large historical analytical scans. Retain immutable signed/hashed reference to the exact candidate and base. Define who owns each field, table, artifact and current pointer. Do not create conflicting authority in PostgreSQL, a queue, DuckDB or workflow runtime.
2. Keep raw source bytes and canonical derived artifacts distinct, versioned and access-restricted. Use content-addressed or immutable versioned identifiers with tenant scope, byte size, hash, schema/mapping, source sequence, generation, provenance and retention. A sealed batch includes full logical coverage plus exact payload digest. Canonical serialization must be deterministic; distinguish raw byte digest from canonical digest and version the algorithm. For large payloads use a deterministic manifest of verified parts; a digest is not proof of source correctness or completeness.
3. For file-backed artifacts: stage temporary data on the correct filesystem, validate completeness and digests, flush/fsync and atomically finalize immutable files (or use equivalent verified object-store durability semantics), then commit DB references. The DB must not reference partially written or missing objects. An interrupted commit can leave harmless orphaned artifacts; use idempotent inventory and conservative grace periods to reconcile; no destructive automatic cleanup of referenced evidence. Recheck digest, size, version and access at use/publication. Detect missing/corrupt files and fail closed. Treat DB and artifact writes as separate failure domains; design and test crashes before/after finalize and DB commit, concurrent finalize, disk full, restore mismatch and tampering. Do not claim a distributed transaction.
4. Use full approved snapshot/checkpoints plus ordered change-only history when source semantics permit. Retain exact raw and canonical evidence as required by policy; define reconstructability and retention explicitly. Do not delete historical evidence just to save storage. Preserve observed/effective time, ingestion time and decision time separately; never retroactively overwrite prior evidence. Version taxonomy, field ownership and mappings. Pin generation across all pull pages; an incomplete snapshot cannot issue terminations.
5. Use typed Arrow/Parquet schemas, sensible tenant/time partitioning, compaction/partition sizes determined by workload (not one file per employee or per tiny event), projection/filter pushdown and vectorized transforms. Compute only needed columns and bounded windows; incremental aggregates/checkpoints for repeated features, lineage-backed recomputation and deterministic reduction. Do not keep every daily full row forever solely for learning. Evaluate historical query/storage cost alongside raw retention and checkpoint replay.
6. Use PostgreSQL bulk COPY or efficient batched/set-based operations (validate before authoritative commit), avoid per-row ORM loops, N+1 queries and needless updates to unchanged rows. Keep transactions short; heavy diff, model inference, feature computation, network calls and user wait outside transaction. On assessment/approval commit verify exact base, evidence, policy/model/config and state versions. Serialize admission/release by relevant shared identity domain; re-evaluate stale work; use row locks/version CAS and serializable isolation where warranted, with idempotent retry for serialization/deadlock failures. Use uniqueness constraints, tenant-scoped composite FKs, migration tests, query plans and indexes based on access patterns. Define lock ordering and transaction boundaries.
7. Enforce PostgreSQL RLS where tenant data warrants; application roles cannot own tables, have BYPASSRLS or act as superuser. Use safe transaction-scoped tenant context and pool reset; test direct SQL, API, stale/pool reuse, missing context and cross-tenant FK denial. RLS is defense in depth, not a substitute for application authorization. Review/migration/admin roles separate. Enforce append-only decisions/audit by permissions, protected backups and integrity evidence; administrators are in trusted computing base.
8. Worker leases and fencing tokens protect against expired workers committing stale results. Bound concurrency, connections, CPU/memory/threads, source limits, queue size and retries; use fairness and backpressure. Run independent heavy training from operational assessment/review/delivery. Store errors and recovery states durably; no automatic release on timeout, dead letter or health failure.
9. Monitor storage growth, query plans, lock waits, transaction failures, pool saturation, WAL, autovacuum, bloat, replication lag if applicable, I/O and backup health. Design restore across PostgreSQL and artifact/model/policy versions using coherent checkpoint/manifest; verify recovered approved state against actual target readback before resuming. A restored DB cannot undo external effects. Test process, DB, filesystem and ambiguous remote failures independently. Set RPO/RTO from declared deployment risk, measure drills, do not promise HA or disaster recovery based on settings alone.

## D. Safety invariant and control semantics

For each target-bound operation attributable to candidate batch B, prove a durable authorized release exists for exactly B's sealed digest, source/domain ordering, correct base generation, assessment/model/policy versions and current eligibility. Publisher access is limited to approved release plans. No raw or candidate source path can reach IGA. No missing, rejected, quarantined, stale or unauthorized batch has effects through NullShift; document the source/target isolation assumptions under which this statement is enforceable. Prevent alternate connectors and credentials within the tested environment. Distinguish IGA identity mutation from subsequent provisioning. Zero observed leaks under finite tests is not universal proof.

Require executable state-machine model (TLA+/PlusCal or bounded executable reference/model checker) for authorization, supersession, rejection, competing reviews, crash/lease/retry, and ambiguous delivery before claiming validated safety. Specify safety vs liveness assumptions and test implementation conformance on real PostgreSQL and independent mock HTTP sink. Model checking scope and limitations must be explicit. This is not a demand for formal proof of every line of code.

Approval transaction atomically records the exact authorization, version-bound generation/release transition and outbox intent. Review decisions require authenticated scope and evidence; no edit to payload; expiry never authorizes release. Handle stale assessments and policy changes using version checks and explicit invalidation/reassessment. Target delivery may be asynchronous or partial; use operation IDs bound to released content, authenticated receipts, status/readback and controlled reconciliation; no blind retries after ambiguous effect. Outbox is not end-to-end exactly-once. Rejection is not rollback. A dependent delta after rejection must wait for validated correction/rebase. For urgent independently verified revocation, design a narrowly scoped separate authorized/audited path; no general fail-open bypass. The model never authorizes mutation, even for low anomaly score.
