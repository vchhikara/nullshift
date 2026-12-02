# NullShift: master engineering blueprint

## Scope and guarantees

Build an upstream integrity and safety gate for HR-to-IGA changes, not an HR truth oracle or entitlement engine. The enforceable safety property is that no unauthorized candidate mutation can reach the downstream adapter, conditional on complete interposition and validated connector semantics. No guarantee that all upstream faults are identifiable. Objectives: detect distribution and relationship anomalies, quarantine/approve with accountability, reconcile actual effects, and learn only from independently verified outcomes. Operational security and correctness dominate a small improvement in ML ranking.

## System boundaries

- **Source boundary:** REST poller or signed delivery; verify origin and immutable snapshot/manifest, expected page count/cursor, schema version, times, identity/source ownership. Store raw bytes in encrypted object store and metadata in SQL; never treat network failure as zero changes.
- **Staging:** canonical typed delta against a pinned reconciled state. Distinguish absent/null/delete. Validate reference graph and schema; generate explainable features on immutable batch. Split work by tenant/cohort but compute complete-batch summaries and cross-chunk constraints before sealing.
- **Assessment:** deterministic invariants + statistical detector bank + impact simulator. Outputs pinned model and calibration, support, signed hashes and explanations. No ability to provision. Use separate verified contextual evidence (change tickets and HR audit records); do not silently suppress anomalies because they appear plausible.
- **Authority:** policy evaluates mandatory hard checks, model reliability, adaptive score, business impact, reviewer quorum, sequence, current policy and source/target state. Holds and invalids cannot dispatch. All decisions recorded. Uncertain source or target state blocks affected dependency domain.
- **Delivery:** transactionally write release authorization and outbox. Adapter consumes with stable per-operation keys, expected target versions, retries only when safe, and records target receipts. Real external APIs may not be atomic; reconcile partial/uncertain effects. Do not claim that authorization = application. No automatic inverse access mutation without validation.
- **Learning:** raw, applied, rejected and verified-normal histories separate. Temporal point-in-time features and labels; offline retrain on eligible evidence, shadow candidate, champion approval, pinned versions, rollback. Reviewer acceptance alone is not a truth label.

## Recommended tiers

| Stage | Components | Go/no-go |
|---|---|---|
| Research MVP | Python/NumPy/scikit-learn, SQLite mock gate, seeded event twin, CLI; no live adapter | reproduce tests, compare held-out baselines, document non-identifiability |
| Production capable | PostgreSQL, immutable encrypted object storage, API/poller + isolated workers, approved IGA adapter, IdP/RBAC, versioned model registry, metrics and audit, staging/shadow | validated connector, fault-injection, recovery, human review and authorized real-world validation; signed approval |
| Enterprise reference | Per-tenant shards/workers and queue only as measured; batch/stream hybrid if required, regional isolation and HA, DR, policy-aware impact service, durable outbox/ledger | load+security+DR tests against representative workload and target quotas; isolation and governance evidence |

## Detailed work products

- [Expert discovery](01-Expert-Research/EXPERT-PRACTICE-DISCOVERY.md); [formal problem](02-Problem-Formalisation/FORMAL-PROBLEM.md); [alternatives](03-Architecture-Alternatives/ARCHITECTURE-ALTERNATIVES.md); [ADRs](ARCHITECTURE-DECISION-RECORDS.md).
- [Recommended topology](04-Recommended-Architecture/RECOMMENDED-ARCHITECTURE.md); [data engineering](06-Data-Engineering/DATA-ENGINEERING.md); [ML design](05-Machine-Learning-Design/ML-SYSTEM-DESIGN.md); [algorithm report](05-Machine-Learning-Design/ALGORITHM-SELECTION-REPORT.md); [explanations](10-Explainability/EXPLAINABILITY.md).
- [Safety state machine](09-Identity-Governance/QUARANTINE-STATE-MACHINE.md); [threats](11-Security-and-Reliability/THREAT-MODEL.md); [failure mode analysis](11-Security-and-Reliability/FAILURE-MODE-ANALYSIS.md); [runbooks](11-Security-and-Reliability/RUNBOOKS.md).
- [Twin](07-Synthetic-Digital-Twin/SYNTHETIC-DATA-SPECIFICATION.md); [protocol](08-Evaluation-Framework/BENCHMARK-PROTOCOL.md); [measured evidence](08-Evaluation-Framework/EXPERIMENT-REPORT.md); [implementation](13-Reference-Implementations/README.md).
- [Technology](12-Technology-Selection/TECHNOLOGY-SELECTION.md); [API/schema](14-API-and-Data-Contracts/CONTRACTS.md); [roadmap](15-Implementation-Roadmap/IMPLEMENTATION-ROADMAP.md); [readiness](15-Implementation-Roadmap/PRODUCTION-READINESS-CHECKLIST.md); editable Mermaid diagrams in 16-Diagrams.

## Critical open decisions

Actual HR delivery semantics (snapshot/delta, revision, source completeness); whether IGA has a true staging/import mode; downstream policy simulation and idempotent operation capability; data jurisdiction and retention; verified training history; time-critical revocation path; reviewer quorum and capacity; performance SLOs. These are integration prerequisites, not reasons to substitute fabricated assumptions. All policies and budgets shown are illustrative until tenant governance approves them.
