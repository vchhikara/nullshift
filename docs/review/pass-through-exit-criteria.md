# Exit criteria for any future pass-through (D5, 2026-12-05)

Today every batch is held for a person (GOV-06). This stays. This file says what evidence must exist before the owner may even consider letting some class of batch skip the hold. It adds no code and no setting. The system has no auto-release path, and nothing in this file creates one.

## What must be true for one class of batch

A class is a named kind of batch, for example "fewer than 5 changed records, no privileged field, no role change". Each class needs all of these:

1. **Weeks of reviewer data.** At least 12 consecutive weeks of decisions on that class from real reviewers on real HR feeds, with at least 200 decided batches in the class. Synthetic twin runs do not count. `nullshift_review_decisions` and the latency gauges (`src/nullshift/obs/review_metrics.py`) show the volume and the time to decide.
2. **A measured miss rate.** Out of the batches of the class that reviewers approved, how many were later found wrong (a rollback, a correction by HR, or an incident)? Report the count, the rate and the 95 % upper Clopper-Pearson bound. The bound, not the point rate, must be at or below the owner's written limit.
3. **A measured false-hold rate.** Out of the batches of the class, how many did reviewers reject or send back? A high rate means the class is not routine. Report the count, the rate and the 95 % interval.
4. **Per-class numbers.** The rates are given for each class alone. A pooled rate over all batches does not count.
5. **Release always from a policy.** A pass-through batch is released by the same release policy as a held batch: the exact sealed digest, the correct base generation, the model and policy versions and current eligibility are all bound in a durable authorized decision. The decision is written by a named policy rule, with its version and the owner who approved that rule. A detector score alone never releases. A timeout, a failed detector, missing evidence, a dead letter or a service outage never releases.
6. **A stop rule.** If the miss rate in the last 4 weeks is above the limit, or the drift note is raised, the class returns to hold-every-batch by itself. Returning to hold needs no approval.
7. **Owner sign-off in writing.** The owner approves each class by name, with the numbers above, in an ADR. The ADR is written before any code.

## What does not count as evidence

- Detector recall or false-hold rates on the twin (`docs/evidence/detect/`). They measure the detector, not the reviewers.
- A model approval. Model approval is not batch authorization.
- Fewer reviewer complaints. Only decided batches with a later outcome count.

## Data the system does not yet record

- The later outcome of an approved batch (found wrong or not). Today there is no field for it. The miss rate cannot be measured until a review of approved batches records it. This is a residual and it blocks every class.
- Which class a batch belongs to. The class rule must be written and frozen before the 12 weeks start, so that the class cannot be chosen after the results.

## Status 2026-12-05

No class meets any criterion. The 12 weeks have not started. Hold-every-batch stays.
