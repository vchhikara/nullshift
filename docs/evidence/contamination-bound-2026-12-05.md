# Contamination bound for wrong "clean" labels (E10)

Status: measured on the development fixture (twin seed 1001, days 0 to 574). Not a generalization.
Tests: `tests/opsml/test_contamination.py`, with `tests/opsml/test_adaptation.py` (the older checks).

## Threat

A verifier marks a faulty day as `verified_clean`. The view `training_eligible` lets the day in.
A later training run may learn the fault as normal. Model approval is not batch approval and batch
approval is not training eligibility, so this is the one path where one wrong person input reaches a model.

## The bound

A is the number of anchor training rows. f is the adaptation cap (table `training_policy`, 0.3 by
default). A caller of the training runner can lower f and cannot raise it.

1. At most floor(f x A) new rows enter a model, for any number k of wrong labels. Test
   `test_poisoned_rows_never_exceed_the_cap_whatever_the_count` checks f in 0.05, 0.1, 0.3 and k in
   1, 10, 100, 400. The anchor rows stay first and unchanged.
2. The poisoned share of the training history is at most f / (1 + f). That is 23.1 percent at f = 0.3.
3. The shadow gate refuses a challenger that stops holding a protected fault day that the champion held
   (`shadow.compare`, with the family, severity and protected checks of E8).

## Measured result for rule 3 (shadow window = days 515 to 574, 19 fault days, all protected)

| Wrong-clean fault days in the eligible set | Gate | Fault days held, champion | Fault days held, challenger | Protected cases lost |
|---|---|---|---|---|
| 1 | passed | 19 | 19 | 0 |
| 5 | refused | 19 | 9 | 10 |
| 19 | refused | 19 | 1 | 18 |

One wrong label did no measured harm. Five wrong labels cost ten protected cases, and the gate refused the model.

## Residual

- Rule 3 covers the faults that the shadow window contains. A poisoned fault type with no case in the
  window passes the gate. Rules 1 and 2 still limit the damage by count.
- A fault family that the shadow window holds only once is as weak as that one case.
- The bound does not stop a second verifier from repeating the same wrong label on many days: it limits
  the effect to the cap, it does not detect the pattern. The audit sample (`eligibility.audit_sample`) is the control for that.
