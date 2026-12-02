# Implementation requirements and traceable acceptance

Owner-requested engineering baseline. IDs are stable for PLAN.md, ADRs, test names and evidence. They specify required capabilities and measurable checks, not completed work. The recovered master synthesis provides the primary technical rationale; use INDEX.md to retrieve its relevant sections. Technologies and algorithms are subject to the bootstrap challenge; capabilities and safety constraints are not. A requirement may be deployment-conditional, but cannot silently disappear: record the applicable scope, reason, evidence and remaining risk.

## Requirement domains

| Domain | Required capabilities |
|---|---|
| [ING (6)](requirements/ing-ingestion-data-model-and-identity-semantics.md) | ingestion, data model and identity semantics |
| [STO (6)](requirements/sto-storage-transactional-and-analytical-architecture.md) | storage, transactional and analytical architecture |
| [GOV (9)](requirements/gov-safety-governance-and-distributed-correctness.md) | safety, governance and distributed correctness |
| [ML (9)](requirements/ml-statistical-modelling-and-evidence.md) | statistical modelling and evidence |
| [OPSML (4)](requirements/opsml-model-lifecycle-adaptation-and-reproducibility.md) | model lifecycle, adaptation and reproducibility |
| [API (4)](requirements/api-software-design-api-and-integration.md) | software design, API and integration |
| [SEC (6)](requirements/sec-application-and-supply-chain-security.md) | application and supply-chain security |
| [SRE (5)](requirements/sre-operability-and-review-experience.md) | operability and review experience |
| [SIM (5)](requirements/sim-synthetic-twin-and-scientific-validation.md) | synthetic twin and scientific validation |
| [PERF (4)](requirements/perf-scale-and-performance-assurance.md) | scale and performance assurance |
| [QA (4)](requirements/qa-validation-release-and-engineering-discipline.md) | validation, release and engineering discipline |

62 stable requirements. Read only the relevant domain files for a task. All applicable IDs must be represented in the local plan and acceptance evidence. Read [validation and release gates](03-validation-and-release-gates.md) for the mandatory test matrix, sequencing and claim levels.
