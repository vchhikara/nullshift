# Bootstrap probes (2026-12-03)

All probes were disposable. They ran in the session scratchpad. No project code existed. Evidence level: environment fact or documented behavior. None is an NullShift result.

## Host (observed)

| Item | Value |
|---|---|
| OS | Linux 7.0.0-44-generic, Ubuntu 26.04 ("resolute"), x86_64 |
| CPU / RAM / disk | 12 logical CPUs, 15 GiB RAM (about 9 GiB available at probe time), 194 GiB free on `/` |
| Python | 3.14.4 system, uv 0.12.9, pip 26.2.1 |
| Other runtimes | Node v22.22.1, OpenJDK 25.0.5.1, git 2.53.0, gh 2.106.0 |
| Missing | docker, podman, psql/postgres (system), duckdb CLI, mysqld |
| Privilege | `sudo -n` requires interactive authentication. No root install. |
| Network | HTTPS to PyPI, Maven Central, GitHub and `archive.ubuntu.com` works. |

Consequence: no OCI container runtime exists on this host. Requirement SRE-05 (nonroot OCI deployment) is conditional until a rootless runtime is available. Local deployment uses user-level processes.

## Repository state (observed)

- `<repo>` had no `.git`. It held `the original project brief` and `knowledge/` only.
- `gh` is logged in as `vchhikara`. `vchhikara/nullshift` exists, is PRIVATE and is empty (`isEmpty: true`). No divergent remote work exists.
- Local `git init` done. `origin` set to the private repo URL. Nothing was pushed.

## PostgreSQL without root (observed)

1. `apt-get download postgresql-18 postgresql-client-18` (version 18.6-0ubuntu0.26.04.1) worked without root.
2. `dpkg -x` into a scratch directory, then `LD_LIBRARY_PATH` to the extracted libraries. `postgres --version` printed 18.6. `ldd` showed no missing library.
3. `initdb`, `pg_ctl start` on `127.0.0.1:54329` with Unix sockets disabled worked. A Unix socket path inside the scratchpad failed (107-byte limit).
4. RLS probe: role `app_rt` (NOLOGIN, not owner, no BYPASSRLS), table with `FORCE ROW LEVEL SECURITY` and a policy on `current_setting('app.tenant', true)`.
   - With `app.tenant='a'`: 1 row visible (tenant a).
   - With the setting reset: 0 rows visible (fail closed).
5. Server stopped cleanly.

Not verified: durability settings, WAL archiving, extensions, performance, concurrency, `pg_basebackup` restore.

## Documented behavior (official docs through official documentation, `/websites/postgresql`)

- Superusers and roles with `BYPASSRLS` always bypass RLS. Table owners bypass RLS unless `FORCE ROW LEVEL SECURITY` is set. `NOBYPASSRLS` is the default.
- `pg_dump` sets `row_security=off` by default. Superusers and table owners bypass RLS during dump.
- MySQL docs search (`/websites/dev_mysql_doc`) returned view `SQL SECURITY DEFINER/INVOKER` material and no `CREATE POLICY` construct. Inference only: MySQL has no native row policy. Re-check on the exact MySQL version before the ADR is final.

## Python stack resolution (observed, dry run, Python 3.14, no install)

`uv pip install --dry-run` resolved 65 packages. Notable versions: fastapi 0.165.0, pydantic 2.14.4, sqlalchemy 2.1.9, alembic 1.20.1, psycopg 3.3.9, psycopg-pool 3.3.3, polars 2.2.0, pyarrow 26.0.1, duckdb 2.0.1, numpy 2.5.5, scipy 1.18.1, statsmodels 0.15.0, scikit-learn 1.9.1, hypothesis 6.170.27, pytest 9.2.0, ruff 0.17.6, mypy 2.4.1, authlib 1.9.11, opentelemetry-sdk 1.45.3, prometheus-client 0.26.0.

Install and import check (observed, scratch venv, Python 3.14.4 with GIL enabled): all 22 modules imported without error (fastapi, pydantic, uvicorn, psycopg, psycopg_pool, sqlalchemy, alembic, polars, pyarrow, pyarrow.parquet, duckdb, numpy, scipy, statsmodels, sklearn, hypothesis, pytest, httpx, authlib, jinja2, opentelemetry.sdk, prometheus_client).

Not verified: package licenses, advisories, behavior under load. Task for M1 (SEC-05).

## Other tool facts

- TLA+ `tla2tools.jar` v1.7.4 downloaded from `github.com/tlaplus/tlaplus` releases (2.27 MB). `java -cp tla2tools.jar tlc2.TLC -h` runs on OpenJDK 25. A trivial three-state spec ran on OpenJDK 25: TLC generated 3 states and reported `Deadlock reached` (expected: the spec has terminal states). This shows the checker runs. No NullShift spec was checked yet.
- Keycloak: GitHub reports license Apache-2.0. Latest release tag 26.8.2. Not installed. Java 25 compatibility not verified.
- midPoint (`Evolveum/midpoint`): code licensed EUPL-1.2 or later (copyleft). Documentation is CC BY-NC-ND 4.0. Latest tag seen: `v4.12.0devel` (a development tag). No stable release was identified. The stock-connector path stays unverified.

## Architecture research tools

| Tool | Path | Version observed | Status |
|---|---|---|---|
| Reverse API Engineer (`reverse-api-engineer`) | `the Reverse API Engineer usage notes`, CLI `~/.local/bin/reverse-api-engineer` | installed CLI crashes at startup | Broken, see below |

Reverse API Engineer fault: the installed tool (venv `~/.local/share/uv/tools/reverse-api-engineer`, Python 3.12) fails with `ModuleNotFoundError: No module named 'rich.markdown'`. The venv has `rich 15.0.0`, which has no `markdown` module. A fresh disposable venv (`reverse-api-engineer` 0.17.0 plus `rich<15`) runs. `--version` gives 0.17.0. `agent --dry-run --json` returns `config_invalid` because Chrome remote debugging is off and provider `chrome-remote` is selected. The `--headless` option avoids this check. The user installation was not changed. Suggested repair for the owner: `uv tool install --reinstall reverse-api-engineer --with "rich<15"`.

Applicability in the bootstrap phase: no studied target had a running HTTP surface that needs capture, and no permitted binary needed decompilation. Planned studies, with the tool for each, are in `docs/plan-detail.md` section "Architecture studies".

## Reviewer and helper

