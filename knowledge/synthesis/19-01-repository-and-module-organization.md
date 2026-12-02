## 19. Implementation Blueprint

### 19.1 Repository and module organization

```text
nullshift/
  pyproject.toml                  # direct deps, tooling and build
  lock/                           # pinned/hash-verified environment and SBOM inputs
  src/nullshift/
    domain/                       # typed identity, batch, lineage, state and policy
    contracts/                    # schemas, source/target interfaces and canonicalization
    ingest/                       # REST pull, pages, manifests, staging and seal
    state/                        # snapshot projections, canonical diff, graph validation
    features/                     # causal exposure, counts, transitions, cohorts, temporal
    detectors/                    # count, robust, categorical, sequential, IF challengers
    calibration/                  # references, ranks, support and joint policy evaluation
    impact/                       # versioned policy effect set, dry-run and uncertainty
    decision/                     # explicit proposal rules and evidence
    review/                       # scoped review/quorum, independent verification
    authority/                    # exact binding, state machine, ordering and release
    delivery/                     # approved endpoint/outbox, leases, adapters and receipts
    reconciliation/               # readback, uncertainty, correction and compensation
    learning/                     # eligibility, dataset builder, fit/shadow/promote/rollback
    storage/                      # DB repositories, immutable artifact store and audit
    security/                     # authenticated principal, scopes, service policy
    api/                          # FastAPI routes, problem details, versions
    workers/                      # ingest/assess/publish/reconcile/learning processes
    observability/                # structured logs, metrics and tracing
    ui/                           # accessible reviewer and evidence screens
  simulator/
    organization/                 # stateful truth and normal business behavior
    source/                       # observed state, faults, REST/generations
    iga/                          # independent mock policy/application/targets
    scenarios/                    # public development cases and matched worlds
    truth/                        # evaluator-only labels and effect oracle
  experiments/                    # reproducible protocol, development CLI, metrics
  migrations/                     # versioned PostgreSQL schema and roles
  tests/
    unit/                         # math, parsing, domain invariants
    property/                     # state/lineage/canonicalization and fault sequences
    integration/                  # PostgreSQL, real HTTP, scoped auth, mock IGA
    security/                     # isolation, bypass, privilege and malicious input
    recovery/                     # crash, retry, partial and backup/restore
    performance/                  # sparse/full/concurrent benchmark definitions
    regression/                   # original suite A/B fixtures and expected results
  deploy/                         # local rootless containers, env templates, role config
  docs/                           # ADRs, source contracts, threat model, runbooks, eval plan
```

Keep truth/hidden evaluation artifacts outside the scoring/development credential boundary; the repository layout is conceptual, not permission enforcement. Separate hidden test package or independent evaluator environment; no hidden labels in deployable images. Module dependencies point toward pure domain/contracts; `ingest` and `state` produce immutable artifacts, `features` and `detectors` depend on pinned read-only domain/history, `impact` depends on read-only policies/target context, `decision` combines evidence, `authority` depends on repositories and verified policy/review interfaces, `delivery` only on authorized-release view and target contract, `learning` on verified labels/history but not publisher. Do not let model inference import delivery credentials or database superuser access. Ports/adapters isolate actual HR and IGA implementations from domain logic; use dependency injection for synthetic/fault tests.

