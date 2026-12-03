# Backup and restore (SRE-03, STO-02, STO-06)

Code: `src/nullshift/ops.py`. Test: `tests/sre/test_restore.py`. Declared configuration: one PostgreSQL cluster, one file artifact directory, no WAL archive. The disaster RPO is the age of the last backup. Measured on 2026-12-03: backup 0.23 s and restore 0.57 s for a 100k-row run (dump 0.8 MB, artifacts 22 MB), see `docs/evidence/perf/README.md`. No backup schedule exists yet.

## Back up

1. Call `backup(db, artifact_dir, dest)`. It dumps the database first (login `ns_backup`), then copies the artifact directory. This order keeps every referenced artifact in the copy.
2. Store `dest` away from the host. Keep `var/secrets` apart from the backup.

## Restore

1. Stop the publisher, the reconciler and the review service. Do not let any worker run on the restored plane yet.
2. Call `restore(src, new_db, new_artifact_dir)`. It creates a NEW database and never overwrites a live one.
3. Call `verify_artifacts` with the `ns_backup` login. Every `missing` or `corrupt` item blocks the restore. Restore the artifact copy again or reject the affected batches.
4. Call `compare_target(conn, domain, ledger)` for each domain with the target ledger (oracle credential or the IGA audit export). Read the result:
   - `target_ahead_of_control_plane` is not empty: the target holds effects that the restored plane does not know. This is the expected result when releases happened after the backup.
   - `control_plane_ahead_of_target` is not empty: a release is recorded and not applied. Run the reconciler.
5. Do not start the publisher before every difference has an owner and a written decision. The test shows that the restored plane sends nothing by itself and that the independent oracle reports the lost release.
6. Point the services at the new database. Keep the old database until the comparison is closed.

## Not tested

Resuming releases after a restore, a restore with a newer PostgreSQL version, and a disk-full restore.

Expected behavior on resume (INFERRED from reading the code, never run): the next release on the restored plane reuses the operation id of the lost release (the id comes from tenant, target, generation and action). The target answers a known id with its stored receipt. `ack_proves_effect` in `src/nullshift/delivery/target.py` compares the payload digest, so the old receipt does not prove the new payload. The operation then goes `UNCERTAIN` and a person decides. This fails closed. Test it before relying on it.
