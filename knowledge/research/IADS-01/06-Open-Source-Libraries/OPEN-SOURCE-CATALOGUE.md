# Software ecosystem catalogue

Observed version means the source page showed that version during research; not a guarantee it is the latest, installed, maintained or compatible. Exact commit/license/dependency audit required before integration. Source-available projects are not automatically open source. Release evidence from official repositories/documentation and PyPI where observed; no package installs or full tests were done for these candidates.

| ID | Candidate | Capability / fit | Observed version and activity | License evidence |
|---|---|---|---|---|
| L01 | PyOD | Tabular detectors incl. ECOD/COPOD, comparative research | PyPI 3.6.9, 2026-11-22 | BSD-2-Clause repo |
| L02 | River | Online ML, HST, drift, incremental pipelines | PyPI 0.27.0, 2026-11-13 | BSD-3-Clause connector license inspected |
| L03 | scikit-learn | Isolation Forest, LOF novelty, one-class SVM, robust covariance | Docs 1.9.1; release chronology not independently resolved | BSD-3-Clause repo |
| L04 | SHAP | Explainability/attributions | PyPI 0.54.1, 2026-10-16 | MIT repo |
| L05 | statsmodels | Statistical models, decomposition, forecasts | PyPI 0.15.0, 2026-08-27 | BSD-3-Clause repo |
| L06 | Pandera | Typed dataframe/schema validations | Repo inspected; version/cadence unverified | MIT repo |
| L07 | SDV | Synthetic tabular/relational data | Repo inspected; version/cadence unverified | Source-available terms may apply; review exact license |
| L08 | Great Expectations | Data expectations, checks and reporting | PyPI 1.25.0, 2026-11-12 | Apache-2.0 repo |
| L09 | Keycloak | IAM identity/auth sandbox, not full IGA | Repo accessible; cadence/version unverified | Recheck pinned license |
| L10 | Temporal | Durable workflow state/approval candidate | Repo accessible; cadence/version unverified | Recheck pinned license |
| L11 | MLflow | Model/experiment tracking and lineage of artifacts | Repo accessible; cadence/version unverified | Recheck pinned license |
| L12 | Evidently | Data/model shift monitoring | Repo accessible; cadence/version unverified | Recheck pinned license |
| L13 | Airflow | Batch scheduling/orchestration | Repo accessible; cadence/version unverified | Recheck pinned license |
| L14 | Kafka | Partitioned durable log/event transport | Repo accessible; cadence/version unverified | Recheck pinned license |
| L15 | Debezium | CDC and outbox routing | Repo accessible; cadence/version unverified | Recheck pinned license |
| L16 | OpenLineage | Dataset/job/run lineage | Docs object model 1.55.0 observed; repo version unverified | Recheck pinned license |
| L19 | Anomaly Transformer | Reference neural detector | Repo accessible; cadence/version unverified | Recheck pinned license |
| D09 | MOA | Streaming/dataset generators | Site accessible; version/cadence unverified | Recheck pinned license |

Corroboration: [PyOD PyPI](https://pypi.org/project/pyod/), [River PyPI](https://pypi.org/project/river/), [scikit-learn PyPI](https://pypi.org/project/scikit-learn/), [SHAP PyPI](https://pypi.org/project/shap/), [statsmodels PyPI](https://pypi.org/project/statsmodels/), [GX PyPI](https://pypi.org/project/great-expectations/). These are corroborating pages, not extra registry records. Maintenance assessment: recent dated releases indicate release activity, not security posture or project health. For all candidates audit pinned tag, commit, release date, changelog, CI, security advisories, dependency SBOM, OS/platform support and license compatibility. Benchmark comparable semantics (score direction, fit/predict, update ordering and missingness); ensure streaming score-before-learning and training gating.

Acquired example: [NAB constant detector](acquired/NAB/null_detector.py) and [MIT license](acquired/NAB/LICENSE.txt), exact Git blobs verified. It is a negative control, not a complete runnable NAB installation and not a suggested algorithm. See acquisition record. No dependency or production stack chosen.
