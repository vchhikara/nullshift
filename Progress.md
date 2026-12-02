# Progress.md

Updated: 2026-12-03. Owner wrote START. Milestone M1a is done. Next: M1b (ingestion) and M1c (release and delivery).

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

## What exists

- Rootless database scripts: `scripts/pg/`.
- Migration 0001: tenants, domains, batches, decisions, outbox, audit log, per-process roles, forced row security, transition guards.
- Release kernel: `src/nullshift/control/release.py` (approve, reject, supersede).
- TLA+ model: `formal/`.
- Tests: `tests/sto/`, `tests/gov/`. Mutation script: `scripts/mutation_check.py`.

## Not done or not verified

- The reviewer name is a plain string. Real login (OIDC) is not built.
- Conformance test uses a hand-written reference model. It does not replay TLC traces.
- Model covers held batches only. Delivery, leases and uncertain delivery are not modeled.
- Not built: artifact store, mock HR, ingestion, outbox publisher, pull gateway, mock IGA, detectors, twin, UI, benchmarks, backup and restore.
- No license, advisory scan or SBOM yet. A named external review has not happened (one external review is recorded).
- Python 3.14 runs with the GIL on. No load or performance test has run.

## Decisions in this period

- Outbox gained `domain_id` and a unique key on (tenant, domain, release generation) as a second guard against two releases from one base.
- The first lock-order mutation changed nothing that matters (all paths kept one order). I replaced it with a mutation where approve and reject use opposite orders. The suite detects that.
- `PLAN.md` follows the plan convention. Old detail is in `docs/plan-detail.md`.

## Next unblocked work

1. M1b: write-once artifact store, mock HR service, seal and diff (`PLAN.md` component `{#ingestion}`).
2. M1c: publisher with operation IDs, pull gateway, mock IGA, full safety test list.
3. Fresh session is advised for M1b, per the owner's rule.
