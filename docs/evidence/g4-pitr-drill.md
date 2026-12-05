# G4 point-in-time restore drill (measured 2026-12-05)

- Tool: `scripts/pitr_drill.py`, `scripts/pg/pg.sh` (PostgreSQL 18.6, rootless), `scripts/verify_restore.py`.
- Scope: scratch clusters on ports 54331 (source, WAL archive on) and 54332 (restore). The main cluster (54329) was not touched. It still accepted connections after the run (`pg_isready`).
- Command: `uv run python scripts/pitr_drill.py <scratch dir>`
- Result line (measured):

```
{"archived_wal_files": 4, "basebackup_s": 1.11, "passed": true, "restore_to_ready_s": 0.14, "restored_batches": 4, "source_batches": 5, "target_time": "2026-12-05 14:14:21.867540+00", "verify_after_damage": "{\"checked\": 4, \"missing\": [], \"corrupt\": [\"ab37e06b-9fe7-40bc-9b87-a6a666cccb3a/7e38e000e32fb9714c828b27fb73c1ca31bb08ac5c19b4eea1f5a83e594c3f68\"]}", "verify_ok": "{\"checked\": 4, \"missing\": [], \"corrupt\": []}"}
```

- Reading: the source had 5 batch manifests. The restore to the marked time has 4 (the later change is gone). The digest check found all 4 referenced artifacts intact (`checked 4`, nothing missing, nothing corrupt). After one referenced file was overwritten the check reported it as corrupt and exited 1.
- Base backup 1.1 s and restore to ready 0.14 s on a small database. These times say nothing about a large database.
- Limits: WAL archive pruning is manual. A running cluster needs one restart to start archiving. Cross-store rollback stays a procedure (runbooks/restore.md).
