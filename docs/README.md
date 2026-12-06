# Documentation index

Start with the [top-level README](../README.md). This page lists every document group and says who needs it.

## For people who review batches

| Document | Content |
|---|---|
| [operator-guide.md](operator-guide.md) | The two review screens, how to read a batch, how to decide |
| [glossary.md](glossary.md) | Every hard word in plain language |

## For operators

| Document | Content |
|---|---|
| [../runbooks/README.md](../runbooks/README.md) | One page per task and per alert |
| [../runbooks/deployment.md](../runbooks/deployment.md) | Install as user services, upgrade, roll back, and what a real deployment must change |
| [../runbooks/failure-drills.md](../runbooks/failure-drills.md) | Practice database, sign-in and IGA failures |
| [../deploy/env.example](../deploy/env.example) | Every setting, with a comment |

## For developers

| Document | Content |
|---|---|
| [safety-invariant.md](safety-invariant.md) | The safety invariant: the rules every change must keep true |
| [../PLAN.md](../PLAN.md) | The component map and the task list |
| [../Progress.md](../Progress.md) | Where the work stands and how to resume |
| [plan-detail.md](plan-detail.md) | Decision list, requirement-to-test map (section 8), acceptance scope |
| [adr/](adr/) | Architecture decisions, one file each (ADR-0001 to ADR-0014) |
| [threat-model/threat-model.md](threat-model/threat-model.md) | Threats T1 to T22 and the control for each (T21 CSRF, T22 session fixation) |

## Evidence

Evidence files record what was run, what was seen, and what is only inferred. Labels: proposed, measured, verified, inferred, vendor claim.

| Folder or file | Content |
|---|---|
| [evidence/production-readiness.md](evidence/production-readiness.md) | The latest full test sweep: commands, counts, defects, gaps and the go or no-go statement |
| [evidence/perf/](evidence/perf/README.md) | Workload runs (1k to 100k rows), backup timing, HTTP load |
| [evidence/supply/](evidence/supply/README.md) | Dependency audits, licenses, SBOM |
| [evidence/production-references.md](evidence/production-references.md) | Study of Keycloak production mode |
| [evidence/real-iga-blocked.md](evidence/real-iga-blocked.md) | Why no real IGA product was tested |
| [evidence/keycloak-rootless.md](evidence/keycloak-rootless.md) | How Keycloak runs without root |
| [evidence/rune-ui-look.md](evidence/rune-ui-look.md) | What the Rust screen looked like, keyboard and contrast checks |
| [review/](review/) | Review records, the gap register and the red-team notes |

## Tests

| Command | What it covers |
|---|---|
| `uv run pytest tests -q` | Python suites, real PostgreSQL, separate mock HR and mock IGA processes |
| `(cd ui-rs && cargo test)` | Rust screen. Start the stack first (`scripts/dev.sh start`) |
| `uv run python scripts/mutation_check.py` | Breaks one safety rule at a time. The tests must fail each time |
| `uv run python scripts/mutation_check_rust.py` | The same for the Rust screen |
| `uv run python benchmarks/run_tier.py 100000` | One workload run |
| `uv run python benchmarks/http_load.py URL` | Load check of one screen |
