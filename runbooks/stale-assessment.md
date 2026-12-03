# Assessment missing or stale (alert AssessmentMissingOrStale)

Meaning: a held batch has no assessment from the current champion model. Approve refuses it. This is the safe state.

Common causes: a model promotion or rollback, a failed assess run, no champion model.

1. Check the champion: `SELECT champion_id, generation FROM model_pointer` (as a tenant login).
2. Run `nullshift.review.assess.reassess_held(conn, store, tenant)` with the `ns_assessment` login. It returns the done list and the failed list.
3. For a failed batch, read the reason. Typical reasons are a missing artifact (see `backup-restore.md`) and no champion.
4. Never edit an assessment by hand. The database refuses a decision that does not match the champion.
