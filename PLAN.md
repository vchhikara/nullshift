# PLAN.md

Map of NullShift for the owner. Detail (requirement-to-test table, acceptance numbers, blockers) is in `docs/plan-detail.md`. `[x]` means the file or test named on the `tech:` line exists and was run. `[~]` means someone is working on it now. `[ ]` means not done.

## Keep the rules, decisions and evidence written down {#bootstrap}
kind: knowledge
needs: []
links: [control-plane, identity-security]
files: [CONTRIBUTING.md, Progress.md, README.md, PLAN.md, docs/**, config/**, knowledge/**, .gitignore]
tech: markdown records, git
- [x] Write the author rules and the handoff notes {#boot-rules}
  tech: CONTRIBUTING.md, Progress.md, README.md
- [x] Record every big design choice {#boot-adrs}
  tech: docs/adr/0001-batch-first-modular-application.md to docs/adr/0010-ingestion-seal-and-canonical-form.md
- [x] Record what was checked on this computer and what the reviewer said {#boot-evidence}
- [x] Outline the threats we defend against {#boot-threats}
  tech: docs/threat-model/outline.md
- [x] Fix the test targets and numbers before any test runs {#boot-scope}
  tech: docs/plan-detail.md sections 8 and 9
- [x] Present the project to the board: deck, brief, one-page summary and question sheet {#boot-board}
  tech: docs/board/**. Information only, no decision requested. Every number cites its evidence file and is listed in docs/board/fact-check.md

## Keep release decisions safe in the database {#control-plane}
needs: [bootstrap]
links: [ingestion, release-delivery, identity-security]
files: [scripts/pg/**, scripts/mutation_check.py, migrations/**, alembic.ini, pyproject.toml, uv.lock, src/nullshift/control/**, formal/**, tests/sto/**, tests/gov/**, tests/conftest.py]
tech: PostgreSQL 18.6 without root, Alembic, psycopg 3, TLA+ with TLC
- [x] Start a private database on this computer without admin rights {#cp-pg}
  tech: scripts/pg/pg.sh, scripts/pg/SHA256SUMS (install, init and start ran, package checksums matched)
- [x] Set up the Python project with locked versions {#cp-uv}
  tech: pyproject.toml, uv.lock, .python-version (Python 3.14.4)
- [x] Create the tables, the database logins and the walls between tenants {#cp-schema}
  tech: migrations/versions/0001_control_plane.py
- [x] Show that one tenant cannot see another tenant's rows {#cp-tenant-tests}
  tech: tests/sto/test_isolation.py (23 tests passed on real PostgreSQL)
- [x] Show that only one of approve and reject can win a race {#cp-race-tests}
  tech: tests/gov/test_kernel.py (14 tests passed, 40 races per race test)
- [x] Check the release rules in a formal model {#cp-tla}
  tech: formal/ReleaseKernel.tla, formal/MC.tla, formal/run.sh (TLC found no error in 75 states, and found the bug when the domain check was removed)
- [x] Compare real database runs with a reference model {#cp-conformance}
  tech: tests/gov/test_model_conformance.py (the reference model is written by hand to mirror the TLA+ rules, it does not replay TLC traces)
- [x] Show that the tests fail when a safety rule is broken on purpose {#cp-mutation}
  tech: scripts/mutation_check.py (11 of 11 breakages detected on the last run)
- [x] Add worker leases and fencing tokens {#cp-leases}
  tech: migrations/versions/0003_delivery.py (lease table, monotonic token, fence check in SQL), tests/safety/test_push_delivery.py::test_expired_or_stale_lease_cannot_commit
  from: roadmap
- [x] Write the decision record for urgent access removal {#cp-revoke-adr}
  tech: docs/adr/0012-urgent-revocation.md (design only, no code)

## Take in and seal HR batches {#ingestion}
needs: [control-plane]
links: [release-delivery, twin]
files: [src/nullshift/ingest/**, src/nullshift/artifacts/**, services/mock_hr/**, tests/ing/**, tests/hrfix.py, migrations/versions/0002_ingestion.py]
tech: FastAPI, Pydantic, Arrow, Parquet, Polars
- [x] Run a fake HR system as its own program {#ing-mock-hr}
  tech: services/mock_hr/app.py, tests/ing/test_mock_hr.py (19 passed over real HTTP, separate process, own tokens, 8 fault kinds)
- [x] Save each batch to a write-once file store and check its fingerprint {#ing-artifacts}
  tech: src/nullshift/artifacts/store.py, tests/ing/test_artifacts.py (16 passed, disk full is an injected ENOSPC, not a real full disk)
- [x] Seal a batch only when every page is present {#ing-seal}
  tech: src/nullshift/ingest/{hr_client,seal,verify}.py, migrations/versions/0002_ingestion.py, tests/ing/test_seal.py
- [x] List exactly what changed against the approved base {#ing-diff}
  tech: src/nullshift/ingest/{diff,integrity,canon}.py, tests/ing/test_diff_integrity.py (Polars; Parquet history is not written yet)
- [x] Test crashes between the file write and the database save {#ing-crash}
  tech: tests/ing/test_seal.py (crash before commit leaves orphans and no batch, retry reuses files), tests/ing/test_artifacts.py

## Release approved batches to the identity system {#release-delivery}
needs: [control-plane, ingestion]
links: [identity-security, review-adapt]
files: [src/nullshift/control/release.py, src/nullshift/delivery/**, src/nullshift/gateway/**, services/mock_iga/**, migrations/versions/0003_delivery.py, tests/gov/**, tests/safety/**, tests/delfix.py, tests/igafix.py]
tech: PostgreSQL outbox, pull gateway, push publisher, separate fake IGA with its own record of effects
- [x] Approve, reject or replace one exact batch {#rd-kernel}
  tech: src/nullshift/control/release.py (tests/gov/test_kernel.py passes)
- [x] Send approved batches onward from the outbox with operation IDs {#rd-publisher}
  tech: src/nullshift/delivery/{publisher,reconciler,target}.py, tests/safety/test_push_delivery.py (23 passed against the separate mock IGA process)
  from: roadmap
- [x] Offer approved generations to the IGA through a pull endpoint {#rd-pull}
  tech: src/nullshift/gateway/ (own process, ns_gateway role), tests/safety/test_pull_gateway.py (8 passed: approved-only, activation fence, tamper, signed cursors, pinned generation)
  from: roadmap
- [x] Run a fake IGA with its own ledger and injected faults {#rd-mock-iga}
  tech: services/mock_iga/ (own process, own SQLite ledger, push and pull, 6 fault kinds, oracle endpoint with its own credential), tests/igafix.py
  from: roadmap
- [x] Pass the full list of safety cases with zero unapproved effects {#rd-matrix}
  tech: tests/safety/ (31), tests/gov/test_delivery_schema.py (36), independent oracle unapproved_effects, positive controls, formal/ (4 bug variants), scripts/mutation_check.py (38 of 38 detected). Not covered: dead-letter queue, restore mismatch, legitimate reorg rows (M3), urgent revocation code
  from: roadmap
- [~] Close the release and recovery gaps found by the outside review {#rd-gap-fixes}
  tech: gap register C1 (migration 0009), C6 (migration 0010), C7 done. C5 (abandon an expired approval) open: needs its own ADR first
  from: roadmap

## Keep tenants and people apart {#identity-security}
needs: [control-plane]
links: [release-delivery, assurance-scale]
files: [src/nullshift/auth/**, src/nullshift/review/session.py, deploy/oidc/**, tests/sec/**, docs/threat-model/**]
tech: OIDC (Keycloak candidate), row-level security, SBOM
- [x] Give each process its own database login with only the rights it needs {#sec-roles}
  tech: scripts/pg/pg.sh (roles), GRANT lines in migrations/versions/0001_control_plane.py, tests/sto/test_isolation.py
- [x] Block edits and deletes on decisions and the audit log {#sec-audit}
  tech: forbid_mutation triggers in migrations/versions/0001_control_plane.py, test_append_only_for_every_role
- [x] Let reviewers sign in through a real login provider {#sec-oidc}
  tech: Keycloak 26.8.2 ran rootless on Java 25 (docs/evidence/keycloak-rootless.md), deploy/oidc/setup_realm.py, tests/sec/test_keycloak.py (3 passed against the real server)
  from: roadmap
- [x] Take the tenant from the login token only {#sec-tenant-token}
  tech: src/nullshift/auth/ (tokens.py, release.py), migrations 0004 and 0005, tests/sec/ (26 passed on real PostgreSQL), 5 new mutations detected (self-approval, stale approval, scope, role, audience), digest mutation rerun detected. Quorum and emergency revocation not built
  from: roadmap
- [x] Finish the threat model and get it reviewed {#sec-threats}
  from: roadmap
- [x] Lock dependencies, record licenses, scan for known flaws {#sec-supply}
  tech: docs/evidence/supply/ (uv lock check, pip-audit 2.10.1: no known flaws in 44 pinned packages, CycloneDX SBOM, licenses; LGPL psycopg noted)
  from: roadmap
- [x] Let reviewers sign in with a browser login {#sec-browser-login}
  tech: OIDC authorization code flow with PKCE against local Keycloak, signed HttpOnly session cookie, CSRF token on decision forms. Files src/nullshift/review/session.py, app.py, deploy/oidc/setup_realm.py. Tests: tests/sre/test_browser_login.py (16 passed: expired, wrong audience, wrong issuer, no tenant, forged key, missing role, state, replay, CSRF, fixation, logout, session expiry, Bearer wins, /api) and tests/sre/test_browser_keycloak.py (1 passed against real Keycloak). Look: docs/evidence/review-ui-look.md. Limits: sessions in process memory, no refresh token, dev-mode HTTP

## Make a fake company to test with {#twin}
needs: [ingestion]
links: [detection]
files: [src/nullshift/twin/**, src/nullshift/eval/**, tests/sim/**]
tech: NumPy, Polars, Parquet, seeded generators
- [x] Generate a company with real manager links and calendars {#twin-org}
  tech: src/nullshift/twin/{config,org,scenario}.py, tests/sim/test_twin.py (graph invariants every day, headcount changes, weekend and payroll effects, same seed same bytes)
  from: roadmap
- [x] Add lasting errors and matched look-alike legitimate changes {#twin-faults}
  tech: src/nullshift/twin/{faults,policy,feed,truth}.py, tests/sim/ (each pair shares one change function, tests compare changed fields, title family and role policy per episode, legit path keeps graph valid on 5 seeds, 8 families at least 25 each in days 575-729 over 5 dev seeds, 2 tests on the separate mock HR). No legitimate twin yet for mass status, graph corruption and acquisition
  from: roadmap
- [x] Freeze the data splits and hidden-seed fingerprints before any test {#twin-freeze}
  tech: docs/evidence/freeze/fingerprints.json (second freeze, 7 hidden configs, 64-bit seeds, NumPy version and generator hash recorded), scripts/freeze_hidden.py, seeds in var/hidden/ (git-ignored, 0600), tests/sim/test_twin.py::test_freeze_file_is_valid_and_generator_is_unchanged_since_freeze
  tech: docs/plan-detail.md section 9
  from: roadmap

## Spot unusual changes and explain them {#detection}
needs: [twin]
links: [release-delivery, review-adapt]
files: [src/nullshift/detect/**, src/nullshift/impact/**, tests/ml/**, scripts/eval_detect.py, scripts/freeze_hidden_2.py, tests/sim/test_integrity_measured.py]
tech: SciPy, statsmodels, scikit-learn
- [x] Build count and rate checks and plain fixed-threshold rivals {#det-baselines}
  tech: src/nullshift/detect/{features,bank}.py: count, rate, seasonal robust (context median/MAD with floor), designation rate. scripts/eval_detect.py at matched budgets 0.5/1/2/5 percent from clean calibration days. tests/ml/test_detect.py (golden counts, causality, rank saturation, zero MAD). Dev numbers in docs/evidence/detect/
  from: roadmap
- [x] Build checks for category moves, org links and slow drift {#det-sequence}
  tech: Extractor: smoothed rare category moves frozen after day 514, org-link feature n_cross_mgr, unseen categories, concentration; Stream: CUSUM on log change volume with reset after alarm; orphan and cycle as per-day deltas. test_cusum_resets_after_alarm_and_detects_slow_drift
  tech: CUSUM or EWMA, smoothed transitions
  from: roadmap
- [x] Build the Isolation Forest rival {#det-iforest}
  tech: bank.fit: sklearn IsolationForest (200 trees, seed fixed) on the same causal features and the same budgets
  from: roadmap
- [x] Calibrate the combined rule and say "unsure" when history is thin {#det-calibrate}
  tech: bank.combine: max of conservative empirical tail scores of bank, iforest and designation rate (CUSUM left out on dev evidence, see decisions) on clean calibration days (rank score, not a probability). Abstain (hold) when history is under 60 days: test_thin_history_abstains_and_abstain_means_hold. Deterministic rules from ingest/integrity.py join as the complete policy in scripts/eval_detect.py
  from: roadmap
- [x] Predict the access effects of a batch without touching the IGA {#det-impact}
  tech: versioned role policy. src/nullshift/impact/evaluate.py (read-only, stale policy gives no prediction). tests/ml/test_impact.py: predicted create/update/delete set equals the mock IGA ledger effects (own process). Limit: the mock IGA has no role or entitlement model, so role grants and privileged changes are predicted from the policy only and not compared with a target
  from: roadmap
- [x] Draw fresh hidden seeds, freeze them again and run the hidden test once {#det-hidden2}
  tech: scripts/freeze_hidden_2.py (14 configs, digests appended to docs/evidence/freeze/fingerprints.json, seeds in var/hidden/seeds-2.json), scripts/eval_detect.py hidden2:all, docs/evidence/detect/hidden2-all.json (754 normal days, 100 correlated_org episodes; policy 1 percent: 4 of 754 false holds, 696 of 1039 fault days). One reporting-key bug fixed after run 1 and disclosed in docs/evidence/detect/README.md
- [x] Measure how often the seal stops each labelled integrity fault, or keep the label "inferred" {#det-integrity}
  tech: tests/sim/test_integrity_measured.py runs every labelled instance through the mock HR process and the seal. Hidden second draw 112 of 112 stopped, docs/evidence/detect/integrity-hidden2.json. Limit: 5 mock fault kinds, outcome mostly per kind

## Let people review and let the system learn safely {#review-adapt}
needs: [detection, release-delivery]
links: [identity-security]
files: [scripts/dev.sh, scripts/dev_seed.py, runbooks/review-launch.md, ui-rs/**, src/nullshift/review/**, src/nullshift/training/**, src/nullshift/auth/models.py, migrations/versions/0006_review_adapt.py, migrations/versions/0007_decision_binds_model.py, tests/opsml/**, tests/sre/**, tests/gov/test_decision_binds_model.py, tests/safety/test_assessed_release.py]
tech: server-rendered UI (HTMX candidate), isolated training login
- [x] Show reviewers the evidence and take an exact-payload decision {#rev-ui}
  tech: src/nullshift/review/{app,evidence}.py, tests/sre/test_review_ui.py (12 passed on real PostgreSQL: token and scope, pagination, redaction, stale refusal, role buttons, structural accessibility checks, synthetic 5-request review script). No browser login flow, not a WCAG audit, no human study
  from: roadmap
- [x] Train only on checked, approved data {#rev-eligibility}
  tech: migrations/versions/0006_review_adapt.py (view training_eligible, role ns_training), src/nullshift/training/eligibility.py, tests/opsml/test_eligibility.py (37 passed incl. 22 denial tests), test_adaptation.py (drift, contamination, bounded adaptation)
  from: roadmap
- [x] Test new models beside the old one, promote, and roll back {#rev-promote}
  tech: src/nullshift/training/{artifact,shadow,registry,runner}.py pin forest seed, tree count, calibration rows, thresholds and versions inside a JSON artifact (M3 correction 1 closed), src/nullshift/auth/models.py, tests/opsml/test_artifact.py (12), test_lifecycle.py (13). Evidence is fixture-built: no assessment producer and no shadow-to-gate function exist yet. Of the 30 new mutations only 6 were run (all detected), see Progress.md
  from: roadmap
- [x] Bind each batch decision to its assessment and model inside one transaction {#rev-bind}
  tech: migrations/versions/0007_decision_binds_model.py (trigger ns_decision_bind locks model_pointer FOR SHARE), tests/gov/test_decision_binds_model.py (2 interleave tests, 30-round race, direct-insert denial), 3 of 3 new mutations detected, full suite 328 passed 3 skipped
- [x] Create assessments at the hold point and wire the shadow run to the gate {#rev-wire}
  tech: src/nullshift/review/assess.py (hold_and_assess, assess for a re-run after a promotion), src/nullshift/training/gate.py (run_gate), tests/safety/test_assessed_release.py (4 passed: stale assessment after promotion then a new one approves, seal, assess, recommend, approve, publish, ledger effect over separate mock HR and IGA processes)
- [x] Re-score every held batch of a tenant after a promotion or rollback {#rev-reassess}
  tech: src/nullshift/review/assess.py (reassess_held), tests/safety/test_assessed_release.py (2 new tests, 6 passed: promotion and rollback re-score held batches only, a failing batch is reported and stays held). Still no service loop calls it
- [x] Start the database, login provider and review screen with one command {#rev-launch}
  tech: scripts/dev.sh (start, stop, status; ran start, all three services answered), src/nullshift/review/__main__.py, scripts/dev_seed.py (30 demo batches), runbooks/review-launch.md
- [x] Offer a Rust desktop-style UI that scripts its row rules in Rune {#rev-rune-ui}
  tech: ui-rs/ (Cargo workspace: ns-rules sandboxed Rune runner, ns-ui server), crate rune 0.14.2, client of the review JSON API, ADR-0014, 4 Rune tests and 4 live tests (real Keycloak and API) pass, evidence in docs/evidence/rune-ui-*.md
- [x] Make the Rust UI a full reviewer application {#rev-rune-app}
  tech: ui-rs/ns-ui: plain labels and glossary, search, sort, state filter, paging, confirmation page with exact digest and version, decision log, session-expiry page, light and narrow layouts, keyboard and contrast checks, live tests incl. a second reviewer (alan), 22 Rust tests. API additions in src/nullshift/review/app.py (state filter, /api/log, history `who`), `by` name in the recommend audit detail, scripts/dev_seed.py --add N. Evidence: docs/evidence/rune-ui-look.md
- [x] Open the Rust UI from other devices on the home network, on request only {#rev-lan}
  tech: scripts/dev.sh start --lan (or NS_LAN_IP), src/nullshift/review/kc_gate.py (path-filtering proxy in front of Keycloak), ui-rs/ns-ui host settings, deploy/oidc/setup_realm.py (exact LAN redirect URIs), runbooks/review-launch.md, ADR-0014 addendum
- [x] Show placeholder employee names in the demo and in both review screens {#rev-names}
  tech: scripts/dev_seed.py (name in changes, --rebuild), src/nullshift/review/app.py, ui-rs/ns-ui pages, privacy test on the assess path, glossary entry

## Prove it holds up under load and failure {#assurance-scale}
needs: [release-delivery, review-adapt]
links: [identity-security]
files: [benchmarks/**, deploy/**, runbooks/**, tests/perf/**, src/nullshift/obs/**, src/nullshift/ops.py, src/nullshift/config.py, src/nullshift/worker.py, scripts/install.sh, scripts/rotate_secret.sh, scripts/mutation_check_rust.py, tests/qa/**, tests/sre/test_obs.py, tests/sre/test_alerts.py, tests/sre/test_restore.py, docs/evidence/perf/**]
tech: Prometheus metrics, OpenTelemetry, structured logs
- [x] Time 1k, 10k and 100k rows and try 1M with a stage-by-stage profile {#as-tiers}
  tech: benchmarks/run_tier.py, tests/perf/test_tier_1k.py, docs/evidence/perf/README.md. 1k, 10k, 100k finished (100k: seal plus assess 3.6 s, publish 192 s waiting on the mock IGA). 1M NOT COMPLETED: a host-memory guard stopped it in stage seal before the section 9 condition. Found: publisher lease TTL 30 s has no renewal. Not run: sparse deltas, 3 tenants, soak
  from: roadmap
- [x] Back up, restore, and compare the target afterwards {#as-restore}
  tech: src/nullshift/ops.py (backup, restore, verify_artifacts, compare_target), tests/sre/test_restore.py (2 passed on real PostgreSQL and the separate mock IGA: the restored plane is one release behind the target, sends nothing, the oracle flags the lost release; damaged and missing artifacts are found), runbooks/backup-restore.md. Tiny data only, no resume-after-restore test, no failover
  from: roadmap
- [x] Add logs, metrics, alerts and runbooks {#as-ops}
  tech: src/nullshift/obs/ (JSON logs with redaction, text metrics, business gauges), deploy/alerts.yml (5 rules), runbooks/ (8 files), tests/sre/test_obs.py (3), test_alerts.py (2). Not built: stage logging inside the pipeline code (no lifecycle trace yet), drift and unsupported-cohort gauges, a metrics HTTP endpoint, OpenTelemetry
  from: roadmap
- [!] Try a real stock IGA connector (blocked: midPoint release and license unconfirmed) {#as-real-iga}
  tech: docs/evidence/real-iga-blocked.md (what was read and searched, why no tool ran, next test steps). The owner must confirm the release and license position first
  from: roadmap
- [x] Run the production-readiness sweep: test everything, fix defects, write deploy files and plain docs {#as-prod-sweep}
  tech: docs/evidence/production-readiness.md is the final report
- [x] Run a real 1M-row benchmark with pause, resume and checkpoints {#as-1m}
  tech: benchmarks/run_tier.py (pause file var/bench.pause, checkpoint per stage, stall check, --pause/--resume/--status), tests/perf/, runbooks/run-a-long-benchmark.md. Extended-limit run: section 9 of plan-detail sets 10 GiB and 60 minutes, and the owner replaced those limits for this run. Result: 1M ok in 2,015 s, peak RSS sum 3.6 GiB, ledger equals diff. Pause and resume tested at 1k and 10k only. Sparse deltas ran at 10k and 100k (`--delta`). Not run: 3 concurrent tenants (the script has no multi-tenant mode, building one is a separate task)
- [x] Show real changed fields and old and new values on both detail screens {#rev-detail-fix}
  tech: gap register B1 to B4. assess.py writes `fields` plus pseudonymised old and new manager values, both consumers use `.get`, Rust hermetic tests, committed probe test
- [x] Say "too little data" for an empty batch instead of failing {#rev-empty}
  tech: gap register F12. Guard in assess.py, detector stays frozen
- [x] Read the training limit from the database policy {#rev-cap}
  tech: gap register E5. helper check 2026-12-05: `ns_training` has no right on `training_policy` (column `max_adapt_fraction`). Needs migration 0009 with a SECURITY DEFINER function `ns_training_cap()`, the privilege golden file and then runner.py. Moved to the safety wave
- [ ] Keep the live scoring history between batches {#rev-live-state}
  tech: gap register A1 to A6. Needs an ADR first. Saved extractor state per domain, plans, replay test
  from: roadmap
- [ ] Give a new tenant a first model with one command {#rev-first-model}
  tech: gap register E2 and the runbook wording
  from: roadmap
- [x] Make training use the approved assessment and one row per day {#rev-elig-fix}
  tech: gap register E6, E7. New migration for the training_eligible view
  from: roadmap
- [ ] Make the promotion gate check protected cases and the current champion {#rev-gate-fix}
  tech: gap register E8, E9
  from: roadmap
- [x] Alert when a source never delivered and track freshness for each source {#as-fresh}
  tech: gap register D3, D4. metrics.py, alerts.yml, test_alerts.py

## decisions

- 2026-12-05 Finish phase (owner order, reviewed). The 49 open gap items are done in six streams (S1 to S6) in parallel work streams with helper scripts for narrow work. Plan, acceptance per item and the status table: `docs/plan-detail.md`. Rules: the lead alone edits shared records, at most 4 streams at once, migrations are renumbered at merge, D5 keeps hold-every-batch, F1 to F4 follow a pre-registered protocol with one refreeze, G5 uses application-level encryption. Residuals that keep Gap Now at Yes: F6 (second person), G5 (platform KMS and WORM), D2 if the download is declined, G2 and G3 hardware limits.

- 2026-12-05 Owner order after the reviewer review: nothing is deferred. All 16 owner-decision items are Open and get done now, except G7 (sessions, TLS and a real IdP need a production setup that does not exist yet, so G7 stays Deferred). Owner rule (same day): an item that needs a real HR field or a real IGA model stays Deferred. So F11 (real HR field set) and F15 (real IGA role model) are Deferred together with G7. F1 to F4 stay Open and use synthetic data (a detector change needs a refreeze and a new hidden draw first).


- 2026-12-05 Safety wave (written before the C6 code). Migration 0009 holds C1 (decision trigger checks a current recommendation from a different reviewer), E5 (`ns_training_cap()`), E6 and E7 (view takes the approval's assessment, reconciled batches only, one row per day). C7: `op_id` includes the domain, and the publisher keeps the stored operation ID for in-flight batches. C6 (migration 0010): the reconciler also reads back batches in `manual_recovery`. A readback that matches the sealed digest moves the batch to `reconciled` over the existing `manual_recovery -> reconciled` edge, and the operation guard gets `MANUAL -> CONFIRMED`. No operator can force a state, no resend. The worker reads `NS_MANUAL_AFTER` (default 10 readbacks). C5 stays open: the abandon path needs the outbox generation key, the domain pointer and `domain_guard` changed together (ADR-0012 point 7 warning). It gets its own ADR before code.

- 2026-12-05 Live scoring history ({#rev-live-state}, owner answers, written before code). (1) Learned model with saved scoring state that follows the live feature shape (ADR-0015 rewritten). State advances only from reconciled, `verified_clean` batches. (2) CUSUM runs as a separate drift watch with saved state: an evidence note and a low-urgency alert, never part of the hold score (owner confirmed 2026-12-05). (3) Elapsed days: warning and a per-day rate in the evidence, no score division (owner confirmed 2026-12-05). (4) No edit to `src/nullshift/detect/`. The advance step uses the existing split `train` rule.

- 2026-12-05 Outside gap review (owner order, written before code). Source: `docs/review/gap-register-2026-12-05.md` (70 items checked against the repository, 60 Yes, 2 Partly, 3 Unverified, 5 No). (1) Scope: fix Yes and Partly items. Items marked No need no fix. Real IGA, real HR data and the UI image stay out of scope. (2) Four buckets. Owner decision (asked as one batch, work continues): D5 hold every batch, A4 CUSUM (the 2026-12-03 combined-rule decision shows it tripled false holds, so the likely answer is an advisory channel or a documented keep-out), F1 to F6 detection quality (needs detector work, a new freeze and a new hidden draw), F11 location (schema change), E12, B7, C3, G4, G5, the production parts of G7, F15, H2. Done by the main stream (safety or design): C1, C5, C6, C7 (check the upgrade path first: a new ID formula can create a second operation for an in-flight batch), E6, E7, A1, A2 (ADR first). a helper work on disjoint files: D3, D4, F12, E5 and later small items. Docs only: E2 runbook wording. (3) The freeze covers `src/nullshift/detect`, `src/nullshift/impact` and `twin/policy.py`. No wave edits those files. F12 goes into `review/assess.py`. (4) Parallel rules: at most 4 writers, disjoint file lists, no migrations, no PLAN.md or Progress.md edits by helpers, only the named test files, the CONTRIBUTING.md scope paragraph in every brief, the main stream reviews each diff and runs ruff, mypy and the tests before merge. (5) Test change: `test_a_source_that_never_delivered_reports_minus_one_and_raises_no_alert` asserts today's behaviour. Wave 1 changes it as a recorded requirement change.

- 2026-12-04 Late decisions of the production sweep (recorded as the work changed the plan). (1) Migration 0008 adds `ns_renew_lease`. Reason: a delivery longer than the 30 s lease lost its lease and the 100k run was refused (found by the load run, reproduced first). The function renews only for the current fencing token and only while the lease has not expired. The publisher and the reconciler call it from a heartbeat thread. The safety rule is unchanged: a stale token or an expired lease still fails. Two mutations guard it. (2) The downgrades of migrations 0002, 0003 and 0006 were edited. Reason: the round-trip test found grants and a function text left behind. Upgrade code did not change. (3) `config/nullshift.example.toml` was deleted. Reason: no program read it, and it disagreed with `deploy/env.example`. (4) `deploy/oidc/setup_realm.py` got a production mode (`NS_REALM_PRODUCTION=1`): no delete, no password grant, no demo users, https only. Only the plan of this mode is tested. (5) The review app and the workers use `Wants=` for the database unit. Reason: the real systemd drill showed that `Requires=` stopped the review app with the database and did not start it again. (6) Two test assertions changed because screen labels became plain words and one fixture digest needed valid hex. Both are recorded in the final report.

- 2026-12-04 Production-readiness sweep (owner order relayed by the parent stream, written before code). (1) Scope: full test run, new tests (Hypothesis properties, concurrency and crash, role and RLS by direct SQL, API negative tests for both UIs, end-to-end with real HTTP processes), coverage numbers, deploy files that need no Docker or root, docs for humans. (2) New dev dependencies (hypothesis, coverage, pip-audit) go in the dev group only. (3) Tasks land under {#assurance-scale}. No new component. (4) Safety invariant, `knowledge/`, release kernel semantics and migrations already shipped are not weakened. A new migration is allowed only if a real defect needs it, with a downgrade. (5) LAN mode stays as the owner left it (on). The final step restarts it. (6) Remote changes beyond a plain push to origin are out of scope.

- 2026-12-04 Placeholder names ({#rev-names}, owner order relayed by the parent stream, written before code). (1) Names exist only in the demo layer. `scripts/dev_seed.py` adds an optional `name` to each `changes` entry in the evidence, such as "Sample Person 017". The number comes from a stable hash of the id, so one id always gets one name. The names are clearly fake. No real person and no known company. (2) The frozen twin, `detect`, `impact` and all frozen evidence stay unchanged. The real assessment producer (`src/nullshift/review/assess.py`) never emits `name`. A test guards this. A real HR feed has no name field, so production rows show only the code. (3) The Python app and the Rust UI pass the name through only when the evidence carries it. Both validate it (1 to 40 characters, letters, digits, space, dot, hyphen, apostrophe) and drop an invalid name. Both escape it on output. A row shows "Sample Person 017 (emp-1a2b3c4d)". The effects list takes the name from the changes entry with the same id. (4) The glossary entry for employee codes says that demo names are placeholders and that real feeds carry codes only. (5) `uv run python scripts/dev_seed.py --rebuild` drops the database `nullshift_dev` (with FORCE, so open connections end) and builds it again from the migrations and the seed. The drop is hard-coded to that one name. Other databases are never touched. The evidence tables are append-only, so a row delete is not the path. Reason: a row delete is not possible there. The review app must be started again after a rebuild (`scripts/dev.sh start`).

- 2026-12-04 LAN mode ({#rev-lan}, owner order relayed by the parent stream, written before code). (1) Opt-in only: `scripts/dev.sh start --lan` or `NS_LAN_IP=<address>`. Default stays loopback. The address is detected from the default route (`ip -4 route get 1.1.1.1`, field `src`, here wlo1 192.168.1.9). Only an RFC1918 address is accepted (10/8, 172.16/12, 192.168/16). 0.0.0.0, loopback, tailscale (100.64/10) and any public address are refused. (2) Exposure: exactly two listeners on that one address. The Rust UI on 8500 (bound to the address, not 0.0.0.0) and a filter proxy on 8180. The review app (8400), PostgreSQL, mock services and Keycloak itself stay on 127.0.0.1. The Rust UI keeps calling the API on loopback. (3) Keycloak stays bound to loopback. The browser needs it, so `kc_gate.py` listens on LAN:8180 and forwards to 127.0.0.1:8180 with the Host header kept, so Keycloak builds issuer and redirect URLs from the LAN host. The proxy answers 403 for `/admin`, `/realms/master`, `/metrics` and `/health`, and 421 for any Host other than `LAN:8180`. This blocks the admin console and admin API from the network. The launcher still reaches the admin API on loopback. (4) Consistency: in LAN mode `NS_KC_URL` is `http://LAN:8180` for the review app and the Rust UI, so the token issuer, the authorize and token URLs and the JWKS all use the LAN host. The realm gets exact redirect URIs `http://LAN:8500/callback` and exact post-logout URI `http://LAN:8500/signed-out` in addition to the loopback ones. No wildcards. (5) The Rust UI Host check allows exactly `LAN:8500` (and `localhost` only in loopback mode). It also refuses to start with an address that is not RFC1918. (6) Cookies stay HttpOnly and SameSite=Lax. There is no Secure flag because the transport is HTTP. (7) Limits, stated in script output and runbook: HTTP sends the sign-in password and the session cookie in clear text on the LAN. Keycloak runs in dev mode (H2, no TLS). Anyone on the LAN who can reach 8180 or 8500 can try to sign in. Sessions live in process memory. The proxy is a dev tool, not a hardened gateway. (8) Tests: pytest for the proxy (blocked paths, Host check, headers kept) with a mock upstream, a Rust test and a curl script that run against a started LAN stack, and a socket check that 8400 and the database refuse connections on the LAN address.

- 2026-12-04 Rune UI full application ({#rev-rune-app}, owner order relayed by the parent stream, written before code). (1) API additions, read only: `GET /api/batches?state=held|all` (default `held`, rows gain `state`) and `GET /api/log?page=` (decisions of the tenant inside the caller's domains: batch, verdict, reviewer, version, time). No new SQL function: `ns_release` can already read `decision` and `batch`. The per-batch audit entries stay in the batch history. (2) The UI loads all pages (cap 40 pages of 25) and does search, sort and paging itself. If the cap is hit it says so. (3) Every raw name (measure, field, action, event, state) gets a plain label in one table in `pages.rs`. Unknown names fall back to a readable form. A glossary page explains digest, version, base generation, domain, assessment and the other terms. (4) Approve, reject and recommend first open a confirmation page that shows the exact digest and version. Only its second post calls the API. The confirm button is not the default focus: Cancel is. (5) An expired or unknown session shows a "session ended" page, not a silent redirect. (6) Pages stay server-rendered with no script (CSP forbids it). So there is no live loading state. This limit is recorded in the evidence. (7) Contrast ratios are computed in a unit test for both color schemes. (8) Addendum, found while testing: the recommend audit row names the reviewer by token subject (an id). That is correct for the two-person check, which compares subjects. The row now also carries `by` (the display name) in its detail. The check is unchanged. The API returns it as `who`, and the UI hides id-like actors. (9) `dev_seed.py --add N` adds held batches for tests that decide. It also marks the last approved batch as delivered, because the demo runs no delivery and a domain accepts one approval until its generation is reconciled.

- 2026-12-03 Rune UI ({#rev-rune-ui}, ADR-0014, written before code). (1) "Rune" is read as a Rust program that embeds the Rune scripting language (crate `rune` from crates.io). Reason: the owner asked for a Rust-based "Rune" application UI, and the crate is the only widely known Rune that is Rust-based. If the owner meant another product, this is the place to correct it. (2) ADR-0008 says Python and uv. The owner's request is the concrete requirement that adds a Rust toolchain for one component, `ui-rs/`. Python stays the toolchain of everything else. (3) Shape: a Rust program that listens on 127.0.0.1:8500 only and serves pages to the browser (the realm already registers `http://127.0.0.1:8500/callback` for client `nullshift-ui`). It does the same code flow with PKCE as the Python screen, keeps the access token inside the Rust process, and calls `/api` with `Authorization: Bearer`. The browser holds only an opaque cookie plus a CSRF token. (4) Release safety: the UI has no database access and no release right. A decision posts the version, digest and assessment that the page showed. Any error, refusal or timeout shows "nothing changed" and the UI never retries. (5) Rune scripts only filter held-batch rows and format row labels. The Rune context has no modules for files, network, processes or time, and each call has an instruction budget. A failing script shows all rows and a notice. A script never decides a release. (6) Limits: dependency footprint and crate count are recorded in `docs/evidence/`. The UI is a local, single-user tool. Sessions live in the process.

- 2026-12-03 browser login and launcher (owner request, before code). (1) Login: authorization code flow with PKCE (S256) against the local Keycloak, public client `nullshift-ui`, exact redirect URI. The review app exchanges the code, verifies the access token with the existing `TokenVerifier` (issuer, audience, expiry, signature, RS256), and builds the `Principal` from that token only. Tenant, domains and roles never come from a form, cookie or query. (2) Session: server-side table in the process (random 256-bit id, HMAC-signed cookie, HttpOnly, SameSite=Lax, Path=/, lifetime the smaller of 15 min and the token expiry). A new id is minted at every login, so a cookie planted before login is never accepted (fixation). Logout deletes the row, clears the cookie and ends the Keycloak session. A restart ends all sessions. (3) CSRF: a per-session token in a hidden field, compared in constant time on every cookie-authenticated POST. A request with an `Authorization: Bearer` header skips it (no ambient credential). The bearer path stays unchanged. (4) The UI gets no release right: decisions still call `nullshift.auth.release`. (5) Launcher `scripts/dev.sh` refuses root, writes secrets only under `var/secrets` (0600), seeds a fixed dev tenant and fixture batches into a database `nullshift_dev` through the owner login, and listens on 127.0.0.1 only. The seed writes fixture rows with the superuser, as the test fixtures do. It is a demo, not a release path. (6) The Rust Rune UI needs a machine-readable API, so the review app gets read-only JSON routes under `/api` plus a JSON decision route (same checks, same bearer path).

- 2026-12-03 M5 design, addendum (written after the runs, to match the record). (1) The M5 decision says the limits stay at their defaults. The HR client timeout was set to 60 s (default 5 s) so a 5,000-row page does not time out. Size limits stayed at the defaults. (2) The memory guard is MemAvailable under 1.5 GiB (the decision says 1 GiB) and an RSS sum of 8 GiB. It protects other stream on this shared host. It is stricter than section 9, so a stop can happen before the section 9 condition. (3) The tiers ran more than once while the instrumentation changed. The README lists the repeats and claims no percentile. (4) A `--drill` option times backup and restore of the same run, as the RPO and RTO measurement promised in the decision.

- 2026-12-03 M5 design ({#assurance-scale}, written before the benchmark, the backup and the metrics code run). (1) Benchmark workload: one tenant, one domain. Cycle A is an initial load of N rows into an empty base. Cycle B is a second full snapshot of the same N rows with 1 percent of rows changed (department field), against the released base of cycle A. N is 1k, 10k, 100k, then 1M. Rows are an org tree (row k reports to row k/2), status active, 1 percent privileged. Each cycle times these stages apart: HR publish (source setup, not counted), HR fetch (source and transport), seal (includes diff and artifact writes), hold and assess, approve, publish to the mock IGA, reconcile. The pipeline is the real code over a real PostgreSQL database and the two separate mock processes. No `Limits` change is needed (default 2M rows, 10k parts), page size is 5000 rows, so the limits stay at their defaults. Peak RSS comes from `/proc/<pid>/status` (`VmHWM`) for the benchmark process and both mock processes. The run stops itself when the RSS sum passes 8 GiB, when MemAvailable falls under 1 GiB, or after 60 minutes (section 9 says 10 GiB and 60 minutes, and this host shares memory with other stream, so the guard is stricter). A stop is reported as "blocked" or "timed out" with the stage profile. `src/nullshift/detect` and `impact` are frozen, so a bottleneck there is recorded and not changed. PERF-02 "initial versus optimized" is therefore reported only for code outside the frozen files, and only if a measured bottleneck is there. Sparse deltas and three concurrent tenants are run at 10k if time allows, else named as not run. Seconds are wall time from `time.perf_counter`, one run per tier (a repeat at 1k and 10k), so no p95 claim. (2) Backup method: `pg_dump` custom format of one database plus a copy of the artifact directory, restored into a NEW database in the same cluster (roles are cluster level and stay), compared with the mock IGA after one more release that the backup does not contain. The restore is behind the target on purpose. Expected safe result: the reconciler reports the difference and no second publish happens. RPO and RTO are measured for this one configuration only. No HA claim. (3) Metrics: no new dependency. `src/nullshift/obs/` holds a JSON log formatter with redaction (stdlib `logging`), and a text exposition renderer for counters, gauges and histograms with fixed label names. Business gauges come from SQL (batch age by state, uncertain operations, unreconciled effects, source freshness). Employee ids never appear as labels. Alert rules are a YAML file in `deploy/alerts.yml`. Runbooks are markdown in `runbooks/`. OpenTelemetry is not used (not a direct dependency, trace id is a log field).

- 2026-12-03 M3 corrections, addendum (written AFTER the second execution, not before it). The decision above says a failed run is reported, not repeated. The second execution departs from that rule. Reason and risk: after the single hidden run, the episode-recall report showed 11 correlated_org episodes for 14 configs, because `scripts/eval_detect.py` keyed episodes by id and ids repeat across configs. I key by (config, id) and run the same command once more, same seeds, same thresholds, same detector hash. All day-level fields must match run 1 bit for bit (checked by script, they did). Run 1 output is kept as `hidden2-all-run1.json`. The departure is low risk because the run is deterministic, the day-level fields are identical, and no threshold or detector file changed. The same key bug undercounts episodes in all older reports (see `docs/evidence/detect/README.md`). The headline numbers come from day-level fields, which both runs share.

- 2026-12-03 M3 corrections: second hidden freeze (written before any new seed is drawn). (1) Guard: `twin/scenario.py::check_frozen` accepts a config only when its digest is in `docs/evidence/freeze/fingerprints.json`, and `twin/freeze.py::freeze()` refuses a second run. Files in `twin/` stay untouched, so the new digests are appended to the `configs` list of that data file by `scripts/freeze_hidden_2.py`. The old 7 digests, `generator_sha256` and `var/hidden/seeds.json` stay as they are. The generator hash is checked equal to the recorded value before the draw. (2) Size: measured hidden rates are about 56 normal days and 3.1 correlated_org episodes per 1000-person config. The draw is 14 configs (7 variant A, 7 variant B, population 1000, 64-bit `secrets` seeds, kept in `var/hidden/seeds-2.json`, mode 0600, git-ignored). Label counts (no detector score) are taken before evaluation. If the new draw alone is under 500 normal days or 25 correlated_org episodes, a further dated draw adds configs. No drawn seed is dropped. (3) One evaluation, pre-registered: `scripts/eval_detect.py <test> hidden2:all` over all 14 configs in a single run (calibration days pooled across the 14 configs), Isolation Forest seed 0 as before, detector hash equal to `docs/evidence/detect/freeze.json`. Headline: complete policy at the 1 percent budget, recall and false holds with Clopper-Pearson intervals. The old A, B and 10k groups are not run again. No pooled number with the old groups is a headline. If shown, it is the sum of counts, labelled as mixed sets. A failed run is reported, not repeated. The same author draws and evaluates, so the fingerprint proves no change after outcomes and does not blind anyone. `eval_detect.py` is outside the freeze, so its git blob hash goes into the evidence file. Hidden configs do not influence any detector change. This pass changes no detector file. (4) Integrity recall (family 7): measured only if every labelled integrity instance of the new hidden configs runs through the separate mock HR process and the seal, using no `twin/` edit. Otherwise it stays "inferred" with the reason written down. (5) Shared checkout: explicit `git add` paths, and a check for a concurrent pytest run on the same database before the full suite.

- 2026-12-03 {#rev-bind} decision binds the model (reviewer second review). Migration 0007 adds `decision.assessment_id` (foreign key, `CHECK` that an approve names one) and a `BEFORE INSERT` trigger on `decision`. For an approve the trigger takes `model_pointer ... FOR SHARE` (promote, rollback and freeze take it `FOR UPDATE`), then compares the locked champion with the assessment model and the assessment with the decision batch, version, digest, feature and policy version. The trigger is the guard, so a direct insert by `ns_release` cannot skip it. `kernel.approve` takes the assessment id. Proof: one deterministic interleave test (both orders) plus a many-round race. The TLA+ model has no model pointer, so it stays unchanged and Progress.md records that limit.


- 2026-12-03 detector freeze (M3). The detector files (`src/nullshift/detect`, `src/nullshift/impact`, `twin/policy.py`) are frozen by `scripts/freeze_detector.py` into `docs/evidence/detect/freeze.json` before the first run on the test split (days 575-729) and before any hidden config. `scripts/eval_detect.py` refuses non-development splits when the hash differs. A later detector edit needs a dated decision here, a re-freeze with `--again`, and a fresh holdout if test outcomes influenced it. Integrity faults (family 7) are reported apart from the ML: `tests/sim/test_twin_e2e.py::test_every_integrity_fault_the_twin_names_stops_the_seal` runs all 5 mock fault names against the separate mock HR process and the seal refuses each.
- 2026-12-03 combined rule choice (M3). On the development split only (5 dev seeds), I compared all subsets of five detector scores under the same calibration. CUSUM in the combination tripled false holds on normal days (19 of 121 at the 5 percent budget against 8 without it) because its state carries over from fault days. The combined rule is now the max of the calibrated tail scores of bank, iforest and designation rate. CUSUM stays a separate sequence detector and is reported alone. Dev false-hold rates still exceed the calibration budgets (clean calibration days have fewer rare tails than development days), so every report gives the realized rate with an interval, not the budget.
- 2026-12-03 twin re-freeze. The reviewer found that the first generator made legitimate and corrupt changes separable by a consistency rule (a department change without a title change, wrong-family titles, a privilege flag that broke the role policy, different rename schemes) and that a legitimate reorg could move a department head. No hidden test-split outcome was observed. Only day 0 of one hidden config ran by hand. I fix the generator so that each matched pair uses one function that returns the full field change set (title and privileged follow the role policy), heads stay out of cohorts, and the manager grade stays above every cohort grade. I delete the first freeze files and freeze once more. Seeds use 64 random bits. The fingerprint file records the NumPy version. Variant B is a parameter variant, not an independently designed generator. Mass-null of a field is dropped from family 8, because it has no legitimate twin.
- 2026-12-03 twin design (M2). Observed rows keep the exact `canon.FIELDS` schema (id, status, manager_id, department, title, privileged). Grade, location, hire date and tenure live only in latent twin state. Relocation is a latent-only legitimate class. Family 8 means a valid-value remap or a mass-null of a nullable field inside this schema. Widening FIELDS needs its own ADR. NumPy is added (one `SeedSequence` stream each for population, routine, plans, corruption). Faults act on observed rows only and persist until a modeled repair. Truth labels go to a separate module and file that the observation path never imports. Family 7 (partial, duplicate, replay) reuses the mock HR fault kinds. Hidden seeds: a script draws at least 3 seeds and 2 generator variants, stores them in `var/hidden/` (git-ignored, mode 0600), and commits only SHA-256 fingerprints and the config hash to `docs/evidence/freeze/`. The same author makes and evaluates the seeds, so the fingerprint proves the seeds did not change after outcomes. It does not blind anyone. Test-split generation refuses to run when the seed does not match the committed fingerprint.
- 2026-12-03 identity, second part. Migration 0005 adds `ns_has_recommendation` (SECURITY DEFINER). The `ns_release` login asks it whether a current recommendation from another subject exists. That login still cannot read `audit_log`. Migration 0004 makes a pulled batch `uncertain` on exposure (it matches its operation, as the TLA+ model requires). Threat model is `docs/threat-model/threat-model.md` (supersedes the outline).
- 2026-12-03 identity design. Keycloak 26.8.2 runs rootless (dev mode, H2, 127.0.0.1:8180), so tokens come from a real provider in one integration test. All other auth tests use locally signed RS256 tokens. Library: PyJWT with cryptography. A token carries `tenant`, `domains`, and realm roles `reviewer` or `approver`. Tenant, roles and the reviewer name come only from a verified token (issuer, audience, expiry, signature, `alg` pinned to RS256). Separation of duties: a reviewer records a recommendation (audit row `review_recommend` with batch, version and digest). An approver approves only if a recommendation from a different subject matches the current version and digest and is not older than a set age. Approve and reject go through `nullshift.auth.release` wrappers. The kernel keeps its string `reviewer` parameter. Limit: direct callers of the kernel with the `ns_release` login skip these checks, so only the service may hold that login.
- 2026-12-03 M1c done: see ADR-0011 and ADR-0012. Safety matrix rows for delivery pass with zero unapproved ledger effects.
- 2026-12-03 M1c design (ADR-0011). Publisher, reconciler and gateway have no direct write rights on batch, operation, outbox or domain pointers. They call `SECURITY DEFINER` functions (owner `ns_owner`, still under forced row security). Each function checks the fencing token in SQL. The publisher still cannot `SELECT` batch. A release view function returns the manifest only for batches with an outbox row. `ns_release` is limited to the edge held -> approved, rejected, superseded by a restrictive policy (closes a direct-publication bypass found in review). The reconciler loses its direct right to move `reconciled_generation`. New role `ns_gateway` (created by `scripts/pg/pg.sh roles`). Operation IDs are uuid5 of (tenant, target, release, action). Only an authenticated 200 receipt or a readback sets CONFIRMED. A crash after ATTEMPTED becomes UNCERTAIN at the next claim. No automatic resend after UNCERTAIN. An unexposed approval that expires leaves the domain stuck until manual recovery (revocation ADR covers this).

- 2026-12-03 M1b design: canonical form is NDJSON, `candidate_digest` is the manifest digest, ingestion may seal and assessment may hold through row policies, approve needs a clean manifest. Details in `docs/adr/0010-ingestion-seal-and-canonical-form.md`. Migration 0002 is additive.

- 2026-12-03 backfill, second pass. The first PLAN.md used a guessed syntax because the convention section was not in `CONTRIBUTING.md` or `CONTRIBUTING.md`. The section now exists (identical in both files). I rewrote the plan to it. Component ids are unchanged. I added ids to every task.
- Order studied: code and layout (`find`, `git ls-files`), then `git log` (2 commits, both bootstrap), then `Progress.md` and `docs/plan-detail.md`, then README text last.
- The working tree holds uncommitted M1a work: `scripts/`, `migrations/`, `src/`, `tests/`, `formal/`, `pyproject.toml`, `uv.lock`. `git log` does not show it. I verified each `[x]` against the files, and by running them: `uv run pytest tests` collected 38 tests and the last full run passed all 38. `formal/run.sh` passed with TLC.
- `Progress.md` still says no application code exists. That is stale. I will update it when the current task ends.
- No task is `[~]` now. `{#cp-mutation}` finished: 11 of 11 mutations detected. The first survivor was "lock batch before domain". My first lock-order mutation swapped the order in the shared helper, so every path kept the same order and no deadlock is possible. That mutation changes nothing that matters (an equivalent mutant). I decided to replace it with a mutation where approve and reject use opposite orders, then rerun the script.
- No `[!]` tasks. I found no evidence for any other item, so every other item stays `[ ]`.
- `{#cp-conformance}` is `[x]` with a limit. The reference model is hand-written. It does not replay TLC traces. A later task may replace it.
- The M1a scope narrowed from the old plan: the first migration holds tenant, domain, batch, decision, outbox and audit tables. Manifest, lease and receipt tables come with later components. This is why `{#cp-leases}` is open.
- 2026-12-03: The owner removed `{#boot-review}` (named external review). Reason: the reviewer tool was used at every milestone and each result is recorded under `docs/review/`. The task and its card entry are gone. The bootstrap component keeps its five finished tasks.
- Components stay at 9. Formal modeling lives in `{#control-plane}`. Observability and performance live in `{#assurance-scale}`.

- 2026-12-04 1M benchmark with extended limits (owner decisions, written before the code). (1) RSS cap stays 8 GiB for the sum of the benchmark and both mock processes. (2) The run stops when MemAvailable falls under 1 GiB (it was 1.5 GiB). (3) There is no wall-clock limit. The old 60-minute limit is removed. (4) A stall check replaces it: stop only if no stage or page makes progress for 30 minutes. A paused run never counts as stalled. (5) Pause and resume: a pause file `var/bench.pause`, checked between pages of rows and between stages. No SIGSTOP, because a frozen process would break the publisher lease and the timeouts. (6) The host must be idle for the run. Section 9 of `docs/plan-detail.md` says 10 GiB and 60 minutes. The 1M run is therefore an EXTENDED-LIMIT run and every report labels it so. It is never the section 9 condition. (7) Design: a run ID names the database, the work folder and a state file (mode 0600, atomic write) in `var/bench/<run-id>/`. The database is the truth for which stage is done (batch state, assessment, decision, operation, reconciled generation), the state file adds digests, timings and the mock service secrets. A resume re-checks both and refuses if they disagree. A resume never publishes twice: the publisher claims by batch and operation ID, and only a `NOT_SENT` operation is ever sent. The mock HR keeps its rows in memory, so a resume replays the earlier generations to keep generation numbers equal. The mock IGA ledger is a SQLite file in the run folder and survives a crash.
- 2026-12-04 1M result (recorded after the run). Run `m1m-20261204` finished `ok` under the extended limits. Peak RSS sum 3.6 GiB, 2,015 s active time, publish 1,928 s in the mock IGA. The mock processes start only when a stage needs them, and the HR request body streams: both were added to the design above to cut memory. The pause and resume path ran at 1k and 10k and did not run in the 1M run. Sparse deltas ran at 10k and 100k after a `--delta` flag was added. Three tenants were not run (the script has no multi-tenant mode). Cleanup rule: only a run with status `ok` removes its database and folder.
- 2026-12-04 Board materials ({#boot-board}, owner order, written before the files). (1) Purpose: information only, the board decides nothing. Tone: formal and measured with a technical layer. (2) Files in `docs/board/`: a 12-slide deck with speaker notes, a 4 to 6 page brief, a one-page summary, a question sheet, a README and `fact-check.md`. (3) Truth rule: every number comes from a file in the repository, is checked again before use, and is listed in `fact-check.md`. No cost, date, customer or market figure is invented. (4) The deck says plainly that the 95 percent fault-day recall target was not met (67.0 percent at a 1 percent hold budget, 86.0 percent at 5 percent, synthetic data), and that the 1M run is one extended-limit run against a mock IGA. (5) The materials ask for no decision. Next steps appear as options.
