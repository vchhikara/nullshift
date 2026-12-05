# Runbooks

One page per operator task. Each page says when to use it, the steps, and how to check that it worked. Commands run from the repository root as a normal user.

| Task | Page |
|---|---|
| Start, stop and check the stack on one computer | [review-launch.md](review-launch.md) |
| Run a long benchmark with pause, resume and checkpoints | [run-a-long-benchmark.md](run-a-long-benchmark.md) |
| Install as user services, upgrade, roll back | [deployment.md](deployment.md) |
| Review a held batch | [review-a-batch.md](review-a-batch.md) |
| Approve or reject a batch | [decide-a-batch.md](decide-a-batch.md) |
| Recover from an uncertain delivery | [uncertain-delivery.md](uncertain-delivery.md) |
| Back up and restore | [backup-restore.md](backup-restore.md) |
| Restore to a point in time (WAL archive, digest check) | [restore.md](restore.md) |
| Rotate secrets | [rotate-secrets.md](rotate-secrets.md) |
| Add a tenant | [add-a-tenant.md](add-a-tenant.md) |
| Practice failures (database down, sign-in down, IGA down) | [failure-drills.md](failure-drills.md) |
| Alert: no new batch for 2 hours | [source-stale.md](source-stale.md) |
| Alert: held batch older than 24 hours | [review-backlog.md](review-backlog.md) |
| Alert: assessment missing or stale | [stale-assessment.md](stale-assessment.md) |
| Alert: anomalous score, high hold rate, drift | [anomalous-scores.md](anomalous-scores.md) |
| Alert: reconciliation stuck | [stuck-reconciliation.md](stuck-reconciliation.md) |
| Logs, metrics and secrets in logs | [telemetry.md](telemetry.md) |
| Local database and migrations | [local-deploy.md](local-deploy.md) |

The words used in these pages are explained in the [glossary](../docs/glossary.md).
