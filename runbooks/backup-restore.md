# Backup and restore (SRE-03, STO-02, STO-06)

Code: `src/nullshift/ops.py`. Declared configuration: one PostgreSQL cluster, one file artifact directory, no WAL archive. The disaster RPO is the age of the last backup. Measured on 2026-12-03: backup 0.23 s and restore 0.57 s for a 100k-row run (dump 0.8 MB, artifacts 22 MB), see `docs/evidence/perf/README.md`.

## Back up

```bash
uv run python -m nullshift.ops backup            # keeps the newest 7 copies (NS_BACKUP_KEEP)
```

The command dumps the database first (login `ns_backup`), then copies the artifact directory. This order keeps every referenced artifact in the copy. It writes `var/backups/<UTC time>/` (folder mode 0700, files 0600) with `db.dump`, `artifacts/` and `manifest.json`. The manifest holds a SHA-256 digest of the dump and one digest over all artifact files. The command checks the new copy against the manifest and prints one JSON line. It exits 1 when the copy does not verify.

A systemd timer runs it every night (`deploy/systemd/nullshift-backup.timer`, see [deployment.md](deployment.md)).

Check any copy later, for example after you move it:

```bash
uv run python -m nullshift.ops verify var/backups/<folder>      # prints "ok" or the problems
```

Store a copy away from the host. Keep `var/secrets` apart from the backup. The backup holds every tenant's data, so treat it as secret.

## Restore

1. Stop the publisher, the reconciler and the review service. Do not let any worker run on the restored plane yet.
2. Restore into a NEW database and a NEW artifact folder. The command checks the copy first and refuses a damaged one. It never overwrites a database.

   ```bash
   uv run python -m nullshift.ops restore var/backups/<folder> nullshift_restored var/artifacts-restored
   ```

3. Call `verify_artifacts` with the `ns_backup` login. Every `missing` or `corrupt` item blocks the restore. Restore the artifact copy again or reject the affected batches.
4. Call `compare_target(conn, domain, ledger)` for each domain with the target ledger (oracle credential or the IGA audit export). Read the result:
   - `target_ahead_of_control_plane` is not empty: the target holds effects that the restored plane does not know. This is the expected result when releases happened after the backup.
   - `control_plane_ahead_of_target` is not empty: a release is recorded and not applied. Run the reconciler.
5. Do not start the publisher before every difference has an owner and a written decision. The test shows that the restored plane sends nothing by itself and that the independent oracle reports the lost release.
6. Point the services at the new database (`NS_REVIEW_DB` in `~/.config/nullshift/env`). Keep the old database until the comparison is closed.

Tests: `tests/sre/test_backup_cli.py` (digests, damaged copies refused, restore, pruning) and `tests/sre/test_restore.py` (comparison with the independent IGA).

## Not tested

Resuming releases after a restore, a restore with a newer PostgreSQL version, and a disk-full restore.

Expected behavior on resume (INFERRED from reading the code, never run): the next release on the restored plane reuses the operation id of the lost release (the id comes from tenant, target, generation and action). The target answers a known id with its stored receipt. `ack_proves_effect` in `src/nullshift/delivery/target.py` compares the payload digest, so the old receipt does not prove the new payload. The operation then goes `UNCERTAIN` and a person decides. This fails closed. Test it before relying on it.
