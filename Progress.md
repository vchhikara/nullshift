# Progress.md

Updated: 2026-12-05 (outside gap review, wave 1, first section below). Milestones M1a to M5 are built and pushed. The stock IGA test (B5) stays blocked. The 1M-row run finished on 2026-12-04 under extended limits (see the section below). Since M5: one-command launcher, browser sign-in (OIDC code flow with PKCE), JSON routes under `/api` (now with a state filter and a decision log), and the Rust Rune UI as a full reviewer application (`ui-rs/`, ADR-0014, PLAN.md {#rev-rune-ui} and {#rev-rune-app}): plain labels and glossary, search, sort, paging, confirmation with exact digest and version, decision log, session-ended page, light and narrow layouts, keyboard and contrast checks. Look and limits: `docs/evidence/rune-ui-look.md`. Placeholder names in the demo: see "Placeholder names" below. LAN mode (opt-in, `scripts/dev.sh start --lan`): see the section "LAN mode" below. Open: a service loop, lease renewal.
## Public release preparation (2026-12-06)

State: history rewritten with a noreply author identity. Internal working files and tool wording are removed from every commit and from the current files. Added: MIT license, CONTRIBUTING.md, CODE_OF_CONDUCT.md, SECURITY.md, issue and pull request templates, `docs/safety-invariant.md`, logo and banner in `docs/assets/`. Commit hashes in older text refer to the history before the rewrite. Verification results: see the commit that follows this section.

## Review UI finish and redesign (2026-12-06, not merged, not pushed)

State: the Rust review UI has an Account and help page (`/account`), a held-batch count on the Batches menu item, and Approved and Rejected tiles on the decision log. Cards, tiles, tables, chips, filters, the glossary and the notice cards follow generated designs for the batch list, decision log, glossary, notice pages and account page: square 4 px corners, hairline borders, flat cards, mono labels, a blue accent line under the wordmark. The approved layout is kept. Copy is rewritten on Home, the refusal and not-found notices, the score sentence and the Account page. Every safety sentence keeps its meaning: the two-person rule, "a different person with the approver role must now approve", "Nothing was recorded", "Nothing changed", "a rank, not a probability", the sealed digest and the fail-closed rules.

One Python change: `/api/log` also returns `counts` (decisions per verdict, one grouped query) for the new tiles. Test: `tests/sre/test_browser_login.py::test_api_state_filter_and_decision_log` asserts it.

Gap list: the review API has batch list, batch detail, decision log and the three actions. Model, promotion, training, eligibility and audit views need new read routes. The proposed routes are written in `docs/plan-detail.md` for the owner to decide. A tenant switch needs no route.

Commands run and results (stack from the main checkout, started without `--ui`, `ns-ui` stopped): `cargo test` passed (ns-rules 4, ns-ui lib 22, expiry 1, hermetic 20, live 12, LAN 2 ignored). `cargo clippy --all-targets -- -D warnings` and `cargo fmt --check` clean. `ruff check src tests`, `mypy`, and `tests/sre/test_browser_login.py`, `test_api_contract.py`, `test_review_negative.py` pass. The full Python suite was not run.

Visual check: the signed-in pages of rita and alan were saved through the real login and the real stack, then opened in headless Chromium at 375, 768 and 1280 px, light and dark. No horizontal overflow in 30 views (iframe check at the three widths). Cropped screenshots were read for the batch list, detail, log, glossary, account, not-found notice and Home. Two defects found and fixed: the drawer shadow showed at the left edge on narrow screens, and the notice card gained padding on phones.

Look (final): the brand palette is dropped. The UI uses neutral system-style colors (light gray page, white cards, near-black text, one blue for actions and links) with fixed state colors for held, approved and rejected. The logo mark sits in a rounded tile beside the name in the menu, the top bar and the sign-in pages, and is the page icon (inlined as a `data:` image, so the CSP gains `img-src data:`). Cards are solid with soft shadows and no outlines or colored edges. The menu, top bar and decision bar are translucent glass with a solid fallback when transparency is reduced. Buttons and menu items press down at once and release with a spring easing. Type uses rem sizes with tracking by size. No small uppercase labels remain. No Inter, SF Pro or Apple system font names are in any font stack. The contrast unit test passes for every pair.

Not done, not verified:
- The pages were saved as static files, so links, the theme button and the drawer script were not clicked in a live browser. Keyboard focus is covered by the contrast unit test only.
- The Approved and Rejected tiles showed 0 in the saved pages because the running review app is the build from the main checkout without the new `counts` key. The Python test covers the key.
- The refusal and stale-page notices were not captured on screen.
- The full Python suite was not run.

## Review UI rebuilt to the approved mockup (2026-12-06, lead and UI work)

State: the Rust review UI follows the mockup the owner approved: Home, Batches, Batch detail, Decision log, Glossary and the notice pages. Light and dark theme (system setting plus a switch, choice stored in the browser only), collapsible sidebar, top bar and drawer under 1024 px, stacked tables under 640 px, sticky decision bar on phones, 44 px targets. Merged to `main` by fast-forward (40077d2) and pushed. Only `ui-rs/` changed.

Review fixes before the merge (the lead found these in the diff):
- Failed decisions lost the plain sentences "Nothing was recorded" and "Nothing changed". Restored on every refusal and stale notice.
- Test assertions had been weakened in `live.rs`. Restored.
- The detail page lost "It is a rank, not a probability." Restored.
- The page after Recommend lost "A different person with the approver role must now approve". Restored.
- One inline script (theme and menu toggle) runs under a Content Security Policy that allows it by SHA-256 hash and has no `unsafe-inline` for scripts. The owner accepted this. `hermetic.rs` asserts it.
- A new test checks that the names of fired router checks never reach the detail page.

Commands run and results (run by the lead, stack up from the main checkout, `ns-ui` stopped): `cargo fmt --check` clean, `cargo clippy --workspace --all-targets -- -D warnings` clean, `cargo test`: ns-rules 4, ns-ui lib 22, expiry 1, hermetic 18, live 12 passed. The 2 LAN tests stay ignored (they need LAN mode).

Not verified:
- A signed-in browser check on the real stack with demo data. The UI stream checked sample pages at 375, 768, 1280 and 1920 px in light and dark. The lead did not sign in.
- The LAN tests.
- Menu badge and Approved/Rejected log tiles are not built.
- The old label "Recommend approval" stays.

## Router closed out and merged (2026-12-06, lead)

State: router v2 is locked by the owner with one accepted missed mapping day (config 12, day 636). It is merged to `main` by fast-forward (6c821d1). No migration. No frozen detector file changed. Old artifacts without a router key still load and keep the budget rule (`tests/opsml/test_router.py::test_old_artifact_without_router_keeps_budget_rule` and `test_router_v1_artifact_still_loads_and_names_its_checks`). The names of the fired checks go to the audit log (event `router_fired`) and never into `assessment.evidence`, so the review screens do not show them.

Commands run and results:
- `uv run python scripts/mutation_check.py router`: 4 of 4 detected. `... n_priv`: 1 of 1 detected. Baseline and control passed.
- `uv run pytest tests -q` with Keycloak up: 815 passed, 2 skipped (a long memory test and a private-seed test), 12 min 8 s.
- `ruff check scripts tests src`, `mypy`: clean. Rust: `cargo clippy --all-targets -- -D warnings`, `cargo fmt --check`, `cargo test` (live tests included): pass.
- Demo stack restarted from `main`. After the merge, `cargo test` in `ui-rs/` (live tests included, `ns-ui` stopped, stack started without `--ui`) passed on the merged code. A first run failed only because `ns-ui` held port 8500.

Not done, not verified:
- The full mutation run (about 3 hours, keeps Keycloak down). Run it after the demo.
- Independent blinding. Both fresh draws are same-operator and spent. Variant B has 3 tuning configs.
- The margin rule gives margin 0 when the tuning folds separate perfectly. The mapping check shipped with no margin. A fix needs a third fresh draw and a second mapping signal.
- The demo champion model still runs the old rule until it is rebuilt with router v2.
- Real HR data. All numbers are synthetic.
- The G3 soak memory ramp, and platform items G2, G5 and G7.

Next: the owner approves the UI design (mobile, dark mode) in the mockup stream. Then the UI stream builds it in `ui-rs/ns-ui/src/`. The lead reviews, tests, merges and restarts the demo. The handoff `docs/plan-detail.md` is superseded by this section.

## Router version 2 and the second fresh draw (2026-12-06, PLAN.md {#rev-router-priv})

State: owner reopened the lock for the 5 missed privileged exposure days. Router v2 (commit 8a964ed): each check has a `family`, privileged_exposure gets a second check on `n_priv` (12/151). Old v1 artifacts load. New fresh draw by commit-reveal (hash in `docs/evidence/router-fresh2-commitment.txt`, commit 218c280, seeds in `var/hidden/router-fresh2-seeds.json`, mode 0600). One check ran (live and stream scored from the same records, 14 configs, none blocked).

Result: privileged_exposure 148 of 148 caught. FAILED the pass rule: mapping_change 128 of 129 (config 12, day 636), on live and stream. Other families 100%. Union false holds 11.3% live, 6.8% stream (1,100 normal days). Tuning before and after (live): 9.4% to 10.9%. Evidence: `docs/evidence/detect/router-fresh2-live.json`, `router-fresh2-stream.json`.

Limits: tuning has 10 variant A and 3 variant B configs, so variant B is thin. The mapping check has the same censoring the old privileged check had. Draw is same-operator, not independently blinded. Mutation entry "router drops the n_priv privileged check" NOT RUN. `tests/opsml`, `tests/safety`, `tests/ml` pass (248). Not run: `tests/sim`, `qa`, `sec`, `sre`, Rust UI.

Next: owner decides on the mapping_change miss (a second independent mapping check needs another new draw), then run the mutation entry (`scripts/mutation_check.py n_priv`, Keycloak stopped).

## Family router (2026-12-06, PLAN.md {#rev-router}, {#rev-router-fresh})

State: router built and tested. The fresh-draw check RAN once and FAILED: privileged_exposure 149 of 154 fault days (5 missed), the other five families 100%, union false holds 13.0% on 1,060 normal days (mapping check 8.1%). Evidence `docs/evidence/detect/router-fresh-live.json`. The seed list was restored from a side stream copy (SHA-256 equals the commitment). Stream half not scored separately. The fresh draw is used: no tuning on it. The hidden draw was not touched. No refreeze was needed (no change in `detect/`, `impact/`, `twin/policy.py`).

Built: `training/artifact.py` `params["router"]` (version 1, `ROUTER_V1`): per family one signal and a normal-day exceedance rate, p = (1 + count of calibration normals >= x) / (n + 1), fires at p <= alpha, rounding goes toward more holds. Any fired check holds. Old artifacts (no key) keep the budget rule. `load()` refits and rejects changed cuts. `review/assess.py` writes `audit_log` event `router_fired` (no UI, no evidence field). Scripts: `router_collect.py`, `router_analyze.py`. Margin rule: leave-one-config-out in rate space (PLAN decisions 2026-12-06).

Figures (13 tuning configs, 1,017 normal days, synthetic, in-sample with selection among 25 signals):
- Stream features: router union false holds 4.2%, shared score with the same margins 21.0%. These rates failed on the live path (mapping check fired on 8 of 90 normal days of one config), so they were replaced.
- Live features (the serving path): router union 9.4% (bulk n_title 1.5%, correlated n_dept 2.2%, privileged score 1.5%, mass n_status 1.5%, mapping n_unseen 4.9%, graph rule 0.2%). One shared score with the same margins: 9.3%. The router does not lower false holds on the live path. It names the fired check. All 6 families: every tuning fault day caught (in-sample).
- Remaining miss risk about 1/(n+1) per family (0.7% at n=145). No threshold certifies 100%.

Checks run: `uv run ruff check scripts tests src` pass, `uv run mypy` pass, `uv run pytest tests/opsml tests/safety tests/ml` pass (220 plus 41, against the main checkout database), new `tests/opsml/test_router.py` (3). Tests changed: `test_artifact.py` (params has the router key), `test_adaptation.py` (the false-hold gate test clears the router). Mutation entries added (4, name prefix "router"): RUN 2026-12-06 with `uv run python scripts/mutation_check.py router` (Keycloak stopped), baseline and control passed, 4 of 4 detected. First failures: `test_adaptation.py::test_legitimate_drift_challenger_lowers_false_holds_and_keeps_severe_cases` (check never fires, hold ignores the checks), `test_router.py::test_router_holds_on_any_check_and_names_it` (drops the integrity rule), `test_router.py::test_changed_router_is_refused` (load skips the cut comparison). Log: `var/mut-router.txt`.

Not verified: fresh draw stream half, full suite (`tests/sim`, `qa`, `sec`, `sre` not run in this worktree), Keycloak or UI paths, mutation run, audit-log read restriction to trainers (insert tested, read policy not checked), real HR data.

LOCKED by the owner on 2026-12-06: the router stays as built and the 5 misses are accepted (PLAN.md decisions). Next: nothing open for the router except the owner's call on the privileged_exposure misses.


## Outside gap review, wave 1 (2026-12-05, PLAN.md {#rev-detail-fix}, {#rev-empty}, {#as-fresh})

State: wave 1 is done. Source: [docs/review/gap-register-2026-12-05.md](docs/review/gap-register-2026-12-05.md) (70 items, 63 Yes, 2 Partly, 5 No). Plan and rules: PLAN.md `## decisions`, entry 2026-12-05.

Fixed in wave 1:
- B1 to B4: real assessments open on both detail routes (probe returned HTTP 500 before). Old and new values show for the first 1,000 changes. Manager values show as keyed pseudonyms. The heading reads "What the detector found". The score text no longer says "out of 1".
- F12: an empty batch is assessed, held and marked "abstain".
- D3, D4: freshness is reported for each source. A source that never delivered raises `SourceNeverDelivered`. Label values are escaped in the metrics text. The assertion that expected -1 was replaced (requirement change).
- E2: runbook says `sealed`. B8, F10, F14 confirmed as Yes.
- ADR-0015 proposes saved scoring state for A1 to A6.

a helper use: three read-only or narrow jobs. One (E5) stopped correctly because `ns_training` cannot read `training_policy`. A fourth job is not needed in this wave.

Not done (next work period, in this order):
1. Safety wave, by the main stream: migration 0009 (C1 recommendation check in the trigger, E5 `ns_training_cap()`), C7 operation ID with the domain (check in-flight batches first), C5, C6, E6, E7, then mutation entries for the new rules.
2. After the owner answers ADR-0015: A1 to A6.
3. Owner decisions in one batch: D5, A4, F1 to F6, F11, E12, B7, C3, G4, G5, G7 (production part), F15, H2.
4. Small items for helper: B5, B6, B9, B10, C8, G6, G8 (disjoint files, one each).

Commands run: new tests `tests/safety/test_review_real_assessment.py` (3 passed), Rust `change_tests` (2 passed), `tests/sre/test_alerts.py`, `tests/sre/test_obs.py`, ruff, mypy, clippy, fmt. Full suite result: see the line below.
Full suite after wave 1: 601 passed, 13 skipped (Keycloak off, private seeds) in 462 s. Before wave 1: 596 passed.

## Outside gap review, finish phase and owner items (2026-12-05 and 2026-12-06)

State: all 49 items were worked in six streams and merged. The owner then removed F6 (synthetic data), and F11, F15, G3 and G5 were built in three more streams and merged into main (ADR-0017). Register: `docs/review/gap-register-2026-12-05.md`. Finish plan: `docs/plan-detail.md`.

| Command | Result |
|---|---|
| `uv run pytest tests -q` (after the merge of all branches) | run 1: 796 passed, 8 failed. Cause: encryption on by default and test helpers that start workers without a key, plus one per-database count. Fixed in tests only. Run 2: 803 passed, 1 failed (soak test counted other tests' batches). Fixed. Run 3 result is in `Progress.md` below or the commit log |
| `formal/run.sh` (TLA+) | all checks passed (before the last merges, model unchanged) |
| `uv run ruff check scripts tests src`, `uv run mypy` | clean |
| `cargo test`, clippy, fmt in `ui-rs/` | passed, live tests included (before the last merges, UI unchanged) |
| `scripts/mutation_check.py` | NOT complete. The run was stopped at 35 of about 115 (all detected) because the F11 and F15 refreeze changes the code it tests. A new full run is needed |

Not verified or open:
- F1 to F4: no target reached. F11 and F15 gave no measured gain (fresh draw 949 to 964 of 1,443 complete-policy recall, tuning 931 to 905).
- G3 item 3: the 30 minute soak FAILS the 10 percent memory rule (worker memory 1.70 times the value at 5 minutes). Cause not found. Next: profile the worker heap, or run workers under `MemoryMax` of 1 GiB.
- G5: a key on the same host is not a KMS and a store under the same Unix user is not WORM.
- Saved models and the dev demo need a refit after the F11 and F15 refreeze (`dev_seed.py --rebuild` was run on the merged main).
- Not done: a full mutation run on the merged main.

Next: run `uv run python scripts/mutation_check.py` (stop Keycloak first, about 3 hours on a busy host), then refit saved models. Continue in a new work period.

## Outside gap review, safety wave (2026-12-05, PLAN.md {#rd-gap-fixes}, {#rev-cap}, {#rev-elig-fix})

Done (uncommitted until the full suite below passes): C1 and E5, E6, E7 (migration 0009), C7 (domain in `op_id`, stored operation ID wins for in-flight batches), C6 (migration 0010: the reconciler reads back `manual_recovery` batches. A matching readback reconciles. Worker setting `NS_MANUAL_AFTER`, default 10). New mutation entries: 11 (run `scripts/mutation_check.py` with Keycloak stopped, about 70 minutes, not run yet). Requirement changes in tests: default batch state in the ops rig is `reconciled`, the audit count ignores `review_recommend`, the sec fixture opts out of the fixture recommendation, privileges golden has `ns_training_cap()` and `MANUAL -> CONFIRMED` is a legal operation edge.
Open: C5 (needs an ADR first, see PLAN.md decisions), A1 to A6 (ADR-0015), E2, E8, E9, small items B5, B6, B9, B10, C8, G6, G8, owner items.

## 1M benchmark (2026-12-04, PLAN.md {#as-1m})

State: done. The 1M full-snapshot tier finished `ok` under EXTENDED limits (8 GiB RSS, 1 GiB MemAvailable, no time limit, 30-minute stall check). Section 9 sets 10 GiB and 60 minutes, and the owner replaced those limits for this run, so the result is labeled an extended-limit run. Details: `docs/evidence/perf/README.md`.

| Command | Result |
|---|---|
| `uv run python benchmarks/run_tier.py 1000000 --run-id m1m-20261204` | ok, 2,015 s, peak RSS sum 3.6 GiB, ledger equals diff (1,000,000 and 10,000 effects, one apply each) |
| `uv run python benchmarks/run_tier.py 100000` (new script) | ok, 202 s, peak 655 MiB |
| 1k and 10k, 3 runs each | all ok, medians in the README |
| `uv run pytest tests/perf` | 12 passed in 182 s (final code, idle host): pause 2x33 s at 10k, kill -9 at six points, crash before send (blocked, never resent), changed data refused, guard stop and resume, stall unit test |

Built: pause file, checkpoints, resume, guards, `--pause/--resume/--status/--clean`, `runbooks/run-a-long-benchmark.md`. One bug found and fixed (stall signal watched the wrong folder).

Sparse deltas ran at 10k and 100k (`--delta`, ledger equals the diff). Not done: three concurrent tenants (the script has no multi-tenant mode). Pause and resume did not run inside the 1M run. Real HR data, a real IGA and other hardware are not covered.

Next: Continue in a new work period. Candidates: a delta and multi-tenant mode for the script, a real-target test.

## Production sweep (2026-12-04, PLAN.md {#as-prod-sweep})

State: the sweep is done. The full report with every command, count and defect is [docs/evidence/production-readiness.md](docs/evidence/production-readiness.md). Go for a supervised single-host trial with synthetic data. No-go for real identity data until the "must change" list in `runbooks/deployment.md` is done.

| Command | Result |
|---|---|
| `uv run pytest tests -q` | 592 passed, 1 skipped |
| `cargo test` in `ui-rs/` (right after `dev.sh start`) | 49 passed, 2 ignored |
| ruff, mypy, clippy, fmt | clean |
| `formal/run.sh` | model passes, 4 bug variants detected |
| `scripts/mutation_check_rust.py` | 15 of 15 detected |
| `scripts/mutation_check.py` | 81 of 81 detected (preflight: all 81 apply. Control run with no change: pass. The three lease-renewal detections were run again alone and detected again). Time: about 70 min with 4 jobs |
| real systemd user-unit drill | passed after three fixes |

Defects fixed: 17 (list in the report). New: migration 0008 (lease renewal), backup CLI, config validation, health and readiness, plain labels on the Python screen, deploy files, failure drills, operator guide.

Known interaction: the Python suite rebuilds the Keycloak realm and changes the sign-in password. Run `scripts/dev.sh start` right before `cargo test`, and never run both at the same time. The expert check runs them in the wrong order, so its two `cargo-test` steps fail.

Next: the owner decides on the open gaps in the report (first-model command, TLS proxy, Keycloak production mode, API-03, GOV-06, STO-01, STO-04). Continue in a new work period for that work.

## Placeholder names (2026-12-04, PLAN.md {#rev-names})

The demo seed adds a fake `name` ("Sample Person NNNN", from a hash of the id) to each `changes` entry. Both review screens show "name (emp-code)" in the changes table and in the access-effects table, only when the evidence carries a valid name (1 to 40 characters of letters, digits, space, dot, hyphen, apostrophe). A bad value is dropped. Output is escaped. The real producer (`review/assess.py`) never emits `name`: `tests/safety/test_assessed_release.py` runs the real seal, hold and assess path and checks every key. The twin, `detect`, `impact` and frozen evidence are unchanged. `uv run python scripts/dev_seed.py --rebuild` drops and recreates `nullshift_dev` only. Screenshots: `docs/evidence/rune-ui/names-*.png`, copies in `docs/board/img/`.

| Command | Result |
|---|---|
| `uv run pytest tests -q` | 608 passed, 1 skipped (4 new in `tests/sre/test_review_names.py`, 1 new producer test) |
| `uv run ruff check scripts tests src`, `uv run mypy` | clean (mypy: 61 source files) |
| `cargo test` in `ui-rs/` | 4 + 17 + 1 + 18 + 12 passed, 2 LAN tests ignored. 3 new unit tests for names, 1 new live assertion |
| `cargo clippy --all-targets -- -D warnings`, `cargo fmt --check` | clean |

Not verified: the Python HTML page in a browser (the pytest checks cover its text), names in the LAN stack, a real HR feed with a name field (none exists). Found, not changed: the real producer writes `changes` entries with `removed` and no `fields`, and `review/app.py` reads `c["fields"]`. A real batch page may fail on that key. It was not reproduced here.

## LAN mode (2026-12-04, PLAN.md {#rev-lan}, ADR-0014 addendum)

`scripts/dev.sh start --lan` opens the Rust UI to other devices on the home network. It is opt-in. The default stays on 127.0.0.1. The address comes from the default route (here 192.168.1.9, only 10/8, 172.16/12 and 192.168/16 are accepted). Two listeners bind to that one address: the Rust UI (8500) and a filter proxy in front of Keycloak (8180, `src/nullshift/review/kc_gate.py`). The review app (8400), PostgreSQL and Keycloak itself stay on 127.0.0.1. The realm gets exact redirect and post-logout URIs for the LAN host (no wildcards). Cookies keep HttpOnly and SameSite=Lax and have no Secure flag, because the transport is HTTP.

Limits: HTTP sends the sign-in password and the session cookie in clear text on the LAN. Keycloak runs in dev mode. The filter refuses `/admin`, `/realms/master`, `/metrics`, `/health` and the password grant, but it is a dev tool and not a hardened gateway. Anyone on the LAN can reach the sign-in page.

| Command | Result |
|---|---|
| `uv run pytest tests -q` (default mode) | 404 passed, 1 skipped (42 are `tests/sre/test_kc_gate.py`) |
| `uv run ruff check scripts tests src`, `uv run mypy` | clean (mypy: 57 source files) |
| `cargo test` in `ui-rs/` (default mode) | 4 + 6 + 1 + 12 passed, 2 LAN tests ignored |
| `cargo clippy --all-targets -- -D warnings`, `cargo fmt --check` | clean |
| `scripts/dev.sh start --lan`, then `scripts/lan_check.sh` | ALL PASS: sign-in redirect and issuer use 192.168.1.9, wrong Host gives 421, admin and master realm paths give 403 (also with `--path-as-is`, encoded and double-slash forms), password grant gives 403, connects to 192.168.1.9:8400 and :54329 fail (curl exit 7), no port listens on 0.0.0.0 |
| `NS_LAN_IP=192.168.1.9 cargo test --test lan -- --ignored` | 2 passed: full login through the LAN address, logout URLs, Host check, admin block, closed ports |

Not verified: a second physical device (the checks ran on this computer against the LAN address), a browser on another device, other networks, IPv6, a full web-firewall review of the filter.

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

## M4 results: review and safe adaptation (2026-12-03, repo root)

State: code and tests done. Mutation run for the new rules is mostly NOT done (see below).

| Command | Result |
|---|---|
| `scripts/pg/pg.sh roles` (once, creates `ns_training` and its limits) | done |
| `uv run pytest tests/opsml tests/sre tests/sec` | 49 + 12 + sec tests passed (opsml: artifact 12, eligibility 37, adaptation 5, lifecycle 13) |
| `uv run pytest tests` (full) | 318 passed, 3 skipped (Keycloak down) in 285 s |
| `uv run ruff check scripts tests src migrations deploy`, `uv run mypy` | clean |
| Mutations run alone (`NS_MUT_PATHS="tests/opsml tests/sre tests/sec" uv run python -u scripts/mutation_check.py "<filter>"`) | detected 6 of 6 with filter "eligibility" (approver verifies, label delay, label status, batch state, rejected decision, later fault label). The other 24 M4 mutations in `scripts/mutation_check.py` were NOT run. The two old recommendation mutations were retargeted to `ns_review_ok` and were NOT rerun |


Changed behavior: `authz.recommend` and `authz.approve` now need an assessment id. `reject` needs the reviewer or approver role (a test found that any token role could reject once new roles existed; fixed). New token roles: `verifier`, `model_approver`.

OPEN SAFETY GAP (reviewer, 2026-12-03): the batch decision does not durably bind the model. `auth/release.approve` checks the assessment in one transaction and `kernel.approve` commits in another, so a promotion between them lets an approval land against a stale model. The `decision` row stores no assessment id. Nothing unapproved releases, but the CONTRIBUTING.md invariant on assessment and model versions is not yet true as built. Fix: migration 0007 adds `assessment_id` to `decision` and checks currency inside the kernel transaction with the pointer held, plus a race test (approve against promote). Also open: no production code creates assessments, builds evidence or records the gate (`ns_assessment_add`, `evidence.build`, `registry.record_gate` have only test callers), so `recommend` fails closed for real sealed batches.

Findings and limits (carry these into every claim):
- Fixture faults exist only in dev days 515-574 of seed 1001. The shadow window is the same 55 days (33 normal, 19 fault). It proves the mechanism, not a rate. Adaptation lowered false holds under a x2.5 volume drift (from 6 to a lower count, see test) and kept all 19 severe cases.
- Mislabelled fault days that reach the calibration set cut severe recall from 19 to 1 or 0. The gate caught this. Persistent-corruption exclusion is proven in the database view. The challenger check for it is weak because all faults lie in the evaluation window.
- Clean days from the evaluation window added to calibration also lowered recall (14 of 19), so the gate can refuse a clean challenger. Eligible days used in tests stop before day 515.
- The artifact is per tenant. It cannot reproduce the pooled 5-seed thresholds of `test-report.json` (the evaluator fits one forest per seed). I test parity against a direct fit with the same inputs.
- Memory-limit test fails at library import (OpenBLAS cannot allocate at 150 MB). It shows the limit bites, not a mid-training out-of-memory. No CPU or I/O quota. A training run during an approve is shown by a thread test (the approve ran while training was alive).
- The Keycloak test file was edited for the assessment argument. It was skipped (Keycloak down), so that edit is unrun.
- No UI service entry point (`__main__`), no browser login (PKCE), no model screen. Promotion is a library call with a token.
- M3 corrections 2 (sample shortfalls, new hidden seeds and freeze) and 3 (integrity recall) are still open: do them in M5.

Next: 0) close the open safety gap above and add a minimal assessment producer, shadow-to-gate function and one end-to-end test over mock HR (seal, assess, screen recommend and approve, publish, ledger effect), 1) run the 24 unrun M4 mutations and the 2 retargeted ones by filter and fix survivors, 2) full `uv run pytest tests`, 3) commit and push, 4) {#assurance-scale}: as-tiers (PERF-01..04), as-restore (STO/SRE-03), as-ops (SRE-01/02/05, QA-03, SEC-03), as-real-iga (blocked B5, record evidence), 5) hidden seeds and new freeze (`scripts/freeze_hidden.py`, dated decision).


## M5a results: decision binds the model, assessment step wired (2026-12-03, repo root)

State: {#rev-bind} and {#rev-wire} are done and pushed (commit a8c2cbe and later). All M4 mutations are run and detected and the Keycloak tests passed (see the M4 mutation paragraph below). {#assurance-scale} and the M3 corrections are NOT started.

| Command | Result |
|---|---|
| `uv run pytest tests` (before the e2e file existed) | 324 passed, 3 skipped (Keycloak down) in 222 s |
| `uv run pytest tests/safety/test_assessed_release.py` | 3 passed (seal, assess, recommend, approve, publish, ledger effect; no champion means no assessment; gate records result) |
| `uv run pytest tests/gov/test_decision_binds_model.py` | 5 passed |
| `uv run ruff check scripts tests src migrations deploy`, `uv run mypy` | clean |
| New mutations (filter "decision trigger") | detected: no lock on the pointer, trigger dropped, champion compare removed. A fourth mutation (trigger reads the pointer without tenant filter) SURVIVED and was removed from the list: row security already limits the read to the token tenant, so the filter is defense in depth and no test can observe it |

Built: migration 0007 (`decision.assessment_id`, check that an approve names one, trigger `ns_decision_bind` that locks `model_pointer FOR SHARE` and compares the assessment model, batch, version, digest, feature and policy version with the locked champion). `kernel.approve` and `auth.approve` pass the assessment id. `src/nullshift/review/assess.py` (`hold_and_assess`: holds a sealed batch, scores it with the champion, stores evidence through `ns_assessment_add`), `src/nullshift/training/gate.py` (`run_gate`: shadow compare, then `record_gate`). Tests fixtures now create assessments (`World.assessment` copies versions from the champion artifact).

Limits (carry into claims):
- The many-round race cannot see commit order. The two interleave tests (approve held open blocks promote, promote held open blocks approve) are the proof of the lock. The mutation that drops `FOR SHARE` is detected.
- The TLA+ model has no model pointer, so it was not changed. The model binding is proven by tests only, not by model checking.
- A direct decision insert by the owner role `nsadmin` needs `app.tenant` set, because the trigger reads the pointer under row security (the owner is subject to row security here).
- `assess(conn, store, tenant, batch_id)` re-scores a held batch. After any promotion or rollback every held batch has a stale assessment, and nothing calls `assess` by itself yet. A service loop must call it (open item for M5). If a promotion lands between the champion read and `ns_assessment_add`, the add refuses and the batch stays held until `assess` runs again. Both cases fail closed.
- `hold_and_assess` builds features from the base rows only (no earlier days), so history-based features (rare category moves) are weaker than in the twin runs. No plan records come from the HR client, so `plans` is empty. The assessment is advice. Every batch still waits for a human.
- No production caller yet runs `hold_and_assess` or `run_gate` from a service loop. They are library calls with a test caller (the e2e test).

M4 mutation run (2026-12-03): all 26 remaining M4 mutations and the 2 retargeted recommendation mutations were DETECTED (13 source, 13 SQL; suite paths `tests/opsml tests/sre tests/sec tests/gov`). With the 6 eligibility and 3 binding mutations, every M4 mutation is now run and detected. Keycloak 26.8.2 started rootless and its 3 tests passed (`tests/sec/test_keycloak.py`). Keycloak was stopped afterwards.

Next:
1. {#assurance-scale}: as-tiers (PERF-01..04: 1k, 10k, 100k rows, try 1M with a stage profile, record hardware limits), as-restore (backup, restore, compare target; STO and SRE-03), as-ops (logs, metrics, alerts, runbooks; SRE-01/02/05, QA-03, SEC-03), as-real-iga (blocked B5, follow the architecture-study workflow in CONTRIBUTING.md).
2. M3 corrections: more hidden seeds and a new freeze (`scripts/freeze_hidden.py`, dated PLAN.md decision first) for 500 hidden normal days and 25 correlated_org episodes. Integrity recall stays inferred. `src/nullshift/detect`, `impact`, `twin` stay untouched.
3. Full suite after the e2e and assess tests: 328 passed, 3 skipped (Keycloak down), ruff and mypy clean. Re-run at the end of your work.


## M3 corrections (2026-12-03)

State: M3 sample shortfalls closed. Detector files untouched, detector hash equals `docs/evidence/detect/freeze.json` (checked).

| What | Result |
|---|---|
| Second hidden draw | 14 configs (7 A, 7 B, 1000 people). `scripts/freeze_hidden_2.py draw`. Seeds in `var/hidden/seeds-2.json` (0600, not in git). Digests appended to `docs/evidence/freeze/fingerprints.json` because `twin/scenario.py::check_frozen` reads only that file |
| Counts (labels only, before scoring) | 754 normal test days, 1039 fault days, correlated_org 100 episodes (`hidden2-counts.json`) |
| Hidden run, once over all 14 configs | complete policy at 1 %: 4 of 754 false holds (0.53 %, CP 0.14-1.35 %), 696 of 1039 fault days held (67.0 %, CP 64.0-69.8 %). At 5 %: 42 false holds, 86.0 % recall. correlated_org 98 of 100 |
| Integrity recall (family 7) | MEASURED on mock faults: 112 of 112 labelled instances stop the seal (CP lower 96.8 %), `tests/sim/test_integrity_measured.py`. Dev seeds also pass |

Findings and limits:
- The 95 % recall target for the complete policy is NOT met at a 1 % budget (67.0 %). It needs about 24 % normal holds on this set.
- Reporting bug: run 1 keyed episodes by id only, so episode recall collapsed across configs. I fixed the key and ran the same command a second time. Day-level fields are identical in both files (script check). This is two executions of one configuration. Details in `docs/evidence/detect/README.md` and the PLAN.md addendum.
- Same author drew and evaluated the seeds. The fingerprints do not blind anyone.
- The same key bug undercounts episodes in all older M3 reports (old "correlated_org 22" was partly a counting error: 18 found in 3 old A configs by label count). Day-level numbers are fine. Old files not edited.
- Integrity: the dev-seed run is 41 of 41. The 112 instances are not independent trials. Outcome depends on the 5 mock fault kinds. Real HR faults beyond them are not covered.
- Hidden configs did not influence any detector change (none was made).
- The old hidden groups A, B and 10k were not run again.
- Not touched: {#assurance-scale} and the assess re-run caller (other stream).
- Full suite after these changes: 329 passed, 4 skipped (3 Keycloak down, 1 private-seed integrity run), in 243 s. Checks run: ruff (scripts tests src), mypy. Not run: TLA+ model, mutation script (no change to those areas).


## M5 results: assurance and scale (2026-12-03, repo root)


| Command | Result |
|---|---|
| `uv run pytest tests` | 341 passed, 4 skipped (3 Keycloak down, 1 private-seed run), 281 s |
| `uv run ruff check scripts tests src migrations deploy benchmarks`, `uv run mypy` | clean |
| `uv run python benchmarks/run_tier.py <rows>` | 1k, 10k, 100k ok. 1M not completed: a host-memory guard stopped it in stage seal before the section 9 condition |
| `detect-secrets` on tracked files except `knowledge/` and `uv.lock` | 4 files flagged, all false positives (paths, SHA-256 fingerprints, fake test tokens) |
| Not run | TLA+ model and mutation script (no change to those areas), Keycloak tests |

Built: `reassess_held` in `src/nullshift/review/assess.py` (two tests). `benchmarks/run_tier.py`, `tests/perf/test_tier_1k.py`, `docs/evidence/perf/`. `src/nullshift/ops.py` (backup, restore, artifact check, target compare), `tests/sre/test_restore.py`. `src/nullshift/obs/`, `deploy/alerts.yml`, `runbooks/`, `tests/sre/test_obs.py`, `test_alerts.py`. `docs/evidence/real-iga-blocked.md`. Section 8 of `docs/plan-detail.md` updated for the IDs touched.

Findings:
- 100k rows: seal plus assess about 3.6 s (cycle A). Publish takes 192 s, but NullShift uses 0.2 s CPU in it. The mock IGA waits (inferred: one ledger write per effect).
- Publisher lease TTL is 30 s with no renewal. In the 100k push the lease expired, the database refused the publisher's confirmation, and the reconciler confirmed by readback. One effect in the target. Safe, but slow targets move every release to the reconcile path. Open work, no code changed.
- Restore drill: the restored plane is one release behind the target, sends nothing by itself, and the independent oracle flags the lost release. The runbook says to compare before any worker starts.
- The Rig fixture champion has no stored artifact, so the restore test expects exactly that one missing digest.

Limits and skipped checks (carry into claims):
- 1M did not complete because of the host guard (about 3 GiB free, swap full, other stream). It says nothing about the code's own limit. Sparse deltas, three concurrent tenants, soak and stress were not run. The tiers ran several times while the instrumentation changed, so no percentile is claimed.
- The benchmark target is the mock IGA. Its apply cost does not carry to a real IGA.
- Backup and restore timing: 0.23 s and 0.57 s for a 100k-row run (small dump, 22 MB artifacts), `docs/evidence/perf/`. RPO is the age of the last backup (no WAL archive, no schedule). Resume after restore (inferred fail-closed through the digest check in `ack_proves_effect`) and disk-full restore are not tested. `ns_backup` password handling stays in `var/secrets`.
- Logs: the pipeline code has no logging calls yet, so there is no lifecycle trace through target receipt. No metrics endpoint, no OpenTelemetry. Alerts are a file that no live Prometheus loads. The uncertain-operation alert is not simulated in a test.
- No service loop calls `reassess_held` yet.
- Shared checkout: explicit `git add` paths used.

Next: a service loop (assess after promotion, publisher lease renewal, logging calls in the stages), an idle-host rerun of 1M, sparse delta and three-tenant runs, the owner's midPoint decision (B5).


## Launcher and browser sign-in (2026-12-03, work after M5)

State: Job 1 (launcher) and Job 2 (browser sign-in) are done. Job 3 (Rust Rune UI) is NOT started. It is the next work period's task (brief in the hand-over below).

| Command | Result |
|---|---|
| `scripts/dev.sh start` then `status` | database, Keycloak and review app all up. `/login` sent a real browser to the Keycloak page |
| `uv run pytest tests` (full) | 360 passed, 1 skipped, 1 failed (my new CSRF test counted audit rows of all tenants). I scoped it to one tenant. `tests/sre` rerun: 37 passed. The full suite was not rerun after that one-line test fix |
| `uv run pytest tests/sre/test_browser_keycloak.py` | 1 passed against real Keycloak (real PKCE code flow, real token, logout, code reuse refused) |
| `uv run ruff check scripts tests src migrations deploy benchmarks`, `uv run mypy` | clean |
| `detect-secrets scan` on new files | no findings |

Built: `src/nullshift/review/session.py` (PKCE, signed cookies, session table), `src/nullshift/review/app.py` (cookie or Bearer, CSRF on cookie POST, security headers, style, `/api/batches`, `/api/batches/{id}`, `POST /api/batches/{id}/{action}` Bearer only), `src/nullshift/review/__main__.py`, `scripts/dev.sh`, `scripts/dev_seed.py`, `runbooks/review-launch.md`, client `nullshift-ui` in `deploy/oidc/setup_realm.py` (redirect URIs for 8400 `/auth/callback` and 8500 `/callback`). Decisions are in PLAN.md (dated 2026-12-03).

Limits (carry into claims):
- Sessions live in process memory. A restart signs everyone out. No refresh token. Dev-mode Keycloak: HTTP, no TLS.
- The Keycloak tests rebuild the realm, so run `scripts/dev.sh start` again after them.
- I could not read the generated Keycloak password (permission rule), so I did not sign in to the real Keycloak page by hand. The screens were checked on a throwaway copy with a fake provider (`docs/evidence/review-ui-look.md`). No human study, no WCAG audit.
- The threat model file has no new row for the browser session (T13 text still applies). Add rows for CSRF and fixation in the next pass.


## Board materials (2026-12-04, PLAN.md {#boot-board})

Built in `docs/board/`: a 12-slide deck with speaker notes, a board brief (5 pages), a one-page summary, a 20-question sheet, `fact-check.md` and a README. Information only, no decision requested. Placeholder employee names exist only in the demo layer (`scripts/dev_seed.py`) and the two review screens. The frozen twin is unchanged.

Checks run: the Python suite (592 passed, 1 skipped), ruff and mypy clean, the deck validates and a script found no text overflow. Not done: the deck was never opened in PowerPoint or LibreOffice (no Impress on this computer), so the charts and arrows were not seen in a real renderer. Rust, mutation, model and scan numbers come from `docs/evidence/production-readiness.md` and were not rerun for the board files.

Next: open the deck once in PowerPoint and read the speaker notes. Continue in a new work period for any further work.
