# NullShift | Source section 7.2

### 7.2 Data quality, anomaly analytics and infrastructure

| Candidate | Deployment/interfaces/data | Detection/adaptation/explanation | Enforcement, maturity and terms |
|---|---|---|---|
| Monte Carlo Data Observability [A01] [A02] [A03] | Commercial data platform connectors, monitor configuration/API, pipeline integrations | Historical metric models, configurable segments, retraining/exclusions; monitors and evidence of metric anomalies | Circuit breakers provide orchestration primitive; exact gate consistency unknown. No IGA lifecycle impact logic. |
| Anomalo [A04] [A05] | Commercial data warehouse/table monitoring; vendor-described historical and recent row sampling | Unsupervised distribution/classifier approach; examples and affected segments; exact production algorithm/latency undisclosed | External staging and release gate required; no verified full HR gate. |
| Bigeye [A06] [A07] | Commercial data monitoring; metric catalog and data-source integration | Dynamic metric thresholds, trend/seasonality | Alerting rather than transactional IGA admission. |
| Databricks Lakeflow [A08] | Managed lakehouse pipelines; SQL/Python expectations | User-defined deterministic expectations, quality metrics | Warn/drop/fail, quarantine pattern. Paid service; failure boundary is applicable flow/table update. |
| AWS Glue DQ / CloudWatch [A09] [A10] | Managed AWS ETL/metric services; table statistics and numeric metrics | Glue historical statistics and model exclusions; CloudWatch dynamic bands and exclusions | Alert/check outputs; external gate; usage-based commercial pricing, not evaluated. |
| Azure Monitor [A14] | Managed numeric metric alerting | Dynamic bands with training/seasonality requirements | Alerts; no joint HR model/approval. Azure Anomaly Detector is retired. |
| Google BigQuery ML / Knowledge Catalog [A15] [A16] | Managed SQL analytics and rule scans | Explicit statistical/ML model types and anomaly functions | SQL outputs and scans; integration and governance gate external. |
| OpenSearch AD [A17] [A18] | Self-hosted Apache-licensed project or managed AWS; indexed time-series aggregates, API | RCF scores/confidence, historical and real-time detector workflows | Alerting; not approval/quarantine; index retention and deployment cost. |
| Elastic ML [A19] [A20] | Elasticsearch self-managed or hosted; indexed metrics/events | Population and time-series ML, influencers | Commercial feature entitlements need checking. No HR batch gate. |
| Splunk AI/ML Toolkit [A21] [A22] | Splunk Enterprise or Cloud with toolkit, SPL and Python add-on | Grouped density fits, incremental fits, multivariate detection | Commercial platform, custom action not safe gate by default. |
| Datadog [A23] | SaaS metrics and monitors | Basic rolling quantiles, agile/robust seasonal approaches; alert bands | Monitoring; no native sealed identity batch control. |
| GX Core [O01] | Local Python, data sources, expectations and checkpoint actions | Deterministic contracts/ranges, validation results | Apache-2.0 core; actions can signal orchestrator; not native ML/release. |
| Soda Core [O02] | Local Python/CLI/YAML contract tooling, data sources | Deterministic tests and reported failures; Cloud features separate | Current source-available Core under ELv2 (Jan 2026 change); confirm pinned package terms. No native IGA quarantine. [O14] [O15] |
| River [O03] | Local Python streaming ML, incremental records/features | Online detectors and drift primitives; engineer supplies encoding/labels, safe learning admission | BSD-3-Clause; published package 0.27.0, Nov 2026; not a governance platform. |
| PyOD [O04] | Local Python tabular anomaly library, numerical feature matrices | Multiple model families and scores; selected model can be retrained | BSD-2-Clause; active package/release evidence Nov 2026; exact score semantics model/version dependent. |
| Kafka [O05] | Self-hosted broker, partitioned durable logs, records with keys | No detector | Apache-2.0; 4.4.0 dated Oct 2026 in downloads. Ordering per partition; no atomic cross-system mutation guarantee. |
| Flink [O06] [O07] | Self-hosted distributed runtime, state/checkpoints/connectors | User-defined stream/window features and algorithms | Apache-2.0; 2.3.0 release in Jun 2026. Connector compatibility separately versioned. Recovery depends on source and sink semantics. |
| Temporal [O08] [O09] [O10] | Self-hosted durable workflow server and SDK workers, PostgreSQL option | No detector; deterministic workflow replay and activity execution | MIT server; message-driven release decisions possible; custom UI/RBAC/business idempotency required. |
| Camunda 8 [O11] | SaaS/self-managed BPMN runtime, tasks and APIs | No detector; human tasks and workflows | Current compiled self-managed production terms restrict free production use. Not recommended under private no-subscription constraint. |
| Evidently [O12] | Local Python drift/quality library and optional separate platform | Statistical drift/quality tests | OSS repository; exact release/license obligations must be checked at pin. Statistical shift is not a release decision. |
| Elementary [O13] | OSS dbt data reliability integration; warehouse artifacts | Data observability checks; dbt-oriented workflow | Apache-2.0 license source; verify package/warehouse and commercial separation. Not necessary for first architecture. |

