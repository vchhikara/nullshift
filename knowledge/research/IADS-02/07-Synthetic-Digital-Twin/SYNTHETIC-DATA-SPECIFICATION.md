# Synthetic organisational digital twin

## Purpose and target generator

Build a reproducible latent organisation and separate observation pipeline. The latent state represents legitimate HR truth, including employee stable UUID, hire/exit dates, employment status, grade/designation/job family, department and location, primary manager, optional matrix edges, tenure, source revision, role/entitlement mappings and criticality. Use a seeded RNG per tenant/component (population, routine events, plans, corruption, transport) derived from master seed; save generator version/config and hashes. No actual employee data. Simulate legal graph: one primary parent for non-root, valid references, no cycles, manager eligibility and job family/grade constraints; matrix links typed separately. Establish department and location distributions, manager span, growth, cohort and calendar correlations. Policy graph maps status/job/department/location to synthetic roles and entitlements, with SoD rules, privileged rights and target system quotas. Simulate both additions/removals and downstream results, plus IGA side-effect workflow. Generate full snapshots and delta events from truth. Apply fault overlay only to observed data, then model persistence, late repair and source revisions; do not overwrite truth. Record event and episode labels in separate truth file not accessible by detectors.

Routine transitions depend on grade, tenure, seasonality, team, holiday/payroll/business calendar and exposure. Hire/leaver/rehire process changes population; promotions typically move grade, may change title and manager; internal mobility changes department + location/manager probabilities. Planned changes use scoped authenticated plan evidence, not a hidden truth label. Use varying event rates, cohort sizes, noise and exposure; avoid fixed anomaly value, exact periodic schedule, single-category targets and labels correlated with missing fields exclusively. Randomized onset and severity with same observable distributions for matched legitimate/fault cases. Add realistic missed fields/delays in benign data within source semantics. Pair observationally identical transformations with different latent cause; only independent plan evidence should distinguish them.

| Scenario family | Legitimate counterpart / mechanism | Severity and observables | Reference status |
|---|---|---|---|
| Normal promotions | recurring cycles and ad hoc | rates conditioned on grade/tenure/season | simplified designation changes, rare promotion bursts implemented |
| Seasonal hiring/attrition | legitimate new hires/exits and rehires | varying headcount and coverage | seasonal rate/status toggles implemented; no true dynamic headcount |
| Restructure | same department/manager remap as a fault | matched cohort/size, evidence separate | both simplified legitimate/fault versions implemented |
| Office relocation | bulk location changes, no role change vs location-based grant | vary cohort size and effective date | scenario specified; not implemented as standalone planned event |
| Acquisition | novel org units and identities, new mappings | novel values, growth and mapping version | specified, not implemented |
| Bulk title rule | many old titles remapped to same valid title | low to extreme fraction; legitimate promotions overlap | implemented simplified |
| Department mapping | wrong valid dept; no sentinel necessary | dispersed/cohort-specific | implemented |
| Manager routing | wrong valid managers, self/cycle or missing | concentration, graph validation | valid-ID misroute implemented; full graph faults not implemented |
| Impossible hierarchy | cycle, self-parent, nonexistent/inactive manager | edge/graph invariants | specified, not implemented |
| Missing data | benign optional missing vs required null | rate, attr semantics | missing location sentinel implemented; overly easy subset |
| Duplicate/replay | transport retries benign vs conflicting revision | same digest vs same key different digest | duplicate and conflict tested in gate; replay scenario specified |
| Delayed/out-of-order | legitimate correction and late delivery | lag, sequence | gate ordering test; time-delay generator not implemented |
| Gradual corruption | small rate increase or semantic bias over days | varied persistence/ramp | four-day gradual episode implemented |
| Correlated corruption | wrong department and location/manager together | correlated attributes, mixed normal rows | implemented |
| Mixed batches | routine events + injected fault subset | label per event and batch, unknown labels in real study | implemented |

## Configuration and output target

```json
{"tenant":"synthetic-01","population":100000,"seed":41,"days":420,"routine_rate":0.004,"seasonality":{"weekly":true,"annual":true},"drift":0.2,"severity":1.0,"scenario_profile":"mixed","snapshot_mode":"delta"}
```

Store `employees.parquet`, `org_edges.parquet`, `role_policy.json`, `true_events.parquet`, `observed_batches.jsonl`, `batch_manifest.jsonl`, `plans.jsonl`, `truth_labels.parquet`, `generation_config.json` and hashes. Truth fields: episode_id, family, latent cause, affected event IDs, intended pre/post state, harm by operation type, planned evidence availability, verification timing. Use monotonic revision and arrival/effective time to simulate corrections. For million-scale generate partitions lazily and stream per day; avoid retaining all histories in RAM; generate representative full snapshot I/O separately from sparse delta evaluation.

## Actual implementation boundary

`13-Reference-Implementations/nullshift/twin.py` is an original lightweight stateful sparse delta simulator. It models designation, dept, manager ID pool, location, employment status toggles, department exposures, seasonal event counts, rate drift, correlated legitimate transitions, rare promotion/restructure and seven fault families. It does not build real hierarchy/role graph, dynamic population, full snapshots, independently authenticated plans, realistic transport delays or persistent corrupt observed state. It intentionally uses enrolled population denominator and fixed employee count. Fault overlays revert next day; this is optimistic for recovery and unrealistic for persistent corruption. Fault scheduling repeats on a fixed cycle; detector never sees schedule/family/labels but this is still not a fully realistic benchmark. Benign/fault restructure transformations overlap but are not exact counterfactual matched pairs. The design above specifies what to implement next, not code delivered. Expand before any deployment claim. Actual seeds and config are in evidence.
