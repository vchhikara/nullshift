# Reconciliation stuck (alert ReconciliationStuck)

Meaning: `approved_generation` is higher than `reconciled_generation` for more than 30 minutes.

1. Check the publisher lease and the reconciler logs. A dead worker loses its lease and its fencing token.
2. Check the mock or real IGA readback endpoint. A target outage leaves the batch `publishing`. This is the safe state.
3. Start the reconciler again. It is idempotent.
4. After a database restore, this alert is expected. Follow `backup-restore.md`.
