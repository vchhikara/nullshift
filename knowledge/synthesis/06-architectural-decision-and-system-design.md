## 6. Architectural Decision and System Design

### 6.1 Alternatives and decision

| Architecture | Correctness and strengths | Trade-off / suitable condition |
|---|---|---|
| Batch-first modular application with PostgreSQL control plane | Explicit complete-source seal; coherent old/new diff; atomic local decision and outbox; simple observability and recovery | Daily batch latency fits stated workload. Requires source completeness contract and careful worker isolation; heavy processing should be outside DB transactions. **Select.** |
| Streaming-first | Useful for genuine continuous authoritative deltas, low-latency telemetry and incremental features | Logical windows/partitions do not establish complete batches; distributed ordering, replay and coordination expand failure surface. Do not allow partition-local release. |
| Hybrid | Incremental source ingestion and provisional feature reduction, then batch seal and authoritative admission | Natural evolution if bursts or latency require incremental computation; cannot publish provisional findings as approved. |
| Single-process SQLite prototype | Simple deterministic research and local tests | No independently enforced role boundary, operational isolation or validated concurrent tenant coordination. Not production control plane. |
| Modular app with separately deployed workers | Isolates CPU, secrets and availability; supports horizontal feature computation without microservice consensus | Use one authoritative control database; pay only necessary process/deployment complexity. **Production-capable path.** |
| Distributed microservices with broker/stream runtime | Independent high-volume producers/consumers, scaling and replay | Cross-service failure recovery, partition coordination, operational burden, additional security boundaries. Adopt only after profiling proves need. |
| Existing IGA plus NullShift gateway | Reuses access policy and connectors; native limits provide defense in depth | Requires exclusive source routing, documented dry-run/readback and exact version semantics; authorized integration changes needed. Use for existing IGA, not purchase. |

The source investigations broadly favor Python/PostgreSQL. That agreement alone is insufficient; the architectural case is that the decision unit is inherently batch-complete, relational, ordered and security-sensitive. The transaction boundary needs unique keys, locks/CAS, versioned references and an append-only release record. A vectorized local computation stack fits the early sparse workload, and heavy CPU tasks can be isolated without inventing a new distributed consistency layer. PostgreSQL is selected for transactional coordination, not because all historical features must be computed in SQL. Python is selected for engineering leverage, model libraries and reproducible CPU experiments, not a guaranteed throughput level. Use compiled columnar operations on large snapshots, and profile before replacing individual modules.

Evolution: (1) SQLite/mock behavioral research; (2) PostgreSQL, separate service roles and processes, authenticated API/review, real source/target adapters and durable artifact storage; (3) scale feature workers and history storage, then optionally broker/stream processing with centralized admission. Keep the same batch/approval/effect contracts through each step.

### 6.2 Overall architecture

```mermaid
flowchart LR
  HR[Authoritative HR REST source] --> I[Ingestion adapter]
  I --> RAW[(Restricted immutable raw and canonical artifacts)]
  I --> CT[(PostgreSQL control ledger)]
  RAW --> DIFF[Seal validation and canonical diff]
  CT --> DIFF
  DIFF --> F[Point-in-time feature workers]
  F --> M[Frozen detector bank]
  DIFF --> IMP[Read-only impact evaluator]
  M --> EV[Immutable assessment and evidence]
  IMP --> EV
  EV --> POL[Versioned decision policy]
  POL -->|Needs review| Q[Quarantine and reviewer portal]
  Q -->|Reject| CT
  Q -->|Exact authorized approval| AUTH[Release authority]
  POL -->|Eligible auto-policy| AUTH
  AUTH --> CT
  CT --> OUT[Approved outbox and generation pointer]
  OUT --> PUB[Approved-only publisher or endpoint]
  PUB --> IGA[IGA connector and identity policies]
  IGA --> TARGET[Downstream systems]
  IGA --> REC[Effect and identity reconciler]
  TARGET --> REC
  REC --> CT
  CT --> VER[Independent correctness verification]
  VER --> TRAIN[Offline training and promotion]
  TRAIN --> M
```

Raw artifacts are inaccessible to the publisher and IGA. The assessment worker cannot approve, directly write approved state, invoke target mutations, or update the champion. The impact evaluator has read-only/simulation credentials; if the IGA cannot guarantee side-effect-free preview, use a local model and mark uncertainty. The release authority is the only writer of authorized plans and the approved generation pointer; the dispatcher reads only authorized artifacts/outbox and cannot write an approval. The reconciler reads actual effects and writes receipts, not authorizations. The reviewer API exposes redacted evidence through authenticated tenant-scoped access. Infrastructure administrators are part of the trusted computing base; privileged bypass must be constrained, logged and independently reviewed.

### 6.3 Components and interfaces

| Module/process | Input → output | Responsibility and boundary |
|---|---|---|
| Source adapter | HR API / manifest → staged parts and source attestations | Read-only source identity; paging, retries, source generation, rate limits, bounds, provenance; no target access |
| Sealing / normalization | Raw parts, source contract → immutable canonical artifact and manifest | Validate unique coverage, type, source lineage, deterministic mapping; no change to approved projection |
| State/diff worker | Base identity snapshots and candidate → canonical transition artifact | Validate old values, tombstones, precedence, identity correlation, referential integrity, graph invariants |
| Feature worker | Canonical changes and frozen historical reference → feature artifact | Deterministic, versioned, bounded computation; cohort exposures and quality support |
| Statistical/ML evaluator | Features and approved model/calibration bundle → score/evidence | Pure assessment; no feedback or model mutation on scoring path |
| Impact evaluator | Candidate + approved/target/policy versions → planned effects and uncertainty | Read-only local policy or verified dry-run; exact canonical planned-operation set where available |
| Policy engine | Integrity, anomaly, impact, uncertainty, plan evidence → decision proposal | Explicit rule outcomes and reason codes; no direct publishing |
| Review API/UI | Sealed evidence, authenticated human decisions → immutable reviews | Quorum, scope, ticket, reasons, evidence freshness; cannot override structural invalidity |
| Release authority | Proposal/reviews + fresh state/versions → authorized release plan | Serialize by identity domain; atomic CAS, generation/outbox, audit; signed or DB-enforced plan |
| Publisher/adapter | Approved plan → generation or target operations | Exclusive IGA credentials; per-operation identities and retries only under contract |
| Reconciler | Target state/logs/receipts → reconciliation and discrepancy evidence | Distinguish delivery from outcome; isolate unresolved dependencies |
| Model manager | Separately verified data + candidate artifacts → immutable champion pointer | Versioned training, shadow evaluation, signed promotion, rollback; no direct release access |

Service boundaries are enforceable permissions, not merely Python packages. The API process may orchestrate calls, but do not run everything under a superuser database credential. Use PostgreSQL transactions for control decisions and leases; immutable content lives in restricted file/object storage and relational indexes, with hashes verified before publication. On a local deployment, an append-only filesystem store plus durable metadata is sufficient if file write/fsync/rename and backup behavior are tested. In production, use protected content-addressed storage with access policies and retention. A database row containing a URI is not proof that the artifact exists, is complete or is immutable.

### 6.4 Normal batch processing

```mermaid
sequenceDiagram
  participant H as HR source
  participant I as Ingestion
  participant S as Seal and diff
  participant A as Assessment
  participant C as Release authority
  participant P as Approved publisher
  participant G as IGA and targets
  participant R as Reconciler
  H->>I: Consistent generation and all parts
  I->>S: Persist raw parts and completeness evidence
  S->>S: Seal, validate, compare to pinned base
  S->>A: Immutable canonical delta and exposures
  A->>A: Score, estimate impact, apply policy
  A->>C: Eligible proposal and exact plan digest
  C->>C: Lock domain, verify base and policy, commit approval + outbox
  C-->>P: Durable authorized release
  P->>G: Approved generation or operations only
  G-->>R: Target receipts and observed state
  R->>C: Mark reconciled or isolate discrepancies
```

Even a routine batch must be complete and explicitly authorized by a versioned automatic policy. Low anomaly alone is not sufficient. An ordinary but high-impact privileged grant can require human review regardless of score. The currently approved snapshot remains visible during ingestion and review; do not publish an empty replacement when a source is unavailable.

### 6.5 Anomalous batch handling

```mermaid
flowchart TD
  B[Sealed candidate] --> V{Integrity valid?}
  V -->|No| IV[Invalid or incomplete: no release]
  V -->|Yes| A[Anomaly, impact and uncertainty assessment]
  A --> D{Policy eligibility}
  D -->|Ordinary and safe| R[Release authority rechecks exact plan]
  D -->|Anomaly, impact or uncertainty| Q[Quarantine with immutable evidence]
  Q --> E[Reviewer investigates source and independent plan]
  E -->|Corrected data needed| X[Reject or supersede: retain history]
  E -->|Insufficient evidence| Q
  E -->|Correct and policy allows| U[Record authenticated exact-plan approval]
  U --> R
  R -->|Stale base or evidence| Q
  R -->|Valid| O[Commit authorized release and outbox]
  X --> N[Corrected snapshot or explicit rebase]
  N --> B
```

