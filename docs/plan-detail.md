# Plan detail (requirement-to-test map, acceptance scope, blockers)

The component map is `PLAN.md`. This file keeps the detail that the map links to.

Status of every item below is "not started" unless a verified result is listed. Nothing here is a measured result. Evidence levels follow `knowledge/engineering/03-validation-and-release-gates.md`.

## 1. Mandatory, conditional and optional scope

| Class | Items |
|---|---|
| Mandatory | All 62 requirement IDs. Safety invariant. Real PostgreSQL. Independent mock HR and mock IGA processes. Formal state model. Real OIDC for integrated acceptance. |
| Conditional | OCI packaging (needs rootless runtime, absent). Real stock IGA test (needs supported release, license position, isolation). HA claims (need failover tests). 1M-row tier (needs host capacity, measure or record as blocked). |
| Optional, deferred | Kafka/Flink, Temporal, ClickHouse, Kubernetes, sharding, MLflow, feature store, GPU/deep models, multi-region, Go/Rust. Each needs an ADR with a measured trigger. |

## 2. Selected architecture and ADRs (all Proposed, not reviewed by an external reviewer)

`docs/adr/0001` batch-first modular app. `0002` PostgreSQL 18. `0003` storage planes. `0004` state machine and TLA+. `0005` OIDC and tenant isolation. `0006` detector bank. `0007` mock targets, real IGA conditional. `0008` Python 3.14 and uv, no container runtime.

`0009` pull and push delivery. `0010` seal, canonical form and digests.

Open ADRs to write in M1: urgent revocation path; artifact-store layout; canonical serialization and digest algorithm; migration and role layout.

## 3. Milestones (dependency order)

| ID | Milestone | Depends on | Done when |
|---|---|---|---|
| M0 | Bootstrap | none | Control files, ADRs, probes, one external review applied, readiness report. DONE. |
| M1a | First executable slice: rootless PostgreSQL + control schema | START | DONE 2026-12-03. See `Progress.md` for commands and results. |
| M1b | Artifact store, canonical diff, digests, mock HR, ingestion and seal | M1a | ING-01..06, STO-02 tests pass on real services. |
| M1c | Release authority, outbox, publisher, mock IGA, effect ledger (DONE 2026-12-03 except auth, which moves to identity-security) | M1b | GOV-01..09, SEC-02 pass. Mandatory safety matrix passes with zero unapproved effects. Positive control publishes. Mutation tests fail broken checks. |
| M2 | Synthetic digital twin | M1c | SIM-01..03 pass. Generator validated. Truth separate from detector input. |
| M3 | Detection, evidence, impact | M2 | ML-01..09, SIM-04..05 on fresh held-out data. |
| M4 | Review UI, eligibility, safe adaptation | M3 | OPSML-01..04, SRE-04. |
| M5 | Hardening, scale, ops | M4 | PERF-01..04, SEC-01/03/05, SRE-01..03/05, QA-03. Real IGA test or recorded blocker. |

Automatic release stays disabled until the M1c safety matrix passes.

## 4. First executable milestone: M1a (starts only after START)

Goal: a real, rootless PostgreSQL control plane with roles, RLS and a CAS state machine, proven by tests.

Tasks:
0. Write the open ADRs from section 2 that M1a needs (role layout, migrations).
1. `scripts/` to fetch and unpack PostgreSQL 18.x without root, initialize, start and stop. Refuse to run as root. Pin the package version and record its SHA-256.
2. `uv` project with a lockfile. Install and import-check the stack on Python 3.14. Record versions and licenses. Run a vulnerability scan.
3. Alembic migration 0001: tenant, source, identity-domain, batch (state, version), manifest, decision, release plan, outbox, lease, effect receipt, audit (append-only by privilege). Composite tenant keys. `FORCE ROW LEVEL SECURITY`.
4. Roles: migration owner, ingestion, assessment, release, publisher, reconciler, backup. No runtime role owns tables or has BYPASSRLS.
5. Tests (pytest, real PostgreSQL): cross-tenant read through direct SQL, missing tenant context, pooled-connection reuse, cross-tenant FK denial, audit update/delete denied, concurrent approve versus reject (one winner), stale version rejected.
6. TLA+ spec of the release state machine, checked with TLC (jar already verified present). Record bounds and assumptions.
7. Update `Progress.md`. Commit locally.

Acceptance: all M1a tests pass on a clean checkout with the documented commands. Mutation check: remove `FORCE ROW LEVEL SECURITY` and the CAS predicate, and show the matching tests fail.

## 5. Architecture studies (tool use)

| Target | Why | Tool | Scope |
|---|---|---|---|
| PostgreSQL behavior | RLS, locks, SSI | Official docs (official documentation) and local tests | Done in part (bootstrap probes) |
| Mock HR and mock IGA contracts | Check our own HTTP contracts match the spec | Amended 2026-12-03: our own contract tests over real HTTP replace a tool run (`docs/evidence/m1b-tool-use.md`) | M1b/M1c |
| midPoint REST and connector behavior | Real IGA path | REA on the open-source artifacts, rae against a local instance, after license and release check | M5, conditional |
| Keycloak token and realm behavior | OIDC integration | rae against a local instance, REA for the distribution if needed | M1c |

If a tool does not apply, write the reason in `docs/evidence/`.

## 6. Experiments and benchmarks (planned, none run)

- Workload tiers: 1k, 10k, 100k, attempt 1M full snapshot rows. Sparse deltas separately. Concurrent tenants. Record hardware, versions, cache state, p50/p95/p99, RSS, CPU, I/O, WAL, locks, queue depth, failures.
- Host limit: 12 CPUs, 15 GiB RAM. The proposed 1M target assumes 8 cores and 32 GiB. Record measured or blocked.
- Statistical evaluation: freeze chronological splits and criteria first. Matched hold budgets. Fresh held-out seeds. Report counts, PR-AUC/AP, severe recall, false holds, abstention, delay, calibration and intervals.
- Database comparison with MySQL: only if a requirement-level reason appears. Same durability and hardware.

## 7. Blockers and risks

| ID | Item | State |
|---|---|---|
| B3 | `reverse-api-engineer` install crashes | Workaround: disposable venv with `rich<15`. Owner may repair with `uv tool install --reinstall reverse-api-engineer --with "rich<15"`. |
| B4 | No container runtime, no root | OCI deployment conditional. |
| B5 | midPoint license (EUPL-1.2) and release | Real IGA test blocked until confirmed. |
| B6 | Keycloak on Java 25 | Unverified. |
| R1 | Host RAM for 1M tier | Unknown until measured. |

## 8. Requirement-to-test map

Update 2026-12-05: the finish phase added tests for 49 gap items. The per-item test names and final statuses are in `docs/plan-detail.md` (table) and `docs/review/gap-register-2026-12-05.md`. The rows below were not rewritten one by one. Where a row and the finish-plan table differ, the finish-plan table is newer.

Planned test locations use the pattern `tests/<domain>/`. "partial" names the tests that exist and passed on 2026-12-03. Rows marked "not started" have no test yet.

| ID | Milestone | Planned test location | Status |
|---|---|---|---|
| API-01 | M1 | tests/api/ | measured: tests/sre/test_api_contract.py (golden OpenAPI contract in docs/api/openapi.json, every route has an auth rule), tests/sre/test_review_negative.py (60 tests: bad input gives 4xx and never 500). Review API only. No ingest or connector API exists to test |
| API-02 | M1 | tests/api/ | measured: tests/qa/test_boundaries.py (huge page, deep JSON, huge numbers, NUL byte, non-UTF-8 form, body limit) after six defects of this kind were found and fixed (docs/evidence/production-readiness.md) |
| API-03 | M1 | tests/api/ | not done: connector capability declarations are not built. Reason: no real connector exists, only the mock HR and mock IGA |
| API-04 | M1 | tests/api/| partial: tests/safety (bad credential, other credentials cannot import, HMAC receipts, signed cursors, expiry). Not done: rate limits, payload size limits on the gateway and mock |
| GOV-01 | M1 | tests/gov/| partial: tests/gov/test_kernel.py, test_model_conformance.py, test_delivery_schema.py. TLA+ with delivery, leases, crash, uncertain (10980 states, bound: 3 batches, 2 workers, tokens up to 3): no error, 4 bug variants detected. The conformance test still uses a hand-written model |
| GOV-02 | M1 | tests/gov/ | partial: tests/gov/test_kernel.py (digest, version) |
| GOV-03 | M1 | tests/gov/| partial: tests/safety/test_push_delivery.py, test_pull_gateway.py (crash around dispatch, direct bypass, raw publisher access, independent ledger oracle). Not done: real malicious-source test beyond the mock |
| GOV-04 | M1 | tests/gov/| partial: tests/safety/test_push_delivery.py (lease, stale token, one holder per domain, bounded retry with jitter, backpressure, tenant rotation). Not done: dead-letter queue, soak under process kill, two simultaneous conflicting domains at scale |
| GOV-05 | M1 | tests/gov/| partial: tests/gov/test_kernel.py, tests/safety (reject then dependent, dependent waits while uncertain). Not done: rebase of a dependent delta |
| GOV-06 | M1 | tests/gov/ | not done: there is no rule for a high-impact batch with a low anomaly score, and the assess step passes an empty plan list. Owner decision needed (docs/evidence/production-readiness.md) |
| GOV-07 | M1 | tests/sec/test_authz_release.py | partial: tests/sec/test_authz_release.py. Covers separate reviewer and approver, self-approval, stale recommendation, wrong scope and wrong tenant denied (real PostgreSQL). Quorum policy and emergency revocation not built |
| GOV-08 | M1 | tests/gov/| partial: tests/safety/test_push_delivery.py (lost ack, 202, partial, duplicate, non-idempotent, authenticated receipt and readback). Not done: compensation and capability declarations |
| GOV-09 | M1 | tests/gov/| partial: services/mock_iga (own process, own SQLite ledger, oracle credential), tests/safety. Stock connector test BLOCKED (B5) |
| ING-01 | M1 | tests/ing/ | partial: tests/ing/test_mock_hr.py, test_seal.py (missing, duplicate, inconsistent, reorder, malformed null/tombstone, wrong generation). Unlisted: source authentication of sequence beyond pinned generation |
| ING-02 | M1 | tests/ing/ | partial: tests/ing/test_seal.py, test_mock_hr.py (idempotent retry, conflicting part, tamper, oversize). Decompression bomb: compressed parts are refused, no bomb test |
| ING-03 | M1 | tests/ing/ | partial: tests/ing/test_diff_integrity.py, test_seal.py (absent/null/delete/inactive). Not done: mapping and schema evolution, ID reuse and merge/split |
| ING-04 | M1 | tests/ing/ | partial: tests/ing/test_seal.py. Manifest records as_of and ingest time, base and predecessor checks tested. Not done: late-correction replay test |
| ING-05 | M1 | tests/ing/ | partial: tests/ing/test_diff_integrity.py, test_seal.py (graph, enum, held and unapprovable) |
| ING-06 | M1 | tests/ing/ | tests/ing/test_mock_hr.py (real HTTP, separate process) |
| ML-01 | M3 | tests/ml/ | partial: tests/ml/test_detect.py, test_impact.py, docs/evidence/detect/README.md |
| ML-02 | M3 | tests/ml/ | partial: tests/ml/test_detect.py, test_impact.py, docs/evidence/detect/README.md |
| ML-03 | M3 | tests/ml/ | partial: tests/ml/test_detect.py, test_impact.py, docs/evidence/detect/README.md |
| ML-04 | M3 | tests/ml/ | partial: tests/ml/test_detect.py, test_impact.py, docs/evidence/detect/README.md |
| ML-05 | M3 | tests/ml/ | partial: tests/ml/test_detect.py, test_impact.py, docs/evidence/detect/README.md |
| ML-06 | M3 | tests/ml/ | partial: tests/ml/test_detect.py, test_impact.py, docs/evidence/detect/README.md |
| ML-07 | M3 | tests/ml/ | partial: tests/ml/test_detect.py, test_impact.py, docs/evidence/detect/README.md |
| ML-08 | M3 | tests/ml/ | partial: tests/ml/test_detect.py, test_impact.py, docs/evidence/detect/README.md |
| ML-09 | M3 | tests/ml/ | partial: tests/ml/test_detect.py, test_impact.py, docs/evidence/detect/README.md |
| OPSML-01 | M4 | tests/opsml/ | partial: tests/opsml/test_artifact.py (12: JSON pin of seed, trees, calibration, thresholds, versions, detector hash; refit; tamper). Parity is against a direct fit, not the pooled 5-seed report |
| OPSML-02 | M4 | tests/opsml/ | partial: tests/opsml/test_eligibility.py (37 on real PostgreSQL). Not done: no code produces labels from real review flow beyond the wrapper, no sampling job |
| OPSML-03 | M4 | tests/opsml/ | partial: tests/opsml/test_adaptation.py, test_lifecycle.py (drift, contamination, bounded adaptation, rollback, freeze). Fixture faults all lie in one 55-day window of one seed. No producer wires a real shadow run to the gate |
| OPSML-04 | M4 | tests/opsml/ | partial: tests/opsml/test_lifecycle.py (tamper, forged artifact, failed and slow training leave the pointer, approve during training). Memory limit fails at import. No CPU or I/O quota |
| PERF-01 | M5 | tests/perf/ | partial: benchmarks/run_tier.py, docs/evidence/perf/README.md. 1k, 10k, 100k and 1M full snapshots, two cycles each, stage split. 1M finished `ok` in 2,015 s with peak RSS sum 3.6 GiB under EXTENDED limits (owner decision 2026-12-04: 8 GiB RSS, 1 GiB MemAvailable, no time limit, 30-min stall check), so it is labeled an extended-limit run (section 9 sets 10 GiB and 60 min and the owner replaced those limits for it). Ledger equals the diff. 1k and 10k repeated 3 times (median and range, no p95). Pause, resume and checkpoints tested at 1k and 10k (tests/perf/test_tier_resume.py), not exercised at 1M. Sparse deltas ran at 10k and 100k (`--delta`, ledger equals the diff). Not run: 3 concurrent tenants (no multi-tenant mode in the script yet) |
| PERF-02 | M5 | tests/perf/ | not done: no NullShift bottleneck found up to 1M (seal 8.5 s, assess 11.8 s at 1M, cycle A). The long stage is the mock IGA publish (32 min at 1M). No code was optimized, so no before/after exists. Frozen detector files untouched |
| PERF-03 | M5 | tests/perf/ | partial: tests/safety/test_lease_renewal.py (4) and migration 0008 fix the lease that expired during a long delivery, 100k run confirmed after the fix (docs/evidence/perf/tier-100000-after-lease-renewal.json), benchmarks/http_load.py (50 and 300 clients, only 200 and 503 answers, the http-load-2026-12-04 file in docs/evidence/perf/). Not done: soak run, concurrent ingest with delivery and review |
. 2026-12-04: the 1M run (cycle A publish took 32 min) kept the lease valid through the whole send with the migration 0008 heartbeat: 1 confirmed, 0 refused, 0 uncertain (tier-1000000.json) |
| PERF-04 | M5 | tests/perf/ | partial: docs/evidence/perf/README.md. At 1M no scaling trigger fired for NullShift (benchmark CPU 2.5 s in publish, PostgreSQL 0.4 s, no lock wait, peak RSS sum 3.6 GiB). No ADR for added infrastructure. Concurrency and a real target stay open |
| QA-01 | M1 | tests/qa/ | partial: tests/ (PostgreSQL, race, model-based so far) |
| QA-02 | M1 | tests/qa/ | partial: scripts/mutation_check.py (81 of 81 detected on 2026-12-04, with a control run and preflight), scripts/mutation_check_rust.py (15 of 15 detected). A finite set of mutations does not prove that every fault is caught |
| QA-03 | M5 | tests/qa/ | partial: ruff, mypy and pytest run on each change, uv.lock checked in M1d, pip-audit and SBOM in docs/evidence/supply/. Not done: clean-state repeat and a single CI-equivalent script for the repo |
| QA-04 | M1 | tests/qa/ | measured: tests/qa/test_traceability.py checks this map (62 IDs, files exist, no fake status) |
| SEC-01 | M5 | docs/threat-model/threat-model.md | draft v1 written in docs/threat-model/threat-model.md. Named independent review open |
| SEC-02 | M1 | tests/sec/| partial: tests/sto/test_isolation.py, tests/gov/test_delivery_schema.py (roles, function rights), tests/safety (gateway and cross-tenant). Real login: tests/sec/test_keycloak.py (Keycloak 26.8.2, 3 tests), tests/sec/test_tokens.py |
| SEC-03 | M5 | tests/sec/ | partial: detect-secrets over tracked files (4 files flagged, all false positives: config paths, SHA-256 fingerprints, fake token strings in tests/sre/test_obs.py), tests/sre/test_obs.py (log redaction by key and by secret pattern, exception logs the type only; free-text `msg` is scrubbed for secrets only, so callers must keep row values out of it), listeners bind 127.0.0.1 (scripts/pg/pg.sh, mock services). Not done: retention and erasure policy, TLS, cross-role artifact permission test |
| SEC-04 | M1 | tests/sec/ | measured: tests/sre/test_review_negative.py and tests/qa/test_boundaries.py (CSRF, role, scope, malformed input), tests/sec/test_realm_plan.py (production realm plan). Not done: a scan with an outside fuzzer |
| SEC-05 | M5 | docs/evidence/supply/ | partial: docs/evidence/supply/. Lock check, pip-audit (no known flaws), SBOM, licenses. No container scan (no containers). Rerun before release |
| SEC-06 | M1 | tests/sec/ | partial: tests/sto/test_isolation.py (append-only) |
| SIM-01 | M2 | tests/sim/ | partial: tests/sim/test_twin.py (graph invariants each day, headcount change, calendar, persistence, determinism). Not done: dynamic role/entitlement targets, 10k and 100k tiers run |
| SIM-02 | M2 | tests/sim/ | partial: tests/sim/test_twin.py. 8 families, 5 legit kinds, matched pairs by shared function, truth apart, mock HR integrity faults (test_twin.py, test_twin_e2e.py). Not done: concurrency/partial target delivery family, no legitimate twin for mass status, graph corruption and acquisition |
| SIM-03 | M2 | tests/sim/ | partial: splits, dev seeds 1001-1005, 7 hidden configs plus a second draw of 14 (2026-12-03, fingerprints appended to the same file; variants A and B are parameter variants, 10k held out) fingerprinted in docs/evidence/freeze/, guard refuses unfrozen seeds, generator hash test. Same author draws and evaluates: no blinding |
| SIM-04 | M3 | tests/sim/ | partial: docs/evidence/detect/ (test split run after detector freeze, 3 hidden groups once, then the 14-config second draw run once more: 754 normal days, 1039 fault days; complete policy at 1 %: 4 of 754 false holds, 696 of 1039 fault days held; day-level 95 % recall NOT met) |
| SIM-05 | M3 | tests/sim/ | partial: Clopper-Pearson and blocked bootstrap in scripts/eval_detect.py. Sample targets met by the second draw: 754 normal days (target 500), 100 correlated_org episodes (target 25). Integrity recall measured on mock faults: 112 of 112 stopped (CP lower 96.8 %), tests/sim/test_integrity_measured.py, limited to the 5 mock fault kinds. Older episode counts were undercounted by an evaluator key bug (see detect README). Same author drew and evaluated |
| SRE-01 | M1 | tests/sre/ | partial: src/nullshift/obs/ (JSON logs, trace id, redaction, bounded labels), tests/sre/test_obs.py. Not done: logging calls inside the pipeline stages, so no full lifecycle trace through target receipt, no saturation metrics |
| SRE-02 | M5 | tests/sre/ | partial: obs/metrics.py business gauges (held age, unreconciled, uncertain, freshness, stale assessment), deploy/alerts.yml (5 rules), tests/sre/test_alerts.py (aged source, old held batch, stuck reconciliation and stale assessment cross thresholds on real rows), runbooks/. Not done: uncertain-operation simulation in the test, a source that never delivered reports -1 and raises no alert, drift, unsupported cohorts, false-hold rate, a live Prometheus |
| SRE-03 | M5 | tests/sre/ | partial: src/nullshift/ops.py, tests/sre/test_restore.py (backup of database and artifacts, restore into a new database, comparison with the mock IGA, nothing sent again), runbooks/backup-restore.md. Backup 0.23 s and restore 0.57 s measured for a 100k-row run (docs/evidence/perf/README.md), RPO is the age of the last backup (no WAL archive). Also measured: backup CLI with checksums, modes and pruning (tests/sre/test_backup_cli.py), health and readiness (tests/sre/test_review_negative.py), graceful shutdown (tests/sre/test_review_process.py). Not done: resume after restore (inferred fail-closed, see runbook), backup encryption |
| SRE-04 | M4 | tests/sre/ | partial: tests/sre/test_review_ui.py (12: token, scope, pagination, redaction, stale refusal, role buttons, structural checks, synthetic script). Evidence is fixture-built. No assessment producer, no browser login |
| SRE-05 | M5 | tests/sre/ | partial: runbooks/local-deploy.md (commands run in earlier milestones), tests/perf/test_tier_1k.py. Also measured: tests/sre/test_deploy_scripts.py, tests/sre/test_migrations.py (round trip of all eight steps, schema fingerprint equal), a real systemd user-unit drill (runbooks/deployment.md, docs/evidence/production-readiness.md). Not done: clean-environment repeat on a second computer, pinned images (no containers) |
| STO-01 | M1 | tests/sto/ | not done: no Parquet or DuckDB layer exists. Reason: not needed by the review path, decision for the owner |
| STO-02 | M1 | tests/sto/ | partial: tests/ing/test_artifacts.py, test_seal.py, tests/sre/test_restore.py (damaged and missing artifacts after a restore are found). Not done: real full-disk test (ENOSPC is injected) |
| STO-03 | M1 | tests/sto/ | partial: tests/sto/test_isolation.py, tests/gov/test_kernel.py |
| STO-04 | M1 | tests/sto/ | not done: no explicit test that rebuilds derived data from the artifacts. Restore (SRE-03) covers the database only |
| STO-05 | M1 | tests/sto/ | partial: tests/sto/test_isolation.py |
| STO-06 | M1 | tests/sto/ | partial: tests/sre/test_restore.py (restore checks every referenced artifact digest). Not done: WAL, bloat, autovacuum and lock metrics under load |

Total IDs: 62

## 9. Exact acceptance scope (frozen before any new test outcome; proposed targets, not results)

Reference hardware: this host (12 logical CPUs, 15 GiB RAM, NVMe, Linux 7.0). The source objectives assume 8 cores and 32 GiB. They are rescaled as below. Any change after test outcomes needs a dated entry here with the evidence.

| Item | Scope |
|---|---|
| Workload tiers | 1k, 10k, 100k full-snapshot rows. 1M full snapshot attempted with a bounded-memory path. If peak RSS would exceed 10 GiB or the run is not finished in 60 min, record "blocked" or "timed out" with the stage profile. Sparse deltas run separately. Three concurrent tenants for the throughput test. |
| Latency objectives | p95 seal-to-decision at most 60 s for a 100k snapshot. The 1M objective (5 min on 8 cores/32 GiB) is not comparable on this host. Report the measured value only. |
| Chronology per tenant | 730 days. Train 0–364. Calibration (clean) 365–514. Development (threshold tuning) 515–574. Test 575–729 (155 days). Two annual cycles in history for seasonality. |
| Seeds | Development seeds 1001–1005. Hidden test seeds are generated by a script, then their SHA-256 is committed before any test run. At least 3 hidden seeds and 2 generator variants. One tenant size (10k) is held out of tuning. |
| Normal batches | At least 500 ordinary normal test batch-days. After the dependence correction (blocked bootstrap) the effective count must be at least 300, else add seeds. With zero false holds, 300 independent batches bound the true rate near 1% (one-sided 95%). |
| Severe families | 8 families, each with at least 25 instances or episodes across hidden seeds: (1) bulk valid-but-wrong designation, (2) correlated department and manager corruption, (3) privileged-role exposure change, (4) mass status or termination, (5) graph corruption (orphan, cycle), (6) gradual persistent corruption (episodes), (7) partial, duplicate or replayed pages (deterministic integrity), (8) mapping or schema change. At least 200 severe cases. Report Clopper-Pearson intervals. |
| Targets | Severe recall point target 95% for the complete policy. ML-only reported separately. Ordinary normal hold rate at most 1%. Persistent corruption: report episode recall and delay. |
| Matched budgets | Compare at hold budgets of 0.5%, 1%, 2% and 5% of ordinary normal batches, and at recall of 80%, 90% and 95%. Baselines: tuned fixed count, tuned fixed percentage, seasonal robust, designation rate. |
| Legitimate exceptional changes | Reported as a separate class (reorg, relocation, acquisition, title revision), with and without independent authorization evidence. |
| Review burden | Scripted reviewer checks only. No human timing claim unless real reviewers take part. |
| Durability | RPO 0 for committed decisions on process crash. Disaster RPO at most 15 min and RTO at most 1 h only for the tested backup configuration. |

Note 2026-12-04: the 1M run used extended limits (8 GiB RSS, 1 GiB MemAvailable, no wall-clock limit, 30-minute stall check). It is reported as an extended-limit run and is kept apart from the condition in the Workload tiers row above.

## 10. Enforceability assumptions (state in every release report)

1. The IGA has no HR input path other than NullShift (tested in the mock by direct-path attempts, assumed for a real IGA).
2. Only the publisher credential can write the IGA's source resource.
3. PostgreSQL administrators, the host OS and the key store are in the trusted base.
4. The source guarantees generation pinning, stable IDs and explicit tombstones. Each is verified by contract tests against the mock, and assumed for a real source until a contract exists.
5. Fencing tokens protect NullShift state only. Target safety needs operation IDs, one publisher per domain and the `uncertain` state.
6. Zero observed leaks in a finite suite is not a universal proof.

## Proposed read routes for model, promotion, training and audit screens (2026-12-06)

The review UI has no model, promotion, training, eligibility or audit screen, because the review API has no route that returns this data. Each route below is read-only, returns JSON, takes a Bearer token like the existing routes and runs inside the caller's tenant. None of them can change state. The owner decides which to build. Each screen in the UI follows its route.

`GET /api/models` returns the model registry for the caller's tenant: model id, feature version, state (champion, challenger, retired), digest, gate result and the time it was registered. Callers: roles `reviewer`, `approver` and `model_approver`. The list is paged like `/api/log`.

`GET /api/models/{id}` returns one model with its gate report digest, the training row counts, the calibration row counts, the threshold and the budget, and the champion history for that tenant. Callers: the same roles as the list. It never returns training rows or employee ids.

`GET /api/promotions` returns the promotion and rollback requests: proposer, the person who approved it, the gate result, the expected pointer generation, whether the pointer is frozen, and the outcome. Callers: `approver` and `model_approver`. A reviewer sees nothing here, so a reviewer cannot learn who proposed a model.

`GET /api/training/eligible` returns counts from the `training_eligible` view for the caller's tenant: how many batches count, how many wait for the label delay, and how many are excluded and for which reason (label by the approver, label by a model, delay not over). It returns counts only, no batch ids. Callers: `approver` and `model_approver`.

`GET /api/audit` returns the audit log for the caller's domains, newest first, paged: event name, time, subject pseudonym and the batch reference. It never returns raw employee ids or secrets. Callers: `approver` only, so the person who recommends cannot read the trail of the person who approves.

A tenant switch needs no route. The token fixes one tenant and its domains, and a person with access to several tenants signs in again with the other tenant's account.
