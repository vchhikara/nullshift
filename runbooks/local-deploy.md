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
Rollback: every migration has a `downgrade`. `tests/sre/test_migrations.py` goes down one step at a time to the empty base and up again, and checks that each step restores exactly the schema (tables, columns, rights, functions, policies) of the revision below. It also checks that the steps after 0006 keep all rows. Two limits: downgrading 0006 drops the `assessment` table with its rows, and downgrading 0001 drops everything. With data you need, restore the backup into a new database instead (`backup-restore.md`).
Check telemetry: logs use `nullshift.obs.JsonFormatter`. See `telemetry.md`.
