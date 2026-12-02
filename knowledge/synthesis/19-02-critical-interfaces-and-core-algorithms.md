### 19.2 Critical interfaces and core algorithms

```python
# Illustrative typed interfaces; implementations require tested DB and auth.
class SourceAdapter:
    def begin(self, source_contract, prior_watermark): ...
    def fetch_part(self, generation_token, cursor): ...
    def completeness_evidence(self, generation_token): ...

class Canonicalizer:
    def seal(self, manifest, verified_parts, source_contract): ...
    def build_candidate(self, sealed, source_base, approved_base, mapping): ...

class FeaturePipeline:
    def transform(self, candidate, pre_state, history_as_of, schema): ...

class Detector:
    def fit(self, eligible_training_features, config): ...
    def score(self, immutable_features, frozen_model): ...  # no learning

class ImpactEvaluator:
    def preview(self, approved, candidate, policy_version, target_ref): ...

class DecisionPolicy:
    def propose(self, integrity, anomaly, impact, uncertainty, independent_evidence): ...

class TargetAdapter:
    def capabilities(self): ...  # readback, idempotency, preconditions, pagination
    def publish_approved(self, authorized_operation, dispatch_fence): ...
    def observe(self, operation_or_generation): ...
```

Score pipeline pseudocode:

```python
def assess(sealed_id, expected_base, model_bundle, policy, history_cutoff):
    sealed = artifact_store.read_verified(sealed_id)
    source_base, approved_base = load_pinned_bases(sealed, expected_base)
    integrity, candidate = validate_and_diff(sealed, source_base, approved_base)
    if not integrity.valid:
        return persist_invalid_or_hold(sealed, integrity)
    features = feature_pipeline.transform(candidate, approved_base,
                                          eligible_history_as_of(history_cutoff),
                                          model_bundle.feature_schema)
    assert_feature_lineage(features, sealed, approved_base, model_bundle)
    try:
        raw = detector_bank.score(features, model_bundle.frozen_models)
        support, ranks = calibrator.assess(raw, features.context,
                                           model_bundle.calibration)
        sequential = sequential_monitor.observe_pinned(candidate, raw, support)
    except ExpectedModelError as exc:
        support, ranks, sequential = explicit_unknown(exc)
    # Observed sequential evidence is diagnostic; no champion update here.
    impact = preview_read_only(candidate, policy, pinned_target_ref())
    evidence = assemble_immutable_evidence(integrity, features, raw_if_available(),
                                           ranks, support, sequential, impact)
    proposal = decision_policy.propose(evidence, independent_change_evidence())
    return persist_new_assessment_and_plan(sealed, candidate, evidence, proposal)
```

The `explicit_unknown` branch must retain the error class, avoid accessing undefined raw values, and produce a hold proposal; `raw_if_available` denotes optional stored diagnostic state, not a default zero score. Similarly preview errors produce explicit unknown impact. The sequential monitor uses ordered sealed observations and versioned state, separate from eligibility/training. A reassessment cannot double-update sequential state: key by source sequence, model and reference, replay deterministic history if context changes. All expensive computation is outside the short authorization transaction. Before storing assessment, validate pinned artifact references; stale assessment may be retained but is ineligible. `authorize` and delivery procedure in Section 10 are the authority path; no `if score < threshold: publish()` shortcut.

For publisher:

```python
def process_authorized_operation(job):
    plan = load_approved_only(job.release_id)
    require_verified_scope_digest_fence_and_eligibility(plan, job)
    op = ledger.reserve_attempt(job.operation_id, job.fence)
    if op.previous_outcome == "UNKNOWN":
        return reconcile_before_retry(op)
    try:
        receipt = target.publish_approved(op, job.fence)
    except AmbiguousRemoteEffect:
        return ledger.mark_uncertain_and_pause_domain(op)
    except DefiniteNoEffectRetryable:
        return ledger.schedule_same_logical_operation(op)
    ledger.record_transport_receipt(op, receipt)
    actual = target.observe(op)
    return reconcile_actual_against_plan(op, actual)
```

Actual adapter classification of errors is a contract requiring tests: generic timeout/5xx cannot be assumed no-effect. A readback may be eventual/incomplete and remain unknown. Keep no dispatch after losing lease unless target-supported fences/serialization and readback guarantee safe behavior; cannot unsend an in-flight request. Use immutable operation plans and append receipts; do not derive a new operation from mutable current HR data during replay. Full snapshot pull path uses generation activation and cursor contract, not this push loop.

