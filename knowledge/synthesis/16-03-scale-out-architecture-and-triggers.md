### 16.3 Scale-out architecture and triggers

```mermaid
flowchart LR
  S[Many authoritative sources] --> IN[Scoped ingestion adapters]
  IN --> RAW[(Restricted raw partitions and artifacts)]
  IN --> MAN[(Manifest and control ledger)]
  RAW --> W1[Feature worker pool: partitioned compute]
  W1 --> RED[Global batch reduce and completeness check]
  MAN --> RED
  RED --> AS[Assessment and impact workers]
  AS --> AUTH[Single logical release authority per identity domain]
  REVIEW[Scoped review and verification] --> AUTH
  AUTH --> MAN
  MAN --> AP[(Approved outbox / optional approved topic)]
  AP --> PUB[Scoped publisher workers]
  PUB --> IGA[IGA and targets]
  IGA --> REC[Receipt reconciliation workers]
  REC --> MAN
  MAN --> HIST[(Partitioned analytical history)]
  HIST --> ML[Offline training and signed promotion]
  ML --> AS
```

The diagram can use only PostgreSQL and a protected artifact store initially. Optional Kafka holds restricted raw topics and separately authorized approved topics, never shared connector credentials; Flink may produce provisional keyed features, while manifest completeness and authorization remain central. Separate DB control and analytics when query patterns justify it. High availability replicas and failover must preserve fencing, committed approvals, outbox and source/target generation ordering; replication lag on a read replica cannot authorize dispatch. Cross-region deployment requires defined data residency, target latency and consistency semantics; do not choose active-active release authority for shared domains without consensus/coordination and failure tests.

| Introduce | Measurable trigger and proof required |
|---|---|
| Additional feature workers | Repeated queue age or p95 decision SLO breach with CPU-bound independent jobs while DB/I/O has headroom; benchmark increased workers, throughput, memory and tenant fairness. More workers do not fix a serial domain lock. |
| Separate analytical storage / Parquet query engine | Historical scans interfere with transactional latency, retention/index/WAL growth exceeds budget, or expensive offline experiments starve control DB; measure query/I/O isolation and artifact restore/replay. Control authority remains relational. |
| Database partitioning | Hot table/index/WAL growth, vacuum or retention operations violate measured latency/storage goals; partition by tenant/time where query and FK/unique constraints allow; test planning and retention. Sharding only after partition/vertical/worker optimization and well-defined noninteracting tenant domains. |
| Temporal or durable workflow engine | SQL jobs/leases cannot reasonably meet tested long-lived workflow recovery, timers, human wait, versioning and retry complexity (not a label of enterprise maturity); demonstrate failure recovery and simplify ops, preserve DB authority. |
| Kafka | Measured sustained/bursty independent producer/consumer replay requirements exceed DB queue/artifact throughput or multiple consumers require independent durable retention; benchmark end-to-end and ACLs, order/manifest and outbox bridge. Not required by large population alone. |
| Flink | Genuine continuous streams with state/window aggregation and checkpoint recovery exceed batch-worker SLO/resources; prove source/sink semantics and global seal. No inferred atomic external IGA effect from checkpoints. |
| High availability and disaster recovery | Required business availability/RPO/RTO cannot be met with single instance/restart; test replica failover, backup recovery, split-brain fencing and IGA ambiguous effects. HA is mandatory for critical production only according to approved risk/SLA, not initial research. |
| Regional deployment | Verified residency, latency, legal or availability requirements plus independent regional identity domains or justified cross-region consistency; benchmark failover and prevent dual release. |

Do not introduce components on arbitrary employee-count cutoffs. Scale when repeated measurements identify the concrete bottleneck and additional infrastructure improves the target metric without weakening safety or maintainability. Source/IGA quotas and human review can be irreducible bottlenecks even with unlimited compute. Capacity claims must specify full or sparse, row/event width, population, concurrency, hardware, latency endpoint, retained history, target semantics and tested duration.

