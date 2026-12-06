## What changed and why

<!-- Short, plain sentences. Link the issue. -->

## Safety check

- [ ] The [safety invariant](docs/safety-invariant.md) still holds.
- [ ] No test was weakened or removed to make this pass.
- [ ] A change to a safety rule has a test that fails without it.

## Commands run

<!-- Paste the commands and the result lines. -->

- [ ] `uv run pytest tests`
- [ ] `uv run ruff check scripts tests src` and `uv run mypy`
- [ ] `cargo test`, `cargo clippy` and `cargo fmt --check` (only if `ui-rs/` changed)

## Not verified

<!-- Say what you did not check. -->
