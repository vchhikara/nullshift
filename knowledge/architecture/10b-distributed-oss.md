# NullShift | Source section 10.2

### 10.2 B: Predominantly OSS, self-hosted event platform

**Best for:** multiple HR producers, independent event subscribers, bursty or near-real-time feeds and distributed feature computation. It is a scale-out option, not a requirement for daily snapshots.

```mermaid
flowchart LR
  SRC[HR adapters] --> RAW[(Kafka restricted raw topics)]
  RAW --> FL[Flink keyed state and window features]
  FL --> STORE[(PostgreSQL batch manifest and features)]
  RAW --> HOLD[(Immutable raw batch store)]
  HOLD --> SCORE[Local ML and graph checks]
  STORE --> SCORE
  SCORE --> CTL[Decision service and durable workflow]
  CTL <--> REVIEW[Authorized reviewers]
  CTL --> OUT[(Transactional approved outbox)]
  OUT --> APP[(Kafka approved topic)]
  APP --> BR[IGA delivery adapter]
  BR --> IGA[midPoint stock connector or mock IGA]
  IGA --> ACK[Receipt reconciler]
  ACK --> STORE
```

| Component | Role | Boundary |
|---|---|---|
| Kafka [O05] | Immutable-within-retention raw/approved event logs, partitioned consumers | Raw and approved topics have different ACLs. Raw producers cannot write approved topic; target bridge cannot consume raw topic |
| Flink [O06] [O07] | Deduplication support, counts and keyed/window features, bounded state | A batch cannot be deemed complete merely because a processing-time window elapsed. Require a manifest/explicit upstream watermark. Use stable checkpoint and connector versions |
| PostgreSQL [S03] | Batch state, manifest, review, current approved generation, outbox, effect ledger | Transaction locks/CAS prevent duplicate releases; broker and external sink effects are not a single DB transaction |
| ML library service [O03] [O04] | Frozen feature schema, model version, score and evidence | Score on deterministic feature snapshot; model workers have no publisher authority |
| Temporal [O08] [O09] [O10] | Durable timers, waits, human decision messages, retries | Domain DB is decision source of truth; messages are authenticated at gateway. Temporal replay does not replay IGA effects safely by itself |
| IGA target [D14] [D16] [D18] | Stock-connector midPoint or mock IGA | Existing stock connectors first; avoid private custom midPoint 4.11 connector restriction. No public posting or paid subscription |

**Compatibility evidence:** Flink provides a Kafka connector and checkpointed processing; pin the published connector/runtime compatibility pair [O07]. Temporal documents self-hosted deployment and workflow messaging [O09] [O10]. These documented interfaces support feasibility, not integration certification. Kafka transaction semantics cover Kafka records/offsets in the supported pattern, not arbitrary external IGA side effects. A transactional outbox plus a deduplicating consumer/receipt ledger is necessary. Preserve one sequence per tenant/source; aggregate cohort features across partitions, use a manifest count/hash or explicit seal and deterministic reduction. Do not let a partition independently release a tenant-level batch. Distinguish event-time lateness from incomplete upstream data. Watermarks must not authorize dropping missing source pages.

**Operations:** broker/controller and Flink cluster monitoring, checkpoint recovery and state migration, per-tenant ACL and quotas, DB backup and restore, workflow worker versioning, replication/retention, DLQ runbooks, storage lifecycle and certificate rotation. Complexity **high** due to distributed failure domains. Horizontal computation is feasible, but tenant-wide sealing/release and source/target quotas can remain serial bottlenecks. Measure partition skew and state growth. Scale for measured demand, not assumed enterprise load. Component licenses are generally permissive for Kafka/Flink/Temporal server (Apache-2.0/MIT); verify individual connectors and SDKs. This path is feasible without purchases, not without infrastructure resources.

