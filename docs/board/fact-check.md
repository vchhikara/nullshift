# Fact check for the board materials (2026-12-04)

Each number or claim in the deck, the brief, the summary and the question sheet, with its source and the check result. Line numbers refer to the files at the time of writing. `rechecked` means the value was read again from the source file for this table. `rerun` means a command ran again on 2026-12-04. `computed` means the number comes from a division of two source numbers.

| Claim | Where used | Source (file:line) | Check |
|---|---|---|---|
| 592 Python tests passed, 1 skipped | deck 7, brief 4, summary, Q1 | docs/evidence/production-readiness.md:14 | rerun (`uv run pytest tests -q`: 592 passed, 1 skipped in 276 s) |
| 49 Rust tests passed | deck 7, brief 4, summary, Q1 | production-readiness.md:16 | read from the report, not rerun. Earlier on 2026-12-04, at an older commit, `cargo test` ran 22 tests and all passed |
| Mutation checks 81 of 81 Python, 15 of 15 Rust, total 96 | deck 7, brief 4, summary | production-readiness.md:20-21 | rechecked in report, not rerun (the Python run takes about 70 minutes). 96 is the sum |
| TLA+ model: 41,425 states generated, 10,980 distinct, no error, four variants detected | deck 7, brief 4, summary | production-readiness.md:19 | rechecked in report, not rerun |
| No known vulnerability in 52 Python packages and 112 crates | deck 7, brief 4 | production-readiness.md:22 | rechecked in report, not rerun |
| 17 defects found and fixed | deck 7, brief 4, summary | production-readiness.md:37-55 | rechecked (17 numbered entries) |
| Python coverage 85 percent of 3,159 statements, Rust coverage not measured | brief 4 | production-readiness.md:34-35 | rechecked in report. Measured before the last test additions |
| Go for a supervised trial with synthetic data, no-go for real data and the blocker list | deck 10, brief 6, summary, Q5 | production-readiness.md:7-8, 63-76 | rechecked |
| Real drills passed: service restart, database stop and start, forced kill, backup | deck 10, brief 6, Q11 | production-readiness.md:24 | rechecked in report, not rerun |
| Backup not encrypted, no point-in-time recovery, no replica | brief 6, Q20 | production-readiness.md:73 | rechecked |
| 1,000,000 rows, status ok, 2,015 s (33.6 min) | deck 8, brief 5.1, summary, Q4 | docs/evidence/perf/README.md:35, 52; docs/evidence/perf/tier-1000000.json (status ok, rows 1,000,000) | rechecked, JSON fields read |
| Peak RSS sum 3.6 GiB | deck 8, brief 5.1 | perf/README.md:71 (B_seal 3,643 MiB) | rechecked (3,643 MiB is 3.56 GiB, rounded to 3.6) |
| Stage seconds, first load: fetch 2.6, seal 8.5, assess 11.8, approve 0.02, publish 1,928.3, reconcile 0.04 | deck 8, brief 5.1 | perf/README.md:56-65 | rechecked. NullShift stages without publish: 20.4 s (same table) |
| Extended limits: 8 GiB RSS, no wall-clock limit, replaced the 60-minute condition | deck 8, brief 5.1, Q4 | perf/README.md:50; plan-detail.md:174 | rechecked |
| Ledger equals the diff, one apply per generation | deck 8, brief 5.1 | perf/README.md:77 | rechecked |
| Long stage is the mock IGA, a real IGA was not measured | deck 8, brief 5.1, Q4 | perf/README.md:79 | rechecked. The cause is labeled INFERRED in the source |
| Detection table: budgets 0.5/1/2/5 percent, false holds 3, 4, 12, 42 of 754, fault days 676, 696, 754, 893 of 1,039 | deck 9, brief 5.2, summary | docs/evidence/detect/README.md:54-57 | rechecked |
| 65.1, 67.0, 72.6, 86.0 percent | deck 9 | computed from 676, 696, 754, 893 over 1,039 (65.06, 66.99, 72.57, 85.95) | computed. The source states 67.0 and 86.0 |
| 95 percent goal not met | deck 9, brief 5.2, summary, Q3 | detect/README.md:61 | rechecked |
| About a quarter of normal days would need holding to reach 95 percent | brief 5.2, Q3 | detect/README.md:61 (24.4 percent, descriptive, tuned on outcomes) | rechecked. The source calls the value descriptive |
| Gradual corruption caught 85 of 85 episodes | deck 9, brief 5.2 | detect/README.md:60 | rechecked |
| Integrity faults 112 of 112 stopped, five fault kinds | deck 9, brief 5.2 | detect/README.md:66 | rechecked |
| Same engineer generated and evaluated, no blinding | deck 9, brief 5.2, Q16 | detect/README.md:34; plan-detail.md:139 | rechecked |
| Four requirements not built: API-03, GOV-06, STO-01, STO-04 | deck 11, brief 7 | plan-detail.md:92, 99, 147, 150 | rechecked. Wording follows the source rows |
| Real IGA blocked, midPoint EUPL-1.2, owner has not confirmed release or license, development tag only | deck 11, brief 7, summary, Q7, Q8 | docs/evidence/real-iga-blocked.md:15; docs/review/architecture-redteam.md:73; plan-detail.md:80 | rechecked |
| No independent human review | deck 11, brief 7, Q17 | docs/review/architecture-redteam.md:9 | rechecked |
| Two approvers who collude are not prevented | brief 7, Q10 | docs/threat-model/threat-model.md:34 (T20) | rechecked |
| Fail closed, no blind retry, uncertain delivery path | deck 5, brief 2.2, Q12 | README.md:14 onward; threat-model.md:23 (T09) | rechecked |
| Row-level security per tenant | deck 4, deck 5, Q13 | threat-model.md:21 (T07), :27 (T13); README.md | rechecked |
| Backup 0.23 s, restore 0.57 s for a 100k-row run | Q20 | plan-detail.md:144 | rechecked |
| 730 days from 1 January 2024, splits 0-364, 365-514, 515-574, 575-729 | brief 3 | src/nullshift/twin/config.py:9-11; plan-detail.md:164 | rechecked |
| Six row fields and six job families | brief 3 | src/nullshift/twin/org.py:48; config.py:14 | rechecked |
| Eight fault families and legitimate look-alikes | brief 3 | plan-detail.md:167, 170 | rechecked |
| 754 normal days and 1,039 fault days in the test set | brief 5.2, Q16 | detect/README.md:49 | rechecked |
| The twin rows hold no personal names | brief 3, Q6 | src/nullshift/twin/org.py:48 (fields) | rechecked. Placeholder names exist only in the demo layer |
| A whole suspicious batch waits as one unit | deck 3 | README.md:3-8 ("holds unusual HR changes", "a held batch"); docs/safety-invariant.md (decision binds the exact sealed payload) | rechecked |
| Programs run separately with separate database logins | deck 4, brief 2.3 | docs/threat-model/threat-model.md:18 (T04, own database logins); CONTRIBUTING.md (per-process roles in the plan) | rechecked |
| The server refuses a decision if the batch changed since it was opened | deck 6 | src/nullshift/control/release.py:51-55 (version and digest checks); docs/evidence/rune-ui-look.md | rechecked |
| Architecture picture and six safety rules | deck 4, deck 5, brief 2 | README.md (picture and rules sections); docs/safety-invariant.md | rechecked |

## Claims with no source number

- The problem statement (deck 2, brief 1) describes the mechanism in general terms. It quotes no statistic.
- Cost, schedule, headcount and comparison with other products: none exists in the repository. The materials say so.

## What this check does not cover

- The Rust test count, the mutation counts, the model count and the dependency scans were read from the report. They were not rerun for this table.
- The deck was not rendered with PowerPoint or LibreOffice. See the README in this folder.
