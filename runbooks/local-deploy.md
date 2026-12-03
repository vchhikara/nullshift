# Local deploy, test and upgrade (SRE-05)

All commands run from the repository root. There is no container. Every process runs as the current non-root user.

```bash
scripts/pg/pg.sh install   # once: unpack PostgreSQL 18.6 without root
scripts/pg/pg.sh init      # once: create the cluster, roles and secrets in var/secrets (it calls `roles`)
scripts/pg/pg.sh start
uv sync
uv run pytest tests        # the test fixture creates a database and runs the migrations itself
```

To migrate a database by hand, set `NS_DB_URL` to the SQLAlchemy URL of the `ns_owner` login (password in `var/secrets/ns_owner`, never in a file in git). Then run `uv run alembic upgrade head`.

Upgrade: stop the writers, take a backup (`backup-restore.md`), run the upgrade, run the tests.
Rollback: every migration has a `downgrade`. On 2026-12-03 a scratch database went `upgrade head`, `downgrade -1`, `upgrade head`, `downgrade base`, `upgrade head` without error. This ran on an empty database only. With data in the tables, restore the backup into a new database instead.
Check telemetry: logs use `nullshift.obs.JsonFormatter`. See `telemetry.md`.
