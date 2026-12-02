# Implementation roadmap and dependency order

Proposed repository structure for independent implementation (not claiming every module exists):

```text
nullshift/
  pyproject.toml / lockfiles / sbom/
  src/nullshift/{ingestion,canonical,validation,features,models,calibration,impact,policy,review,release,dispatch,reconcile,audit,training}/
  contracts/{openapi,schemas,migrations,events}/
  connectors/{hr,iga,mock}/
  synthetic/{population,org_graph,role_graph,routine,plans,faults,transport,truth}/
  experiments/{configs,runner,metrics,registry}/
  tests/{unit,property,contract,integration,temporal,security,chaos,load}/
  deploy/{local,staging,production,observability}/
  docs/{adr,runbooks,model_cards,threats}/
```

The supplied minimal implementation lives under 13-Reference-Implementations. Keep a single codebase initially with explicit interfaces and separate credentials, not premature microservices.

| Order | Deliverable / dependencies | Acceptance evidence |
|---|---|---|
| 0 | Obtain authorized HR and IGA interface contracts; source revision/completeness semantics; policy simulation and dry-run/reconciliation; approval scope, privacy and SLA | Signed contract with owners; prove interposition or remain advisory |
| 1 | Reproduce local prototype, tests and benchmark; fix observed calibration constraints with fresh evaluation plan | Reproducible logs and checksums; no unsupported claims |
| 2 | Build full synthetic twin incl. graph, dynamic population, policy, transport, matched counterfactuals, persistent corruption | Deterministic seeds, truth separated, invariants/property tests, unseen holdout scenarios |
| 3 | Immutable landing, manifest, canonical diff, schema and graph validator, versioned state | Complete snapshot/delta fixtures, missing page not delete, dedup and replay correctness |
| 4 | SQL authority, role separation, audit, outbox, mock adapter, fault injection | Invalid/stale/rejected no dispatch, CAS and quorum, crash/duplicate/partial/unknown reconciliation, concurrency tests |
| 5 | Feature schema, exposure and temporal baseline, transition and graph/sequence stats, candidate detectors, calibration | Point-in-time parity, ablations, independent evaluation by scenario/cohort, honest uncertainty |
| 6 | Impact simulator and review UI/API, verified change tickets and label workflow | Policy dry-run parity with authorized IGA sandbox, reviewer usability, SoD and tenant isolation tests |
| 7 | Production-quality adapter with capability negotiation, scoped credentials, per-op ledger, rate limit/recovery | Vendor sandbox contract tests (ETag, idempotency, partial failures, readback), no production writes |
| 8 | Signed model registry, monitoring, immutable datasets, retrain/shadow promotion | Version pin, rollback, poisoned feedback stress, drift alerts; no auto-learn from held batches |
| 9 | Authorized real-world shadow historical replay and prospective pilot | Independent verified labels incl. random pass samples, calibrated review workload, critical miss risk and approval |
| 10 | Production deployment with controlled release enablement by tenant | Threat assessment, penetration test, backup restore, incident drill, on-call, SLA, owners sign off |
| 11 | Scale optimization and optional stream architecture | Full snapshot/load/recovery evidence across required population/tenants; actual target quota and cost estimates justify change |

### Development tiers

- **MVP research:** stages 1-2 and partial 3-5, synthetic CLI/mock only. Minimal testable objective: detect multi-feature deviations adaptively and demonstrate immutable hold/release safety in local simulation. Not automatically trusted.
- **Production capable:** stages 0-10 required for any live release. DB/object store, authn/authz, strict gate, real connector and model governance. No direct pathway around gate. Fail-closed with independently verified urgent-revocation path. A shadow-only release is distinct from auto-provisioning.
- **Enterprise-scale reference:** stage 11 only after observed workload and requirements. Horizontal sharding, HA/DR, optional streaming, rate-limited adapters, hardened multi-tenant isolation, release and audit controls unchanged. Illustrative populations are test scenarios, not purchase requirements.

Priorities: correctness and source/target contract first, feature/evaluation second, workflow/security and actual integrations third, scale only once measured. Avoid implementing all algorithms at once. Set milestones by acceptance evidence, not guessed calendar estimates. Open questions: target vendor capabilities, exact data schema/semantics, approved retention and reviewer capacity, real-world labels, critical asset weighting, SLO/RTO/RPO. Change decisions via ADR when evidence changes.
