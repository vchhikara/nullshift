# Restore to a point in time (G4)

Applies to a cluster started by `scripts/pg/pg.sh` after 2026-12-05 (it archives WAL to `var/wal-archive`, see `NS_PG_WAL`). A cluster that was already running keeps `archive_mode` off until its next restart. Restart it in a maintenance window to switch archiving on.

## Order (the database comes first, the artifacts second)

1. Stop the publisher, the reconciler, the worker and the review service.
2. Restore the database to the wanted time (below). The database says which artifacts must exist.
3. Restore or keep the artifact folder. Artifacts are written before the rows that name them, so an artifact folder newer than the database is safe. Extra files are harmless.
4. Run the digest check. It must print no `missing` and no `corrupt` item:

   ```bash
   uv run python scripts/verify_restore.py --db NAME --artifacts DIR --port PORT
   ```

5. Only then follow the target comparison steps in [backup-restore.md](backup-restore.md) (compare with the IGA ledger) before any worker starts.

## Restore the database

```bash
NS_PG_DATA=/new/dir scripts/pg/pg.sh basebackup /new/dir   # taken from the running cluster (do this every day)
NS_PG_DATA=/new/dir NS_PG_PORT=54332 scripts/pg/pg.sh pitr /new/dir '2026-12-05 14:00:00+00'
NS_PG_DATA=/new/dir NS_PG_PORT=54332 scripts/pg/pg.sh start
```

`pitr` writes `restore_command`, `recovery_target_time` and `recovery.signal` into the copy. PostgreSQL replays the archive up to the time and promotes. Use a NEW data directory and a NEW port. Never restore over the running cluster.

Keep every WAL file from the oldest base backup you may restore. Prune with `pg_archivecleanup` only after a newer base backup is verified.

## Cross-store rollback is a procedure, not an atomic step

The database, the artifact folder and the target (the IGA) are three stores. No command rolls all of them back at once. A restore to time T leaves the target with any change that was released after T. The comparison in `backup-restore.md` finds those. A person decides each difference and writes the decision down. Rejecting a batch is not a rollback of a release.

## Drill

`uv run python scripts/pitr_drill.py <new dir without spaces>` runs the whole path on scratch clusters (ports 54331 and 54332): build, base backup, more writes, mark a time, a later change, restore to the mark, check rows, check artifact digests, damage a file and check that it is found. Evidence: `docs/evidence/g4-pitr-drill.md`.
