Detector `policy`, split `test`. Day classes in the split: fault 1039, integrity 59, legit_ev 28, legit_noev 19, normal 754, repair 271.
Hold rate of each class. Normal = false holds. Legit and repair are holds that a person must review.

| budget | normal | legit_ev | legit_noev | repair | fault recall |
|---|---|---|---|---|---|
| 0.5% | 3/754 (0.4%) | 9/28 (32.1%) | 13/19 (68.4%) | 197/271 (72.7%) | 676/1039 (65.1%) |
| 1% | 4/754 (0.5%) | 9/28 (32.1%) | 13/19 (68.4%) | 205/271 (75.6%) | 696/1039 (67.0%) |
| 2% | 12/754 (1.6%) | 9/28 (32.1%) | 13/19 (68.4%) | 214/271 (79.0%) | 754/1039 (72.6%) |
| 5% | 42/754 (5.6%) | 12/28 (42.9%) | 16/19 (84.2%) | 227/271 (83.8%) | 893/1039 (85.9%) |
