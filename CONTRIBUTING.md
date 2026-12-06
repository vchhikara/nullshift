# Contributing to NullShift

Thank you for your interest. NullShift is a private admission controller for HR identity changes. Read the [safety invariant](docs/safety-invariant.md) before you change any code. Every change must keep it true.

## Before you start

- Open an issue for a larger change and describe the problem first.
- Read [PLAN.md](PLAN.md) (component map), [docs/plan-detail.md](docs/plan-detail.md) (decisions and requirement-to-test map) and [Progress.md](Progress.md) (state and results).
- Report a security problem in private. See [SECURITY.md](SECURITY.md).
- Follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up

Needs Linux, Python 3.14, [uv](https://docs.astral.sh/uv/), Rust (for `ui-rs/`) and Java (for the TLA+ check). PostgreSQL 18 runs rootless from `scripts/pg/pg.sh`.

```bash
scripts/pg/pg.sh install
scripts/pg/pg.sh init
scripts/pg/pg.sh start
uv sync
```

## Check your change

Run all of these from the repository root.

```bash
uv run pytest tests
uv run ruff check scripts tests src
uv run mypy
```

For the Rust review screen, run these from `ui-rs/`:

```bash
cargo test
cargo clippy --all-targets -- -D warnings
cargo fmt --check
```

To see the review screen with demo data, run `scripts/dev.sh start --ui` and open http://127.0.0.1:8500/batches. See [runbooks/review-launch.md](runbooks/review-launch.md).

## Rules for changes

- Keep changes small and in scope. One source of truth for each fact.
- Tests use a real PostgreSQL database. Mock HR and mock IGA run as separate HTTP processes. No SQLite substitute.
- Never weaken a test to make it pass. If a test fails, find the cause.
- A change to a safety rule needs a test that fails without it. Run `uv run python scripts/mutation_check.py <name>` for the rule. The full run takes about three hours.
- The detector files (`src/nullshift/detect/`, `src/nullshift/impact/`, `src/nullshift/twin/policy.py`) are frozen. A change needs a dated decision in `PLAN.md` and a new freeze with `scripts/freeze_detector.py`.
- Evidence results are labeled: proposed, measured, verified, inferred or vendor claim. State what was measured and on what data.
- Secrets never enter source, logs, artifacts or commits. Run `detect-secrets` before a commit that adds configuration.
- Update the result and status in `docs/plan-detail.md` only with real test results.

## Commits and pull requests

- Write commit messages in short, plain sentences. Say what changed and why.
- Link the issue and list the commands you ran with their results in the pull request.

## License

By contributing you agree that your work is released under the [MIT License](LICENSE).
