# PLAN.md

Component map of NullShift. Detail (requirement-to-test table, acceptance scope, blockers, enforceability assumptions) is in `docs/plan-detail.md`. Gate: no component below the bootstrap starts before the owner writes `START` (`CONTRIBUTING.md`).

Convention used here: `{#id}` names a component. `needs:` lists components that must exist first. `links:` lists components that interact without a build order. `files:` lists the paths a component owns. `tech:` cites the evidence for a `[x]` item, or the planned technology for an open item. `from:` says where an open task came from. Status: `[x]` means the artifact exists (checked in the tree on 2026-12-03). `[~]` means work is running now. `[ ]` means not done.

## Components

- [x] Record decisions and project controls {#bootstrap}
  links: control-plane, identity-security
  files: CONTRIBUTING.md, Progress.md, README.md, PLAN.md, docs/**, config/**, .gitignore, knowledge/**
  tech: markdown records, git
  - [x] Write agent contract and handoff files
    tech: CONTRIBUTING.md, Progress.md, README.md
  - [x] Write ADRs 0001 to 0009
    tech: docs/adr/0001-batch-first-modular-application.md through docs/adr/0009-pull-and-push-delivery.md
  - [x] Record environment probes and the reviewer review
  - [x] Outline the threat model
    tech: docs/threat-model/outline.md
  - [x] Freeze acceptance scope and requirement-to-test map
    tech: docs/plan-detail.md sections 8 and 9
  - [ ] Get a named external review of the ADRs (optional, owner decides)
    tech: reviewer tool

- [ ] Build the PostgreSQL control plane and state machine {#control-plane}
  needs: bootstrap
  links: ingestion, release-delivery, identity-security
  files: scripts/pg/**, migrations/**, src/nullshift/control/**, tests/sto/**, tests/gov/**, formal/**
  tech: PostgreSQL 18.6 rootless, SQLAlchemy Core, psycopg 3, Alembic, TLA+ with TLC
  - [ ] Script rootless PostgreSQL start, stop and initdb
    tech: apt-get download plus dpkg -x, pg_ctl on 127.0.0.1:54329
  - [ ] Create the uv project with a lockfile and import checks on Python 3.14
    tech: uv, pytest, Ruff, mypy
  - [ ] Write migration 0001 with tenant keys, roles and forced row-level security
    tech: Alembic, FORCE ROW LEVEL SECURITY, composite tenant foreign keys
  - [ ] Test cross-tenant, missing-context and pooled-connection access on real PostgreSQL
    tech: pytest, psycopg-pool
  - [ ] Test approve versus reject races with one winner
    tech: version compare-and-set, domain-then-batch lock order
  - [ ] Write and check the TLA+ release state model, then drive the real database with its traces
    tech: TLC, tla2tools 1.7.4
    from: roadmap

- [ ] Ingest, seal and diff source batches {#ingestion}
  needs: control-plane
  links: release-delivery, twin
  files: src/nullshift/ingest/**, src/nullshift/artifacts/**, services/mock_hr/**, tests/ing/**
  tech: FastAPI, Pydantic, Arrow, Parquet, Polars
  - [ ] Build the mock HR service as its own process with snapshot, delta and faults
    tech: FastAPI, generation-pinned cursors
    from: roadmap
  - [ ] Build the write-once artifact store with fsync, rename and digest checks
    tech: local files behind a replaceable interface
    from: roadmap
  - [ ] Seal batches with a completeness proof and canonical digests
    tech: deterministic canonical serialization
    from: roadmap
  - [ ] Compute the canonical diff against the pinned base
    tech: Polars, Arrow
    from: roadmap
  - [ ] Test crashes around artifact finalize and database commit
    tech: fault injection, orphan inventory
    from: roadmap

- [ ] Release, deliver and reconcile approved batches {#release-delivery}
  needs: control-plane, ingestion
  links: identity-security, review-adapt
  files: src/nullshift/release/**, src/nullshift/delivery/**, services/mock_iga/**, tests/gov/**, tests/safety/**
  tech: PostgreSQL outbox, pull gateway, push publisher, independent mock IGA with its own ledger
  - [ ] Build the release authority with exact-payload approval and the outbox
    tech: one transaction for decision, plan and outbox row (ADR-0004)
    from: roadmap
  - [ ] Build the pull gateway with pinned generations and an activation fence
    tech: signed cursors (ADR-0009)
    from: roadmap
  - [ ] Build the push publisher with operation IDs and the uncertain state
    tech: leases, fencing tokens (ADR-0009)
    from: roadmap
  - [ ] Build the mock IGA with versioned role rules, async effects and an independent ledger
    tech: separate process and storage
    from: roadmap
  - [ ] Pass the mandatory safety matrix with zero unapproved effects and a positive control
    tech: pytest, independent effect oracle, mutation checks
    from: roadmap

- [ ] Secure identities, tenants and the supply chain {#identity-security}
  needs: control-plane
  links: release-delivery, assurance-scale
  files: src/nullshift/auth/**, deploy/oidc/**, tests/sec/**, docs/threat-model/**
  tech: OIDC (Keycloak candidate), RBAC, RLS, detect-secrets, SBOM
  - [ ] Run an OIDC provider on this host and validate tokens in the API
    tech: Keycloak 26.8.2 on Java 25 is unverified
    from: roadmap
  - [ ] Derive the tenant from the token and test forged-tenant requests
    tech: server-side policy
    from: roadmap
  - [ ] Complete the threat model and get an independent review
    tech: docs/threat-model/outline.md is the starting point
    from: roadmap
  - [ ] Lock dependencies, record licenses, scan advisories, build an SBOM
    tech: uv lock, pip-audit or equivalent
    from: roadmap

- [ ] Build the synthetic organization twin and evaluation harness {#twin}
  needs: ingestion
  links: detection
  files: src/nullshift/twin/**, src/nullshift/eval/**, tests/sim/**
  tech: NumPy, Polars, Parquet, seeded generators
  - [ ] Generate a stateful organization with real manager links and calendars
    tech: seeded generator, graph checks
    from: roadmap
  - [ ] Inject persistent and matched legitimate-versus-corrupt scenarios
    tech: truth kept apart from detector input
    from: roadmap
  - [ ] Freeze splits and commit hidden-seed hashes before any test run
    tech: docs/plan-detail.md section 9
    from: roadmap

- [ ] Detect anomalies and explain impact {#detection}
  needs: twin
  links: release-delivery, review-adapt
  files: src/nullshift/detect/**, src/nullshift/impact/**, tests/ml/**
  tech: SciPy, statsmodels, scikit-learn
  - [ ] Build exposure-normalized count and robust baselines plus fixed-threshold comparators
    tech: robust residuals, sparse-cohort pooling
    from: roadmap
  - [ ] Build categorical transition, graph and cumulative detectors
    tech: CUSUM or EWMA, smoothed transitions
    from: roadmap
  - [ ] Build the Isolation Forest challenger
    tech: scikit-learn
    from: roadmap
  - [ ] Calibrate the combined policy and report abstention
    tech: conservative ranks, support counts
    from: roadmap
  - [ ] Build the read-only impact estimator and compare it with mock IGA effects
    tech: versioned role policy
    from: roadmap

- [ ] Review, verify and adapt safely {#review-adapt}
  needs: detection, release-delivery
  links: identity-security
  files: src/nullshift/review/**, src/nullshift/training/**, tests/ops/**
  tech: server-rendered UI (HTMX candidate), isolated training role
  - [ ] Build the reviewer workspace with exact-payload decisions and redaction
    tech: authenticated API plus accessible HTML
    from: roadmap
  - [ ] Gate training on independent verification and a protected anchor
    tech: eligibility table in PostgreSQL
    from: roadmap
  - [ ] Add shadow challenger, promotion and rollback
    tech: versioned model pointer
    from: roadmap

- [ ] Prove scale, recovery and operations {#assurance-scale}
  needs: release-delivery, review-adapt
  links: identity-security
  files: benchmarks/**, deploy/**, runbooks/**, tests/perf/**
  tech: Prometheus metrics, OpenTelemetry, structured JSON logs
  - [ ] Run 1k, 10k and 100k tiers and attempt 1M with a stage profile
    tech: docs/plan-detail.md section 9 scope
    from: roadmap
  - [ ] Test backup, restore and post-restore target reconciliation
    tech: pg_basebackup, backup manifest
    from: roadmap
  - [ ] Add logs, metrics, alerts and runbooks
    tech: bounded labels
    from: roadmap
  - [ ] Validate a real stock IGA connector (blocked: midPoint release and EUPL-1.2 position unconfirmed)
    tech: midPoint candidate, REA and Reverse API Engineer studies
    from: roadmap

## decisions

- 2026-12-03 backfill. The repo has no application code. Only `CONTRIBUTING.md`, `CONTRIBUTING.md`, `Progress.md`, `README.md`, `PLAN.md`, `docs/**`, `config/nullshift.example.toml`, `.gitignore`, `the original project brief` and `knowledge/**` exist. I checked this with `find` and `git ls-files`.
- Only the `{#bootstrap}` items are `[x]`. Each cites the file that exists. All other components are `[ ]` because no source file, migration, test or script for them exists.
- No item is `[~]`. Work waits for the owner's `START`.
- `from: author` marks the M1a tasks that `Progress.md` names as the next unblocked work. `from: roadmap` marks tasks that only planning documents name (`docs/plan-detail.md`, `knowledge/engineering/**`).
- Git history has one commit (`491cdbe`), so it adds no evidence of recent work beyond the bootstrap.
- `knowledge/**` is research evidence. I did not treat its descriptions of prototypes as implementation status.
- The "plan plan convention" section named in the request does not exist in `CONTRIBUTING.md` or `CONTRIBUTING.md`, and a search of `the local tools folder` and `the local tools folder` found no file with that name. I followed the field list in the request (`{#id}`, `needs:`, `links:`, `files:`, `tech:`, `from:`, `## decisions`). The exact syntax may differ from the real convention.
- The old plan moved to `docs/plan-detail.md` with its content unchanged. Detail such as the requirement-to-test map is not component-sized.
- Components are 9. Formal modeling folds into `{#control-plane}`. Observability, performance and recovery fold into `{#assurance-scale}`.
