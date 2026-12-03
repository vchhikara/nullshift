# Review backlog old (alert ReviewBacklogOld)

Meaning: a held batch is older than 24 hours. The batch stays held and nothing is released.

1. List held batches in the review UI (`src/nullshift/review/app.py`) for the tenant.
2. Check that each held batch has a current assessment. If not, follow `stale-assessment.md`.
3. Ask a `reviewer` to record a recommendation. Ask a different person with the `approver` role to approve or reject.
4. A later batch for the same domain cannot release before the older held batch is decided or superseded.
