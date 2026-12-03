# Local deploy, test and upgrade (SRE-05)

All commands run from the repository root. There is no container. Every process runs as the current non-root user.

```bash
scripts/pg/pg.sh install   # once: unpack PostgreSQL 18.6 without root
scripts/pg/pg.sh init      # once: create the cluster, roles and secrets in var/secrets
scripts/pg/pg.sh start
uv sync
uv run alembic upgrade head
uv run pytest tests
```

Upgrade: stop the writers, take a backup (`backup-restore.md`), run `uv run alembic upgrade head`, run the tests.
Rollback: restore the backup into a new database. Migrations are additive and have no down step.
Check telemetry: logs use `nullshift.obs.JsonFormatter`. See `telemetry.md`.
