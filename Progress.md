# Progress.md

Updated: 2026-12-03. Phase: bootstrap (M0). State: READY, waiting for START.

## Verified (see docs/evidence/bootstrap-probes.md)

- Repo: local git initialized on `main`. `origin` = private empty `vchhikara/nullshift`. Nothing pushed.
- Host: 12 CPUs, 15 GiB RAM, Python 3.14.4, uv, Node 22, OpenJDK 25. No root, no Docker/Podman.
- PostgreSQL 18.6 runs rootless from the Ubuntu package. RLS with a non-owner role fails closed (0 rows without tenant context).
- TLA+ `tla2tools.jar` 1.7.4 runs on OpenJDK 25.
- Candidate Python stack resolves on 3.14 (dry run only, not installed).

## Files created

`CONTRIBUTING.md`, `CONTRIBUTING.md`, `README.md`, `PLAN.md`, `docs/plan-detail.md`, `Progress.md`, `.gitignore`, `config/nullshift.example.toml`, `docs/adr/0001..0008`, `docs/threat-model/outline.md`, `docs/review/architecture-redteam.md`, `docs/evidence/bootstrap-probes.md`.

## Not done / not verified

- No application code, tests, migrations or benchmarks exist. No test has run.
- Wheel import health, licenses and advisories of the Python stack. Keycloak on Java 25. midPoint release and legal position. MySQL comparison.

## Next unblocked work (after START)

M1a in `docs/plan-detail.md` section 4 (component {#control-plane} in `PLAN.md`).

## Decisions

All ADRs are Proposed.
