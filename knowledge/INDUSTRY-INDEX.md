# NullShift | Knowledge index

This folder is the project's supplied research baseline, split from `IADS-03-Industry-Intelligence-and-Solution-Analysis.md` (3 December 2026). Original section numbering, substantive text, tables, proposed targets, qualifications and all source IDs are retained. Repeated same-ID Markdown links are shortened to `[D01]`-style citations; the five source files contain the original canonical URLs and evidence notes. The document is an industry analysis, not the independent master synthesis or a record of implemented software. Treat its findings according to the evidence labels in [evidence scope](core/03-evidence-scope.md).

## Retrieval rules

Read this index first. At bootstrap, read the problem boundary, executive conclusions and final recommendations. Load the smallest relevant set of chapters for each task, following the routes below. Use original section numbers, headings and source IDs when referring to evidence. Do not concatenate the entire folder or load all matrices and references by default. Resolve citation IDs only when needed, e.g. `rg -n '^\[D01\]:' knowledge/sources/` from the repo root. All paths in the table are relative to `knowledge/`. The current working implementation and verified test results are separate from this baseline; update implementation decisions in local ADRs, not by silently rewriting the supplied research.

## Task routing

| Task | Read first | Then, only if needed |
|---|---|---|
| Requirements / safety | [02](core/02-problem-and-safety-boundary.md), [16](core/16-final-recommendations.md) | [03 evidence](core/03-evidence-scope.md), [17 unknowns](core/17-open-questions.md) |
| Initial architecture | [10c local gate](architecture/10c-recommended-local-gate.md), [10d contract](architecture/10d-api-and-release-invariants.md) | [10e trade-offs](architecture/10e-architecture-comparison.md), [09 dependencies](architecture/09-dependencies-and-lifecycle.md), [12 reuse](core/12-build-versus-reuse.md) |
| Ingestion / integration / publishing | [10d](architecture/10d-api-and-release-invariants.md), [15b](architecture/15b-standards-and-interoperability.md) | [10a](architecture/10a-hybrid-iga-gateway.md), [15c](architecture/15c-security-and-privacy.md), [14d tests](validation/14d-fault-injection.md) |
| ML / features / calibration / drift | [11.1](ml/11a-detection-calibration-adaptation.md), [14b evaluation](validation/14b-synthetic-workloads-and-evaluation.md) | [06a precedents](industry/06a-data-observability.md), [06b telemetry](industry/06b-cloud-telemetry-and-fraud.md), [18d research](sources/18d-research.md) |
| Review / impact / quarantine | [02](core/02-problem-and-safety-boundary.md), [10d](architecture/10d-api-and-release-invariants.md), [11.1](ml/11a-detection-calibration-adaptation.md) | [05 IGA controls](industry/05-direct-iga-safeguards.md), [11 replication](industry/11-capability-replication.md), [15c](architecture/15c-security-and-privacy.md) |
| Test or benchmark | [14b](validation/14b-synthetic-workloads-and-evaluation.md), [14c](validation/14c-acceptance-targets.md), [14d](validation/14d-fault-injection.md) | [14a precedents](validation/14a-benchmark-precedents.md), [07c evidence](industry/07c-quantitative-evidence.md) |
| Scale / orchestration | [10c](architecture/10c-recommended-local-gate.md), [10e](architecture/10e-architecture-comparison.md), [14c](validation/14c-acceptance-targets.md) | [10b distributed](architecture/10b-distributed-oss.md), [09](architecture/09-dependencies-and-lifecycle.md) |
| Compare products / replicate capabilities | [05](industry/05-direct-iga-safeguards.md), [11](industry/11-capability-replication.md) | [07a](industry/07a-iga-product-profiles.md), [07b](industry/07b-adjacent-product-profiles.md), relevant [matrix scope](industry/08d-matrix-interpretation.md) and source IDs |
| Licensing / security / versions | [15a](architecture/15a-licensing.md), [15c](architecture/15c-security-and-privacy.md), [09](architecture/09-dependencies-and-lifecycle.md) | Relevant registry entries and current authoritative docs |

## Chapter map

| Original section | File | What to retrieve |
|---|---|---|
| 1 | [01-executive-conclusions](core/01-executive-conclusions.md) | Overall findings, closest industry precedents, recommended private composition, decision implications. |
| 2 | [02-problem-and-safety-boundary](core/02-problem-and-safety-boundary.md) | Authoritative HR input, sealed logical batch, safety requirements, threats, failure scope. |
| Preamble; 3; 18 intro; 18.6 | [03-evidence-scope](core/03-evidence-scope.md) | Original report title/date/status, evidence labels and scope, research and verification limitations. |
| 4 | [04-landscape](industry/04-landscape.md) | IGA versus ITDR, data observability, analytics, workflow; boundary diagram. |
| 5 | [05-direct-iga-safeguards](industry/05-direct-iga-safeguards.md) | Omada, Veza, SailPoint, Entra, Okta, midPoint and other direct IGA mechanisms. |
| 6, 6.1 | [06a-data-observability](industry/06a-data-observability.md) | Monte Carlo, Anomalo, Bigeye, GX, Soda, Databricks; circuit-breaker limits. |
| 6.2–6.4 | [06b-cloud-telemetry-and-fraud](industry/06b-cloud-telemetry-and-fraud.md) | Cloud anomaly services, telemetry, fraud and UEBA analogies; service lifecycle. |
| 7, 7.1 | [07a-iga-product-profiles](industry/07a-iga-product-profiles.md) | Detailed IGA product profiles, version-specific features, interfaces, restrictions. |
| 7.2 | [07b-adjacent-product-profiles](industry/07b-adjacent-product-profiles.md) | Data-quality, anomaly analytics, event and workflow products, deployment and licenses. |
| 7.3 | [07c-quantitative-evidence](industry/07c-quantitative-evidence.md) | Documented quotas, history requirements, absence of comparable measured benchmarks. |
| 8, 8.1 | [08a-matrix-data-and-learning](industry/08a-matrix-data-and-learning.md) | Matrix: ingestion, history, tenant/cohort baselines, adaptive and multivariate ML, drift. |
| 8.2 | [08b-matrix-detection-and-control](industry/08b-matrix-detection-and-control.md) | Matrix: batch/event detection, explanations, impact, block, quarantine, release/reject. |
| 8.3 | [08c-matrix-operations](industry/08c-matrix-operations.md) | Matrix: audit, replay, horizontal scaling, self-host, APIs, customization, open source. |
| 8.4 | [08d-matrix-interpretation](industry/08d-matrix-interpretation.md) | Scope limitations, matrix interpretation and exact-match eligibility result. |
| 9 | [09-dependencies-and-lifecycle](architecture/09-dependencies-and-lifecycle.md) | Candidate dependency roles, midPoint connector restriction, pinning and selection. |
| 10, 10.1 | [10a-hybrid-iga-gateway](architecture/10a-hybrid-iga-gateway.md) | Approach A: existing IGA plus external gate; approved-only pull/push contract. |
| 10.2 | [10b-distributed-oss](architecture/10b-distributed-oss.md) | Approach B: Kafka/Flink/Temporal, state, ordering, replay and isolation trade-offs. |
| 10.3 | [10c-recommended-local-gate](architecture/10c-recommended-local-gate.md) | Approach C: Python/PostgreSQL, workers, model pipeline, mock IGA and scale path. |
| 10.4 | [10d-api-and-release-invariants](architecture/10d-api-and-release-invariants.md) | Proposed API/event fields, sealing, hashes, approval, state machine, outbox and recovery. |
| 10.5 | [10e-architecture-comparison](architecture/10e-architecture-comparison.md) | Trade-offs and selection conditions for the three architectures. |
| 11 | [11-capability-replication](industry/11-capability-replication.md) | Documented industry behaviour to independent implementation and evaluation map. |
| 11.1 | [11a-detection-calibration-adaptation](ml/11a-detection-calibration-adaptation.md) | Counts, rates, categorical transitions, multivariate scoring, calibration, impact, safe adaptation. |
| 12 | [12-build-versus-reuse](core/12-build-versus-reuse.md) | Reuse versus original engineering; dependency-driven build order. |
| 13 | [13-gaps-and-differentiation](core/13-gaps-and-differentiation.md) | Solved, partially solved and difficult capabilities; limits of novelty and superiority claims. |
| 14, 14.1 | [14a-benchmark-precedents](validation/14a-benchmark-precedents.md) | Documented industry reference behaviours versus missing comparable measurement. |
| 14.2 | [14b-synthetic-workloads-and-evaluation](validation/14b-synthetic-workloads-and-evaluation.md) | Synthetic populations, incident families, baseline parity, time splits and load measurements. |
| 14.3 | [14c-acceptance-targets](validation/14c-acceptance-targets.md) | Proposed acceptance targets, false hold burden, statistical uncertainty and illustrative precision. |
| 14.4 | [14d-fault-injection](validation/14d-fault-injection.md) | Required fail-closed, concurrency, retry, stale decision, poisoning and ambiguous delivery tests. |
| 15, 15.1 | [15a-licensing](architecture/15a-licensing.md) | Private-use license constraints, EUPL, ELv2, component and connector terms. |
| 15.2 | [15b-standards-and-interoperability](architecture/15b-standards-and-interoperability.md) | SCIM, REST, completeness, versions, hashes, replay; external transaction limitations. |
| 15.3 | [15c-security-and-privacy](architecture/15c-security-and-privacy.md) | PII, least privilege, authorization, bypass prevention, audit, emergency revocation. |
| 16 | [16-final-recommendations](core/16-final-recommendations.md) | Recommended architecture, reuse, sequencing, validation and no-spend constraints. |
| 17 | [17-open-questions](core/17-open-questions.md) | Unresolved decisions, evidence needed, source/target contracts, real-world validation gaps. |
| 18.1 | [18a-identity-governance](sources/18a-identity-governance.md) | D-series identity vendor references, versions and limitations. |
| 18.2 | [18b-adjacent-technologies](sources/18b-adjacent-technologies.md) | A-series adjacent technology and lifecycle references. |
| 18.3 | [18c-open-source](sources/18c-open-source.md) | O-series source and package references, licenses, release evidence. |
| 18.4 | [18d-research](sources/18d-research.md) | R-series original research and statistical foundations. |
| 18.5 | [18e-standards](sources/18e-standards.md) | S-series standards and infrastructure references. |

## Source ID lookup

- `Dxx` → [identity governance](sources/18a-identity-governance.md)
- `Axx` → [adjacent technologies](sources/18b-adjacent-technologies.md)
- `Oxx` → [open-source components](sources/18c-open-source.md)
- `Rxx` → [research foundations](sources/18d-research.md)
- `Sxx` → [standards and infrastructure](sources/18e-standards.md)

All five source files preserve the source report's registry rows and reference definitions. Evidence labels describe documented scope, not independent runtime validation. Version/lifecycle claims are dated; verify before selecting or pinning a dependency.
