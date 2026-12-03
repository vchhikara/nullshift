# ADR-0013 Review screen, eligibility and safe model adaptation

Status: accepted for the M4 build (2026-12-03). Not reviewed by a named external reviewer.

## Decision

1. A batch decision binds an assessment. An assessment names the batch version, the candidate digest, the model, the feature version and the policy version. `recommend` and `approve` carry the assessment id. The database refuses them unless the assessment matches and its model is still the champion. Approve also needs a recommendation from another person for that same assessment.
2. Training eligibility is a database view, `training_eligible`. A batch counts when it is approved, its latest label is `verified_clean`, the label comes from a person other than the approver, the label method is `human_check` or `audit_sample` (never a model), and the label delay has passed since the decision.
3. The login `ns_training` reads that view and registers a candidate model. It has no other right.
4. A model artifact is canonical JSON. It pins training rows, forest seed, tree count, calibration rows and scores, thresholds, library versions, detector hash, feature schema hash and a score fingerprint. Load checks the digest, refits and compares. No pickle.
5. A challenger runs in shadow against the champion on the same days. It passes only if it keeps every severe case the champion held and adds no false hold. The gate result goes in the registry with the digest of the stored report.
6. Promotion needs the token role `model_approver`, a person other than the proposer, a passed gate, the same feature version, an unfrozen pointer and the expected pointer generation. Rollback needs the same role and a model that was champion before. Freeze stops promotion, not rollback.
7. Adaptation is bounded. The protected anchor (training rows and calibration rows of the first champion) stays in every later artifact. New eligible days are capped at a fraction of the anchor. The most recent 40 percent of them refresh calibration, so thresholds can follow legitimate drift.
8. The review screen is server-rendered HTML. The token gives the tenant and the domains. Employee ids are shown as keyed pseudonyms. Lists are paginated.

## Limits

- Calibration refresh is the path by which mislabelled fault days hurt. The shadow gate catches this only when protected severe cases exist in the shadow window.
- No browser login flow. The screen takes a bearer token.
- Shadow windows in tests are development days of one seed (55 days). That proves the mechanism, not a rate.
- Training limits: `RLIMIT_AS`, a timeout, role connection limit 3 and `statement_timeout` 60 s. No CPU or I/O quota.

- Open gap: the approval check runs in a separate transaction from the kernel approve, and `decision` stores no assessment id. A promotion between the two is not covered. Fix is planned as migration 0007 with a race test.
- No production producer exists for assessments, evidence or the gate record. Those have test callers only.
