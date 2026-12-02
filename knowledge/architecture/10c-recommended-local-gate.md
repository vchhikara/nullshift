# NullShift | Source section 10.3

### 10.3 C: Custom gate on mature local components (recommended for independent development)

**Best for:** daily HR imports, controlled private benchmark and early evidence of safety and ML quality without the overhead of running distributed infrastructure.

```mermaid
flowchart TD
  SRC[Mock HR REST and source adapter] --> ST[(PostgreSQL staging and manifests)]
  ST --> DF[Deterministic diff and integrity checks]
  DF --> FE[Batch, cohort, employee and graph features]
  FE --> ML[Frozen statistical and ML detectors]
  ML --> POL[Impact and decision policy]
  POL --> TX[(Decision ledger and transactional outbox)]
  UI[Local review UI] --> TX
  TX --> WK[Publisher with release checks]
  WK --> API[Approved snapshot REST or file adapter]
  API --> TARGET[Mock IGA and optional stock midPoint]
  TARGET --> RE[Reconcile effects]
  RE --> TX
  TR[Validated historical batches] --> TRAIN[Offline model training and challenger evaluation]
  TRAIN --> ML
```

Start with Python API/worker processes, PostgreSQL, NumPy/pandas or Polars, SciPy/statsmodels, scikit-learn and optionally PyOD/River. Use a simple local reviewer UI and SQL-backed leases, deadlines, retry scheduling and outbox. Persist raw canonical JSON or Parquet with integrity manifests, encrypted storage and DB references. Use process-level concurrency and vectorized/chunked feature generation. Optional Temporal moves timers/retries and workflow durability out of custom code if justified. Do not add Kafka/Flink until measured workload or independently deployed producers/consumers necessitate it. A mock IGA must implement a simple *versioned* role policy (e.g., department + designation -> entitlements), manager-dependent rules, asynchronous acknowledgments and injected faults. It is an integration test double, not proof of enterprise IGA fidelity.

**Custom work:** all domain semantics, admission state machine, authorization, source contract, feature engineering, scoring/calibration, evidence, impact, integration and replay. Libraries supply algorithms, not an equivalent product. Complexity **moderate for a bounded prototype; high for production assurance**. The single control plane reduces distributed consistency surface; shared DB can become a bottleneck. Partition immutable history by tenant/time, index identities and event IDs, separate heavy analysis from transactions, retain only necessary features, then benchmark before adding shards or stream layers. No software purchase required; no external network needed after dependency acquisition. Pin dependency hashes and local container digests; use only free local runtime resources.

