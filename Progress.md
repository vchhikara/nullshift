# Progress.md

Updated: 2026-12-03. Owner wrote START. Milestones M1a, M1b and M1c are done. Next: identity-security (OIDC), then M2 twin, M3 detection, M4 review, M5 scale.

## Verified on 2026-12-03 (commands run from the repo root)

| Command | Result |
|---|---|
| `scripts/pg/pg.sh install` | Package checksums matched. PostgreSQL 18.6 unpacked without root. |
| `scripts/pg/pg.sh init` and `start` | Database created. Seven roles with random passwords in `var/secrets/` (mode 600). |
| `uv run pytest tests` | 38 passed (23 isolation, 14 kernel, 1 model conformance) on real PostgreSQL. |
| `uv run ruff check scripts tests src` | All checks passed. |
| `uv run mypy` (strict, `src/`) | No issues in 3 files. |
| `formal/run.sh` | TLC: 75 distinct states, no error. With the domain check removed, TLC reports `NoTwoReleasesFromOneBase` violated. |
| `uv run python scripts/mutation_check.py` | 11 of 11 breakages detected. |

## M1b results (2026-12-03, repo root)

| Command | Result |
|---|---|
| `uv run pytest tests` | 110 passed (63 in `tests/ing`) on real PostgreSQL and a separate mock HR process |
| `uv run ruff check scripts tests src` and `uv run mypy` | clean |
| `TLA_JAR="$PWD/.tools/tla/tla2tools.jar" formal/run.sh` | 75 distinct states, no error. Bug variant still detected. The jar path must be absolute. |
| `uv run python scripts/mutation_check.py` | 25 of 25 detected (11 old, 14 new ingestion mutations) |

M1b design record: `docs/adr/0010-ingestion-seal-and-canonical-form.md`.

Mandatory safety matrix rows covered so far: missing page, wrong generation, inconsistent manifest, duplicate conflicting part, incomplete snapshot (no deletion implied), absent employee in incomplete snapshot, malformed tombstone, invalid graph with held and unapprovable batch, tamper after seal (artifact bytes, missing file, manifest text, part row), crash before and after artifact finalize and database commit, wrong tenant artifact. Not yet: everything that needs delivery (see M1c).

Notes and limits of M1b:
- Disk full is an injected ENOSPC. No real full disk. No restore-mismatch test.
- Canonical form is NDJSON. Parquet and Arrow history is not written. Polars does the diff and graph checks.
- Mock HR faults: missing page, conflicting duplicate, replay of an old generation, reorder, 5xx, slow, unpinned cursor, lying digest, wrong manifest counts, duplicate row.
- Mock HR part bodies are deterministic (same request, same bytes), so a retry seals idempotently.
- Not done for ING: mapping and schema evolution, ID reuse or merge and split policy, late-correction replay test, decompression bomb test (compressed parts are refused outright).
- A mutation that removed only one of two digest checks survived. The two checks are redundant on purpose. The mutation now removes both.
- The old isolation test assumed ingestion had no UPDATE right. ADR-0010 gives ingestion and assessment a narrow UPDATE. I changed that test to assert the same outcome (a held batch never changes) and added checks for the new edges. This is a requirement change, not a weaker test.
- Reverse API Engineer and REA were not used for M1b. The mock HR is our own contract, so there is no external application to study. M1c has no external target either. Reason recorded here per CONTRIBUTING.md.

## What exists

- Rootless database scripts: `scripts/pg/`.
- Migration 0001: tenants, domains, batches, decisions, outbox, audit log, per-process roles, forced row security, transition guards.
- Release kernel: `src/nullshift/control/release.py` (approve, reject, supersede).
- TLA+ model: `formal/`.
- Tests: `tests/sto/`, `tests/gov/`, `tests/ing/`. Mutation script: `scripts/mutation_check.py`.
- Migration 0002, artifact store `src/nullshift/artifacts/`, ingestion `src/nullshift/ingest/`, mock HR `services/mock_hr/`.

## Not done or not verified

- The reviewer name is a plain string. Real login (OIDC) is not built.
- Conformance test uses a hand-written reference model. It does not replay TLC traces.
- Model covers held batches only. Delivery, leases and uncertain delivery are not modeled.
- Not built: outbox publisher, pull gateway, mock IGA, leases, detectors, twin, UI, benchmarks, backup and restore.
- No license, advisory scan or SBOM yet. A named external review has not happened (one external review is recorded).
- Python 3.14 runs with the GIL on. No load or performance test has run.

## Decisions in this period

- Outbox gained `domain_id` and a unique key on (tenant, domain, release generation) as a second guard against two releases from one base.
- The first lock-order mutation changed nothing that matters (all paths kept one order). I replaced it with a mutation where approve and reject use opposite orders. The suite detects that.
- `PLAN.md` follows the plan convention. Old detail is in `docs/plan-detail.md`.

## Next unblocked work

1. M1c: publisher with operation IDs, pull gateway, mock IGA, full safety test list.
2. Then M2 (twin), M3 (detection), M4 (review), M5 (scale), in `PLAN.md` order.


- Publisher must call `verify_sealed` and send only the bytes it returns. Add an end-to-end test: tamper after approve, then zero mock IGA effects.
- Replace the admin shortcut in `Env.release` (`tests/ing/test_seal.py`) with the real reconciler.
- Migration 0003 (additive): fix `manifest_guard` (use `IF NOT FOUND THEN RAISE` and `IS DISTINCT FROM`).
- `TLA_JAR` must be an absolute path.
- Mutation script takes about 15 min. Run it in the background.

## M1c results (2026-12-03, repo root)

| Command | Result |
|---|---|
| `scripts/pg/pg.sh roles` | Creates the new `ns_gateway` role on an existing cluster (run once). |
| `uv run pytest tests` | 180 passed (31 in `tests/safety`, 36 in `tests/gov/test_delivery_schema.py`) |
| `uv run ruff check scripts tests src` and `uv run mypy` | clean |
| `TLA_JAR="$PWD/.tools/tla/tla2tools.jar" formal/run.sh` | 10980 distinct states, no error. Four bug variants detected (domain check, fencing, readback, resend). |
| `uv run python -u scripts/mutation_check.py` | 38 of 38 detected (25 old, 13 delivery). After the reviewer fix a 39th (activation digest check) was run alone: detected. |

Design record: `docs/adr/0011-delivery-leases-fencing-and-functions.md`. Urgent revocation (design only): `docs/adr/0012-urgent-revocation.md`.

Built: migration 0003, `src/nullshift/delivery/` (publisher, reconciler, target client), `src/nullshift/gateway/` (own process), `services/mock_iga/` (own process, own SQLite ledger, oracle credential), `tests/delfix.py`, `tests/igafix.py`, `tests/gwfix.py`.

Not done or not verified in M1c:
- Dead-letter queue and manual-recovery tooling. Rebase of a dependent delta after rejection.
- Connector capability declarations (API-03). Rate limits and payload limits on gateway and mock IGA (API-04).
- Urgent revocation code. An approval that expires before first exposure leaves the domain stuck (ADR-0011 limits, ADR-0012 point 7).
- Conformance test still uses a hand-written model, not TLC traces.
- The IGA readback MAC key is shared with the mock. Real target receipts are not studied. Stock IGA test stays BLOCKED (B5).
- Real login (OIDC), reviewer roles and tenant-from-token are not built (GOV-07, SEC-02 part). Reverse API Engineer and REA were not used: our own mock contracts need no external tool (same reason as `docs/evidence/m1b-tool-use.md`).
- No load test. Gateway tests ran with 3 rows per page only.

Hand-over to the next milestone: after `git pull`, run `scripts/pg/pg.sh roles` once. Mutation script needs more than 45 minutes now (a name filter works: `uv run python -u scripts/mutation_check.py "<part of name>"`). Start with PLAN.md component {#identity-security}. If Keycloak cannot run rootless, record the exact evidence and build the tenant-from-token and authorization layer against signed test tokens.

Reviewer review of M1c (open items, put first in the next brief):
1. DONE: `ns_gw_activate` now takes the verified digest and refuses a mismatch before exposure (test `test_manifest_row_and_manifest_text_must_agree_before_exposure`, mutation added).
2. DONE (test `test_rotation_serves_the_next_tenant_when_the_first_has_new_work`, mutation `publisher does not rotate the starting tenant` detected): the fairness test does not tell rotation from no rotation. After run 1 reconcile tenant A, approve a new batch for A, assert run 2 serves B. Add a mutation `k = 0`. Until then the GOV-04 "rotation" wording is unverified.
3. DONE (`model_invariants` in tests/delfix.py, called from `clean()` and the pull tests; migration 0004 sets a pulled batch to `uncertain` on exposure so it agrees with its operation): encode model invariants (`OpMatchesState`, `ReconciledOnlyWithEffect`, `NotSentMeansNothingSent`) as SQL checks inside `clean()` in `tests/safety/test_push_delivery.py`. Make model and code agree for pull operations.
4. DONE (mock IGA oracle now returns `ts` for apply_log): oracle `unapproved_effects` should also require apply time after `decision.decided_at`.
5. CHECKED: the test already ends with `pytest.raises(Refused)` and `clean(rig)`, no change needed: `test_partial_import_goes_to_manual_recovery` ends with a call and no assertion. Add one.

### Task 1 results (new work period, 2026-12-03)
`uv run pytest tests`: 182 passed. ruff and mypy clean. TLA+ OK, 4 bug variants detected. Mutation `rotate` alone: detected. The full mutation run was not repeated.

## M1d results: identity and security (2026-12-03, repo root)

| Command | Result |
|---|---|
| `uv run pytest tests` | 211 passed (Keycloak was running, so the 3 `tests/sec/test_keycloak.py` tests ran, not skipped). They skip when Keycloak is down. |
| `uv run ruff check scripts tests src migrations deploy`, `uv run mypy` | clean |
| New mutations, each run alone: self-approval, stale approval, token scope, approver role, token audience, and the rerun activation-digest mutation | all 6 detected (an algorithm-pin mutation was dropped: equivalent mutant, PyJWT refuses `none` and HS256 itself) |
| `detect-secrets scan` on the new files | no findings |
| `pip-audit` (44 pinned packages), SBOM, licenses | `docs/evidence/supply/` (no known flaws today) |


Keycloak 26.8.2 runs rootless on Java 25 (dev mode, 127.0.0.1:8180, files in `.tools/keycloak-dl`, admin password in `var/secrets/kcadmin`). It was stopped at the end of the work period. Start: `cd .tools/keycloak-dl/keycloak-26.8.2 && KC_BOOTSTRAP_ADMIN_USERNAME=admin KC_BOOTSTRAP_ADMIN_PASSWORD="$(cat ../../../var/secrets/kcadmin)" bin/kc.sh start-dev --http-host=127.0.0.1 --http-port=8180`.

Not done or not verified in M1d:
- Quorum policy and emergency revocation (GOV-07 part). Threat T20.
- No HTTP release API yet: the wrappers are library calls. T16 (direct use of the `ns_release` login) is open.
- Dev-mode Keycloak only (HTTP, H2, password grant). No PKCE flow, no TLS.
- Advisory scan is a point-in-time result. named external review ({#boot-review}) is open.
- Full mutation run (about 45 files-minutes plus) not repeated after M1d: only the new and touched mutations ran alone.

Next: PLAN.md component {#twin} (M2): `docs/plan-detail.md` sections 9 and 10 (frozen scope, hidden seeds committed before tests). Read `knowledge/engineering` twin and data requirements first.

## M2 results: synthetic twin (2026-12-03, repo root)

The first freeze was void: the reviewer found separable matched pairs and a head-move bug. I fixed the generator, deleted the first fingerprints (no hidden outcome had been seen) and froze again. Decision is in PLAN.md.

| Command | Result |
|---|---|
| `uv run pytest tests/sim` | 19 passed (see full run below) |
| `uv run ruff check scripts tests src migrations deploy`, `uv run mypy` | clean |
| `uv run python scripts/freeze_hidden.py` | 7 hidden configs, `docs/evidence/freeze/fingerprints.json`, `var/hidden/seeds.json` (0600) |
| 10k tenant, 730 days, one run | 70 s wall time |

Built: `src/nullshift/twin/` (config, policy, org, faults, feed, truth, scenario, freeze), `scripts/freeze_hidden.py`, `tests/sim/`. NumPy and SciPy added. Rates: `fault_rate` 0.05 per family per day, `legit_rate` 0.06.

Not done or not verified in M2:
- `docs/evidence/supply/` (pip-audit, SBOM) not rerun after adding numpy and scipy.
- Seeds exist only in `var/hidden/` of this checkout (not in git). The same author drew them and will evaluate them. The fingerprints prove no change after outcomes, nothing more.
- No test runs a hidden config. I ran the first hidden config for one day by hand.
- Any edit under `src/nullshift/twin/` (except `freeze.py`) fails the generator hash test. A change needs a dated entry and a new freeze.
- Integrity faults (family 7) have labels with a `mock_fault` name. A harness must set that fault on the mock HR. The twin does not do it.
- Variant B only changes rates and span. It is not an independently designed generator.
- No legitimate twin for mass status, graph corruption and acquisition. Gradual episodes have no profile.
- Counts were checked on dev seeds only (days 575-729, 1000 people). Hidden counts are projected, not measured.
- 100k tier not generated.

Next: PLAN.md component {#detection} (M3): `src/nullshift/detect/`, `src/nullshift/impact/`, `tests/ml/`.


## M3 results: detection (2026-12-03, repo root)

State: READY for M4 ({#review-adapt}). All 5 detection tasks in PLAN.md are `[x]`.

| Command | Result |
|---|---|
| `uv run pytest tests/ml` | 12 passed in `tests/ml` (includes 2 impact tests against the mock IGA process). Full suite: 239 passed, 3 skipped (Keycloak down) |
| `uv run python scripts/eval_detect.py development|test docs/evidence/detect/*.json` | dev, test (5 dev seeds), hidden A, B, 10k run once with the frozen detector |
| `uv run python scripts/freeze_detector.py` | `docs/evidence/detect/freeze.json`, tested by `tests/ml/test_detect.py` |
| pip-audit and SBOM rerun | 51 entries, no known flaws; SBOM 52 components |

Built: `src/nullshift/detect/{features,plans,bank}.py`, `src/nullshift/impact/evaluate.py`, `scripts/eval_detect.py`, `scripts/freeze_detector.py`, `tests/ml/`. scikit-learn added. Headline numbers and limits: `docs/evidence/detect/README.md`.

Findings to keep in mind:
- Complete policy at the 1 % budget: realized false holds 5 of 284 on test (1.8 %), fault-day recall 250 of 358. The 95 % severe recall target is not met at a 1 % budget. Day-level recall at 95 % needs a normal hold rate near 18 %.
- Mismatch and policy features stay zero on matched pairs by design. Volume, concentration, unseen categories and plan digests carry the signal.
- Plan digests matched 14 of 24 plans on days 0-574. Unmatched plans do not explain anything (held).
- Integrity and graph corruption are caught by deterministic rules, not the ML.

Not done or not verified in M3:
- statsmodels, count overdispersion models (negative binomial) and sparse cohort pooling are not built. Only empirical tails with pooling to all days.
- Role and entitlement effects are predicted from the policy only. The mock IGA has no role model.
- The 95 % recall target for the complete policy, 25 instances per family in every hidden group, no human reviewer timing.
- Isolation Forest result varies with its seed (250 to 258 of 358 at 1 %).
- Section 9 shortfalls: hidden normal days 385 under 500, correlated_org 22 under 25, integrity recall inferred. The forest seed changed from per-seed to 0 after the first test run (258 to 250 of 358). See the PLAN.md decision. A later work period must add hidden seeds and re-freeze before any claim of target met.
- Detector tuning used development days of the same 5 dev seeds that later supplied the test split. Hidden configs are the only fresh holdout.

Next: M4 {#review-adapt} (`src/nullshift/review/**`, `src/nullshift/training/**`, `tests/opsml/`), then M5 {#assurance-scale}.
