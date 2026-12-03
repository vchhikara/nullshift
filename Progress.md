# Progress.md

Updated: 2026-12-03. Owner wrote START. Milestones M1a and M1b are done. Next: M1c (release and delivery), then M2 and later.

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
