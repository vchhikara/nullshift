Detector `policy`, split `test`. Day classes in the split: fault 358, integrity 25, legit_ev 8, legit_noev 7, normal 284, repair 93.
Hold rate of each class. Normal = false holds. Legit and repair are holds that a person must review.

| budget | normal | legit_ev | legit_noev | repair | fault recall |
|---|---|---|---|---|---|
| 0.5% | 5/284 (1.8%) | 2/8 (25.0%) | 6/7 (85.7%) | 74/93 (79.6%) | 225/358 (62.8%) |
| 1% | 5/284 (1.8%) | 3/8 (37.5%) | 6/7 (85.7%) | 79/93 (84.9%) | 250/358 (69.8%) |
| 2% | 7/284 (2.5%) | 3/8 (37.5%) | 6/7 (85.7%) | 81/93 (87.1%) | 272/358 (76.0%) |
| 5% | 16/284 (5.6%) | 3/8 (37.5%) | 6/7 (85.7%) | 83/93 (89.2%) | 298/358 (83.2%) |
