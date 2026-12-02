## 9. Open-source ecosystem analysis

### 9.1 Recommended dependency roles

| Layer | Candidate | Rationale | Constraint / verification before adoption |
|---|---|---|---|
| Source contract | JSON Schema [S08], Python validation, GX Core [O01] | Reusable schema, deterministic checks, results | Pin version; allow custom semantic validation rather than forcing all checks into a framework |
| State, control transactions | PostgreSQL | Durable relational state, unique constraints, transactional outbox and explicit locking | Benchmark real storage and isolation behavior; operational backups mandatory |
| Data processing | Python, NumPy, Arrow/Parquet, optional Polars or DuckDB | Columnar local batch processing; avoid row-by-row Python loops for high volume | Verify exact package licenses, memory profile and stable sort/dedup behavior |
| Baselines | SciPy, statsmodels, scikit-learn | Statistical counts, forecasting, encoders, standard baseline algorithms | No algorithm is assumed optimal; validate train/test leakage and rare cohorts |
| Outlier models | PyOD [O04] | Multiple candidate detectors under one interface | Pin individual models and compare raw score directions and stability |
| Online adaptation | River [O03] | Incremental models and change detection | Score before learning; do not feed quarantined events; freeze approved models |
| Data drift | Evidently [O12] | Independent statistical diagnostics | Optional; account for sample size, multiple testing, categorical feature handling |
| Durable orchestration | PostgreSQL worker initially, Temporal if necessary [O08] [O09] [O10] | Recoverable review and decision workflow | Custom authorization and domain state; avoid duplicated authority across DB and workflow |
| Event log | Kafka [O05] | Multiple sources, large sustained bursts, consumer replay | Unnecessary for initial daily-batch workload; explicit partitioning and retention |
| Stream features | Flink [O06] [O07] | Keyed state, windows, checkpoints | Only after demonstrated need; confirm Kafka connector/runtime version compatibility |
| IGA integration | Mock target + midPoint stock connector [D14] [D17] [D18] [D19] | Deterministic reference plus real provisioning simulation | Prefer existing connector path, avoid 4.11 private custom connector restriction; 4.8 LTS evaluate security/support status |
| Review identity and permissions | Existing enterprise IdP or local OIDC provider; e.g., Keycloak candidate | Separate review roles from publisher service | Candidate only; confirm current release, license and deployment security before pinning |
| Policy checks | Small pure functions, optional OPA | Explicit versioned policy decision, explainable rule violations | Avoid arbitrary script execution; OPA candidate not verified as a full identity-risk policy |

### 9.2 Maintenance and lifecycle observations

The reviewed sources establish active release evidence for midPoint 4.11.1 (27 November 2026), Kafka 4.4.0 (22 October 2026), Flink 2.3.0 (25 June 2026), River 0.27.0 (November 2026), and PyOD's November 2026 package/release activity. They are not necessarily the only supported release lines. GX Core checkpoint docs were identified in the 1.25.0 documentation; Temporal, Soda and Evidently have current public repositories/docs, but this study did not independently establish the newest stable patch, CVE inventory or support end date for each. [D17] [D40] [O01] [O02] [O03] [O04] [O05] [O06] [O08] [O12]

**Critical midPoint restriction:** 4.11 official documentation describes a 90-day period for unvalidated custom connectors, after which continued use requires a support subscription or publishing the connector in its catalog. This is incompatible with indefinite private custom connector use under the project constraints. Use a documented existing connector and external adapter, or evaluate supported 4.8 LTS with compatible connector terms. Do not work around enforcement, publish code or purchase subscriptions. The 4.10+ core EUPL license and the runtime connector restriction are separate considerations. The 4.8.14 release is documented as of September 2026; this is release evidence, not a guarantee of ongoing security fixes. [D17] [D18] [D19] [D40] [D44] [D45]

### 9.3 Dependency selection rule

Use the smallest deployable stack that preserves the safety invariant. Add a framework when it removes an identified burden and has a tested failure model. No broker, distributed framework, deep model, hosted service or vendor platform is required merely to demonstrate engineering sophistication. Adopt exact versions only after license, release, transitive dependency and security checks; maintain lockfiles and a software bill of materials (SBOM).

