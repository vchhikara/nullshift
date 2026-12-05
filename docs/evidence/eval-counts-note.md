# Evaluation counts: why the numbers differed (F7, 2026-12-05)

Command: `uv run python scripts/check_eval_counts.py`. It prints each number with its source.

| Number | Where it differed | Cause | Action |
|---|---|---|---|
| Fault days held at the 0.5 % budget, test split, policy: 236 and 225 | `README.md` said 236. `test-report.json` says 225 (`dets.policy.budgets.0.005.all_fault_days`). | The other three budgets (250, 272, 298) match the JSON. 236 matches no detector at any budget. Inferred cause: a hand-copy error. `README.md` and `test-report.json` first appear in the same commit (6b0a91b) and the JSON never changed after it, so 236 was never a stale value of the JSON. A rerun of `scripts/eval_detect.py test` on the 5 dev seeds on 2026-12-05 gave 225, 250, 272 and 298 again (measured). | README changed to 225 (an edit to a file outside this stream's notes, listed in the report). |
| Repair days held, test split, policy: 80 and 79 | `README.md` said 80 of 93. `test-report.json` says 79 at the 1 % budget. | The policy holds 74, 79, 81 and 83 repair days at the four budgets. 80 matches none. The README also left out the budget. Same inferred cause (hand-copy error, same commit). The rerun gave 79 at 1 % (measured). | README changed to "79 of 93 at the 1 % budget". |
| Gradual episodes, second draw: 79 and 85 | `hidden2-counts.json` has 79. `hidden2-all.json` and the README evaluator count have 85. | Different rule. The count script counts a gradual episode when its first day is in the test split. The evaluator counts an episode when any of its days is in the test split. Six episodes start in the calibration split and run into the test split. | No change. Both numbers are right for their rule. |

Evidence for the third row: a read-only recount over the 14 second-draw configs (seeds from `var/hidden/seeds-2.json`, no detector score used) gave 79 episodes with the first day in the test split and 85 with any day in it. It ran on 2026-12-05 with the same `simulate` call as `scripts/freeze_hidden_2.py count`.

Not verified: the other evaluation files (`hidden-A.json`, `hidden-B.json`, `hidden-10k.json`, `dev-report.json`). README section on the episode key bug already says their episode counts are undercounted.
