# Evidence reconciliation and limitations

This short bridge records material findings from the supplied sources. The indexed original synthesis and evidence are the authority for exact numbers, methods and context; the implementation baseline is an owner-requested design refinement, not a rewriting of source findings.

## What is now available

- Recovered `NullShift-Master-Research-Synthesis.md`: the actual independent master report, split losslessly by original headings under `synthesis/`. It is the principal research interpretation and covers §§1–22. It already selects a batch-first PostgreSQL control plane and isolated compiled columnar processing (§6, §13, §16). This rebuild explicitly makes storage/compute, governance and delivery authority separate and testable; it does not claim the original research ignored those concepts.
- IADS-01 and IADS-02: original archive members preserved under `research/` with source paths, original manifests, hashes, reference code, fixtures, schemas, raw results and logs. Their documentation records what was actually run. Do not treat prototype source as production code or load raw CSVs/logs into model context unless needed. Do not execute archived scripts without reviewing them in a scoped local environment. Original artifacts are not the development source tree.
- IADS-03: retained indexed industry chapters and source registry (root-level topic folders plus INDUSTRY-INDEX.md). Evidence labels distinguish documented scope, vendor claims, inference, unknown and unsupported; exact match not verified does not mean none exists. No live comparative commercial deployment or measured industry benchmark is established.

## Consequential experimental findings

| Observation / recorded result | Meaning for implementation | Evidence route |
|---|---|---|
| Suite A: 3,000 identities, 420 days, 180/120/120 train/calibration/test; 14 fault and 106 nonfault test batches. Volume MAD 7 TP/13 FP; multifeature MAD 7 TP/7 FP; Isolation Forest 5 TP/6 FP. All three missed all seven gradual-corruption days. | Contextual features can help, but neither ranking nor adequate sensitivity/generalization is established. Persistent-state sequential detection and legitimate change evidence mandatory. | synthesis §5.1; IADS-01/12-Benchmarking/SYNTHETIC-RESULTS.md, results/metrics.json and scores |
| Suite B: nine completed main sparse-delta runs (1k/10k/100k, three seeds). Isolation Forest stronger at 1k, robust multifeature stronger at selected larger-population operating points. Ensemble not consistently superior; designation-rate-only FQ rate roughly 27% at 10k and 60% at 100k. | Compare like-for-like with fresh data, do not average incompatible suites or declare one winner. Calibration support, population effects, sparse event transitions and fair baselines matter. | synthesis §5.2–5.3; IADS-02/08-Evaluation-Framework/EXPERIMENT-REPORT.md; reference evidence/aggregate-batch-metrics.csv |
| 1M attempted sparse run timed out at configured 120 s; no result or scores. | Neither proof of capacity nor proof of inability. Profile stages and run actual full snapshot and sparse delta workloads separately. | synthesis §5.4; IADS-02/13-Reference-Implementations/evidence/ATTEMPTED-1M.md |
| Prior SQLite reference reports 14/14 local tests twice and deterministic repeated 1k scores. The prototype uses a simulated local sink and trusted actor arguments. PostgreSQL SQL template not executed; OpenAPI JSON parsed but no full validator or API deployment tested. | Retain as behavioral reference and regression evidence. Require real PostgreSQL role/concurrency/migration tests, authenticated separate services, independent HTTP sink and fault/reconciliation tests. | synthesis §5.5; IADS-02/VALIDATION-REPORT.md; reference gate.py/tests/evidence; control-plane.sql and API contracts |
| Real HR generation guarantees, IGA policies/target idempotency, external integration, independently adjudicated histories/incident prevalence and real reviewer workload remain unknown. | Treat as integration and research dependencies, not solved by ML. Safe local synthetic test scope first. | synthesis §§20–21; industry core/17-open-questions.md |

The master synthesis may include its own reproduced/inspected experiment evidence; refer to its exact §5 text for which calculations were rerun versus retained. The bundle rebuild checks source and archive integrity only. It does not rerun the detector experiments or implement/benchmark/security-test NullShift. Report all new tests independently; do not copy the historical PASS state into the new repository plan.

## Resolution of prior starter deficiencies

- Previous starter indexed only the industry report; master and original research archives are now incorporated. Read the master for decisions and source artifacts for verification, not all documents at every turn.
- Storage/compute separation, cross-store durability, real DB/RLS, process/credential isolation, formal state model, telemetry, recovery and scaling conditions are now explicit engineering requirements (01–03). The master had many of these mechanisms already; the baseline converts them into testable requirements.
- Comprehensive traceability and acceptance cover the audit domains rather than relying on generic "engineering-grade" claims. No invented performance or compliance.
