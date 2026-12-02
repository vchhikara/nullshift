### 9.2 Explainability contract

Every assessment returns structured evidence, independent of model internals:

```json
{
  "batch_id": "opaque-id",
  "assessment_version": "immutable-v3",
  "basis": {"payload_digest": "sha256:...", "base_generation": 41,
            "feature_schema": "f3", "model": "count-bank-7", "calibration": "c12",
            "policy": "p9", "target_state": "r41"},
  "findings": [{"code": "DESIGNATION_RATE_HIGH", "cohort": "department:opaque-7",
                "changed": 1000, "eligible": 3000, "rate": 0.333333,
                "expected_count": 12, "reference_interval": [3, 28],
                "tail_rank": 0.008264, "reference_batches": 120,
                "support": "illustrative", "direction": "upper"}],
  "integrity": {"status": "valid", "manifest_complete": true},
  "impact": {"status": "estimated", "privileged_grants": 0, "unknown_rules": 2},
  "uncertainty": ["POLICY_COVERAGE_INCOMPLETE"],
  "recommendation": "QUARANTINE"
}
```

Numbers in this example are illustrative, not measured outcomes or a fitted model. The UI distinguishes counts and expected predictive intervals from rank scores, reports reference support and feature/mapping/policy versions, and shows top affected cohorts, old→new transitions, change timing and masked example records. For robust counts, report actual signed residual and dominating features. For transition surprise, expose smoothed probabilities/support and high-impact examples. For IF, report its score and separate observed feature deviations; optional permutation or model attribution diagnostics require fidelity/stability tests. SHAP-style attribution ([Lundberg and Lee](https://proceedings.neurips.cc/paper_files/paper/2017/hash/8a20a8621978632d76c43dfd28b67767-Abstract.html)) is not causal evidence of an HR bug; don't claim a feature caused corruption from association. Label hypothesized causes (e.g., default-value overwrite) separately from verified facts. Evidence must support a reviewer reproducing the decision from pinned artifacts; never generate authoritative evidence with an LLM or expose unnecessary personal data.

