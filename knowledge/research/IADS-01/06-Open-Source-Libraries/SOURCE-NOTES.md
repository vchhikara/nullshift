# Source notes: Open Source Libraries

Original research notes based on observed abstracts, metadata, repository pages or official documentation, not a claim of full-text peer review. IDs resolve in the [source registry](../15-Source-Registry/SOURCE-REGISTRY.csv).

## L01 — PyOD

PyOD developers · Observed release 2026-11-22 · [3.6.9 observed on PyPI](https://github.com/yzhao062/pyod)

**Evidence:** repo and PyPI. **Relevance:** Broad tabular outlier detection; ECOD, COPOD and other candidates. **Limitations:** Version-specific APIs; no guarantee of calibrated batch-level decisions. **Rights:** BSD-2-Clause repo; dependencies separately review.

## L02 — River

River developers · Observed release 2026-11-13 · [0.27.0 observed on PyPI](https://github.com/online-ml/river)

**Evidence:** repo and PyPI. **Relevance:** Incremental learning, drift detectors and streaming anomaly models. **Limitations:** Score direction and update order differ by detector; gated updates required. **Rights:** BSD-3-Clause license inspected via connector.

## L03 — scikit-learn

scikit-learn developers · Observed version 2026 · [1.9.1 observed docs](https://scikit-learn.org/stable/modules/outlier_detection.html)

**Evidence:** official docs and repo/PyPI. **Relevance:** IsolationForest, LOF, OneClassSVM, EllipticEnvelope; comparative baselines. **Limitations:** Not all support online updates; LOF novelty mode differs from fit scoring. **Rights:** BSD-3-Clause repo; dependencies review.

## L05 — statsmodels

statsmodels developers · Observed release 2026-08-27 · [0.15.0 observed on PyPI](https://github.com/statsmodels/statsmodels)

**Evidence:** repo and PyPI. **Relevance:** Statistical models, seasonal decomposition, time-series baselines. **Limitations:** Sparse counts, holidays and forecasting model assumptions. **Rights:** BSD-3-Clause repo.

## L06 — Pandera

Pandera developers · Living repository · [Version not verified](https://github.com/unionai-oss/pandera)

**Evidence:** repo page. **Relevance:** Dataframe schema and value validation; stage before ML. **Limitations:** Checks cannot infer business truth; type coercion needs care. **Rights:** MIT repo.

## L08 — Great Expectations

GX developers · Observed release 2026-11-12 · [1.25.0 observed on PyPI](https://github.com/fivetran/great_expectations)

**Evidence:** repo and PyPI. **Relevance:** Declarative data expectations and validation results. **Limitations:** Operational integration and schema changes; no adaptive anomaly model by default. **Rights:** Apache-2.0 repo.

## L09 — Keycloak

Keycloak developers · Living repository · [Version not verified](https://github.com/keycloak/keycloak)

**Evidence:** repo page. **Relevance:** IAM, identity federation and authentication; possible sandbox downstream. **Limitations:** Not complete IGA or authoritative HR workflow system. **Rights:** Exact license not rechecked.

## L10 — Temporal

Temporal developers · Living repository · [Version not verified](https://github.com/temporalio/temporal)

**Evidence:** repo page. **Relevance:** Durable orchestration and human review patterns. **Limitations:** Operating complexity; workflow actions need authorization. **Rights:** Exact license not rechecked.

## L11 — MLflow

MLflow developers · Living repository · [Version not verified](https://github.com/mlflow/mlflow)

**Evidence:** repo page. **Relevance:** Experiment tracking and model artifacts; reproducible candidate comparisons. **Limitations:** Not automatically a governance gate, secure artifact retention needed. **Rights:** Exact license not rechecked.

## L12 — Evidently

Evidently developers · Living repository · [Version not verified](https://github.com/evidentlyai/evidently)

**Evidence:** repo page. **Relevance:** Data/model monitoring and shift reports. **Limitations:** Monitor drift does not infer cause or authorize online retraining. **Rights:** Exact license not rechecked.

## L13 — Apache Airflow

Apache Software Foundation · Living repository · [Version not verified](https://github.com/apache/airflow)

**Evidence:** repo page. **Relevance:** Scheduled workflows; batch orchestration candidate. **Limitations:** Task retries and human review require correct semantics. **Rights:** Exact license not rechecked.

## L14 — Apache Kafka

Apache Software Foundation · Living repository · [Version not verified](https://github.com/apache/kafka)

**Evidence:** repo page. **Relevance:** Event log, consumer offsets and partition ordering. **Limitations:** No global ordering or end-to-end exactly-once arbitrary IGA side effects. **Rights:** Exact license not rechecked.

## L15 — Debezium

Debezium developers · Living repository · [Version not verified](https://github.com/debezium/debezium)

**Evidence:** repo page. **Relevance:** CDC connectors and transactional outbox integration. **Limitations:** Source database access and schema/connector limitations. **Rights:** Exact license not rechecked.

## L16 — OpenLineage

OpenLineage developers · Living repository · [Version not verified](https://github.com/OpenLineage/OpenLineage)

**Evidence:** repo page. **Relevance:** Lineage instrumentation and metadata events. **Limitations:** Not a complete immutable audit or approval system. **Rights:** Exact license not rechecked.

## L19 — Anomaly Transformer reference code

Original paper authors · Living repo · [Version not verified](https://github.com/thuml/Anomaly-Transformer)

**Evidence:** repo page. **Relevance:** Reference deep time-series method implementation. **Limitations:** Dependencies, evaluation and license need audit before reuse. **Rights:** License not verified.
