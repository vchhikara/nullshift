## OPSML - model lifecycle, adaptation and reproducibility

| ID | Required implementation | Acceptance evidence |
|---|---|---|
| OPSML-01 | Immutable versioned data splits, feature schema, model/calibration artifacts, training eligibility, dependency/config/seed and reproducible lineage | Reproduce decision from pinned data and model within declared numerical tolerance; training-serving parity and point-in-time checks |
| OPSML-02 | Distinguish approval, independent correctness validation and eligibility; independently sample unflagged observations to mitigate selective labels | Quarantined/rejected/unverified and model-self-labeled inputs excluded; approval alone does not grant eligibility |
| OPSML-03 | Protected anchor, bounded adaptation, delayed verified labels, drift and poisoning controls, isolated challenger/shadow training, promotion approval and rollback | Legitimate drift versus persistent corruption tests, label contamination, freeze/rollback and preserved severe-case performance; no automatic learning of ongoing faults |
| OPSML-04 | Resource-isolated training, safe serialization and model integrity verification; versioned promotion pointer | Failed training cannot affect champion or starve publication; untrusted/tampered artifacts rejected; compatible rollback tests |

