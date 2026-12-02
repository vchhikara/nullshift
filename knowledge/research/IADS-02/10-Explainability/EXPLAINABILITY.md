# Explainability, risk and review evidence

A reason is an evidence statement, not a causal accusation. Provide observed/expected, support and comparison period, affected cohort and direction, raw detector score, empirical rank, version, calibrated uncertainty, and examples with redacted identities. Show separate panels: validation issues, statistical deviation, impact, independent change-plan evidence and decision. Model reason (e.g. unusually concentrated old-to-new transition) is not a proof of upstream misconfiguration. For IF, use interpretable feature deltas plus local perturbation against plausible baseline and feature importance only as model sensitivity, not causal attribution. Do not expose raw employee records by default; authorized reviewer sees minimum necessary data. Avoid LLM-generated explanations in the authority path; use deterministic reason codes and templated evidence; optional narrative must be grounded, marked and never authorize.

Example (entirely illustrative, not measured):

```json
{
  "batch_id":"example-17", "statistical_anomaly_rank":0.99,
  "rank_type":"empirical_tail_rank", "calibration_n":199,
  "evidence_quality":"limited_out_of_support", "fault_probability":null,
  "reasons":[{"code":"TITLE_RATE_HIGH","scope":"department_A","observed_count":1000,"eligible":10000,"observed_rate":0.1,"expected_count":20,"prediction_interval":[5,45],"baseline":"verified 180 days; example only"},
  {"code":"DESTINATION_CONCENTRATION","observed_share":0.94,"historical_reference_share":0.15}],
  "impact":{"estimated_privileged_grants":12,"estimated_revocations":430,"unknown_target_mappings":4,"simulation_status":"partial"},
  "policy_version":"example-v1", "risk_tier":"critical-review", "decision":"QUARANTINE",
  "required_evidence":["HR owner change ticket and confirmed scope", "IGA security impact review"],
  "limitations":["rank is not fault probability", "impact simulation incomplete"]
}
```

Anomaly rank in [0,1] and risk tier convey different information. For reporting, display anomaly rank as 0-100 *rank with stated calibration support; avoid percentage likelihood wording. Use deterministic risk-tier mapping with independent impact and evidence quality, e.g. invalid/untrusted/unknown -> hold; critical role or potential mass loss of access -> high/critical review even if routine; statistically extreme otherwise -> review; low impact + adequate support + policy pass -> eligible. If business insists on numeric risk, define an ordered policy index (e.g. 0/25/50/75/100 tied to explicit severity classes) and label ordinal, not calibrated probability; do not pretend intervals are equal. A quantitative expected-loss score requires validated fault probability and impact units, with uncertainty. Record model components, rank saturation/tie, missing features and support to avoid false precision.

Reviewer flow: compare before/after aggregate, top changed attributes/transitions/cohorts, expected ranges and examples; inspect authorized change request and impact simulation; select confirm legitimate, confirm upstream fault or uncertain, approve/reject/request source correction separately; add ticket and reason. No silent auto-normal labeling. Measure reviewer usefulness with blinded task study and audit random samples of passes, as benchmark protocol. Explanations should be stable across replay of pinned inputs and redacted according to role. Test numeric consistency of reason counts against artifacts and feature lineage.
