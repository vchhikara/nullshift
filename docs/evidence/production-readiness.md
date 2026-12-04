# Production readiness report (2026-12-04)

Evidence labels: **measured** (a command ran here and the result is below), **verified** (a test proves it), **inferred**, **proposed**, **vendor claim**. Zero failures in a finite test run is not a universal proof. Each result below holds for the tests that ran, on one computer, with synthetic data.

## Go or no-go

- **Go** for a supervised trial on one host with synthetic data. The safety rules held under every test, drill and mutation that ran.
- **No-go** for real identity data. Fix the "must change" list in [runbooks/deployment.md](../../runbooks/deployment.md) first. The largest items: TLS for the Rust screen, Keycloak in production mode (never run here), secret storage, a first-model command for a new tenant, and a test against a real IGA (not possible here).

## Commands run and exact results

| Command | Result |
|---|---|
| `uv run pytest tests -q` (stack up) | 592 passed, 1 skipped in 281 s. The skip needs private seeds (`tests/sim/test_integrity_measured.py`). |
| `the local tools folder/bin/check` | Python steps PASS (types, pytest 295 s, lint). The two `cargo-test` steps FAIL. Cause: the check runs the Python suite first, and that suite rebuilds the Keycloak realm, so the live Rust test `session_ends_and_the_page_says_so` gets `invalid_grant`. Run alone after `scripts/dev.sh start`, it passes. |
| `cargo test --no-fail-fast` in `ui-rs/` (right after `dev.sh start`) | 49 passed, 0 failed, 2 ignored (the LAN tests). Suites: 4, 14 (lib), 1, 18 (hermetic), 12. |
| `cargo clippy --all-targets -- -D warnings`, `cargo fmt --check` | clean |
| `uv run ruff check scripts tests src`, `uv run mypy` | clean, 61 source files |
| `TLA_JAR=.tools/tla/tla2tools.jar formal/run.sh` | model passes (41425 states generated, 10980 distinct, no error). The four bug variants are each detected. The model has no lease renewal, so migration 0008 is covered by tests and mutations only. |
| `uv run python scripts/mutation_check_rust.py` | 15 of 15 detected |
| `uv run python -u scripts/mutation_check.py` (Keycloak stopped, 4 jobs) | 81 of 81 detected (preflight: all 81 apply. Control run with no change: pass. The three lease-renewal detections were run again alone and detected again). Time: about 70 min with 4 jobs |
| `pip-audit`, `cargo-audit` | 52 Python packages and 112 crates, no known vulnerability. See [supply](supply/README.md) |
| `detect-secrets` (tree and history) | only fixtures, digests and file-name strings |
| Real systemd user-unit drill (`scripts/install.sh --enable`, curls, restart, database stop and start, `kill -9`, backup unit, `--uninstall`) | passed after three fixes (see defects 14, 15 and 17). Units removed, database stopped, dev stack restored. |
| Load: `benchmarks/http_load.py` (50 and 300 clients) | only 200 and 503 answers, no crash. The Rust screen refused 107 requests at 300 clients with 503 and `Retry-After`. Python `/readyz` p99 745 ms at 300 clients. File in [perf](perf/). |
| 100k-row workload after the lease fix | one batch confirmed, none refused (233.6 s with shared CPU) |

Test counts by suite (593 collected, which is 592 passed plus 1 skipped): sre 196, ing 86, gov 69, opsml 68, safety 67, sec 39, sto 25, sim 21, ml 12, qa 9, perf 1. Rust: 4 (rules) + 14 (lib) + 1 (expiry) + 18 (hermetic) + 12 (live) = 49 passed, 2 LAN tests ignored in the default run and passed in the LAN run.

Earlier mutation records: the "38 of 38" run (2026-12-03 07:12) is older than both files that caused defect 16 (the path code in `training/artifact.py`, 19:12, and `tests/opsml/test_adaptation.py`, 19:25). So that run is not affected by defect 16. No other full mutation count was recorded between those times.

## Coverage

- Python, in-process, branch coverage (`uv run --with coverage`): **85%** of 3159 statements. The run happened before the last test additions. Programs that the tests start as separate processes (`worker.py`, `review/__main__.py`, `gateway/*`) show about 0% because the tool does not follow child processes. Their behavior is tested by process tests. `ops.py` shows 55%.
- Rust: **not measured**. No llvm tools are installed and the sweep did not add rustup components.

## Defects found and fixed (each reproduced first)

1. Huge page number gave a 500. Fixed: input bounds.
2. Deeply nested JSON gave a 500. Fixed.
3. Huge version or assessment number gave a 500. Fixed.
4. A NUL byte in a digest gave a 500. Fixed.
5. A form that is not UTF-8 gave a 500. Fixed.
6. No limit on the body size. Fixed: `NS_MAX_BODY_BYTES`.
7. A negative assessment number was accepted. Fixed.
8. Migration downgrades 0002, 0003 and 0006 left grants and a function text behind. Fixed. Test: `tests/sre/test_migrations.py`.
9. A bad `NS_LOG_LEVEL` crashed with a traceback. Fixed: `config.log_level`.
10. A delivery longer than the 30 s lease lost its lease and the 100k run was refused. Fixed: migration 0008 and a heartbeat. A stale token or an expired lease still fails.
11. The Python screen showed raw internal names. Fixed: plain labels.
12. `var/` had open modes (0775, 0664). Fixed: 0700 and 0600.
13. `rotate_secret.sh` gave the wrong exit code on bad usage. A stale unused example config was deleted.
14. `Requires=` on the database unit stopped the review app when the database stopped, and did not start it again. Fixed: `Wants=`.
15. `install.sh --uninstall` left `nullshift-postgres` running. Fixed.
16. The first Python mutation run of this sweep gave false detections. The runner copied the source to a place where the code could not find `docs/` and `var/`, so an unmodified copy failed an unrelated test and every mutation looked detected. Found because the same unrelated test was the first failure of many mutations. Fixed: the copy keeps the repository layout, and a control run with no change must pass before the run starts. Preflight, INVALID verdicts and serial re-runs of timing-based detections were added at the same time.
17. Docs showed wrong outputs (Rust `/readyz` body, status with the database down, exit code of a refused start). Fixed after running each command.

Test assertions that changed (recorded as requirement changes): in `tests/sre/test_review_ui.py` one assertion now reads `"<td>Approved</td>" in page and "decision_approve" not in page` because the screen shows plain words. One fixture digest changed from `"x"*64` to `"e"*64` because the digest check now requires hex. No test was weakened to pass.

## Production gaps fixed in this sweep

Config validation with one clear refusal message. Health and readiness endpoints. JSON logs with request id. Graceful shutdown. Body size limit. Session cap in the Rust screen. Backup with checksums, modes, pruning and a verify command. Lease renewal. Deploy files, install script and a deployment runbook with rollback. Failure drills. Production mode of the realm script. Operator guide, glossary, docs index.

## Gaps that remain

| Gap | Why | Owner action |
|---|---|---|
| Rust screen has no TLS | tiny_http serves plain HTTP | Put a TLS proxy in front, set `NS_UI_SECURE=1` |
| Keycloak production mode never run | no production Keycloak here | Run one with an external database and https. Use `NS_REALM_PRODUCTION=1` |
| Sessions live in memory, no refresh token | not built | Accept re-sign-in after restart or build storage |
| No per-client rate limit on the Python screen | not built | Rate limit at the proxy |
| No command to train and promote a first model for a new tenant | not built | Decide and build. Until then new tenants stay blocked (fail closed) |
| API-03, GOV-06, STO-01, STO-04 | not built, see [section 8](../plan-detail.md) | Owner decision on scope |
| Backup is not encrypted, no WAL archive, no replica | out of scope here | Use an encrypted disk, plan point-in-time recovery |
| A hung delivery keeps its lease while the heartbeat runs | by design, the lease protects against a second sender | No alert exists for a long lease. Add one to `deploy/alerts.yml` |
| Rust coverage not measured | no llvm tools | Install `llvm-tools` and run `cargo llvm-cov` |
| No test against a real IGA, no second machine, no real certificate authority, no real full disk, no power cut | not possible here | Test in the target environment |

## What cannot be proven here

Visual check of the two screens: the page text of the list and detail pages was read by script in loopback mode earlier in the sweep (plain words confirmed, `tests/sre/test_labels.py`). The final LAN-mode run could not repeat the scripted sign-in, and the browser window was hidden, so a screenshot failed (timeout). The signed-out pages of both screens were read as text in the in-app browser (both show "You are signed out" and a sign-in link). A person must look at both screens once in a browser.

LAN checks after the sweep: `scripts/lan_check.sh` ALL PASS. `cargo test --test lan -- --ignored` 2 passed. The `ns_publisher` role has no BYPASSRLS. No scratch database is left.


No OCI runtime exists, so no container was built. TLS was tested only with a test certificate. Keycloak ran in dev mode. The IGA is a mock process. Finite tests cannot prove that no defect remains.
