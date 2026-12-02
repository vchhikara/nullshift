### 10.2 State machine and concurrency

Separate batch receipt/evaluation from release/delivery states. Immutable artifacts and assessments remain addressable even after terminal transitions. A new assessment creates a new immutable revision; previous approvals become ineligible if the bound plan changes. State transitions are restricted DB operations with expected row version and valid actor; never direct arbitrary state updates. `INVALID` may be superseded by a corrected new artifact, not transformed by an override. Expiry concerns assessment/authorization eligibility and never releases a batch. `RECONCILED` is terminal for a release; remediation is a linked new plan if further action needed. A partially dispatched plan must not be marked rejected or superseded as if no effects happened.

```mermaid
stateDiagram-v2
  [*] --> RECEIVING
  RECEIVING --> HOLD_INCOMPLETE: Missing or inconsistent parts
  HOLD_INCOMPLETE --> RECEIVING: Valid retry of same generation
  RECEIVING --> SEALED: Complete verified manifest
  SEALED --> INVALID: Contract or lineage violation
  SEALED --> EVALUATING: Pinned valid base
  EVALUATING --> HOLD_UNCERTAIN: Missing evidence or error
  EVALUATING --> QUARANTINED: Review required
  EVALUATING --> ELIGIBLE: Policy permits
  HOLD_UNCERTAIN --> EVALUATING: New immutable assessment
  QUARANTINED --> EVALUATING: Stale or new evidence
  QUARANTINED --> ELIGIBLE: Valid required reviews
  QUARANTINED --> REJECTED: Authorized rejection
  HOLD_UNCERTAIN --> REJECTED: Authorized rejection
  INVALID --> SUPERSEDED: Corrected new batch
  REJECTED --> SUPERSEDED: Linked correction
  ELIGIBLE --> QUARANTINED: Expired or stale plan
  ELIGIBLE --> RELEASE_AUTHORIZED: Atomic authority transaction
  RELEASE_AUTHORIZED --> DELIVERY_HELD: Expired before dispatch or paused
  DELIVERY_HELD --> EVALUATING: No effects and reauthorization required
  RELEASE_AUTHORIZED --> APPLYING: Eligible fenced dispatch
  APPLYING --> RECONCILED: Verified complete effects
  APPLYING --> DELIVERY_UNCERTAIN: Partial or ambiguous effects
  DELIVERY_UNCERTAIN --> APPLYING: Verified safe continuation
  DELIVERY_UNCERTAIN --> RECONCILED: Actual effects verified
  DELIVERY_UNCERTAIN --> MANUAL_RECOVERY: Unsafe to retry or unresolved
  MANUAL_RECOVERY --> RECONCILED: Authorized resolution and readback
  RECONCILED --> [*]
  SUPERSEDED --> [*]
```

The diagram represents batch-level control plus linked delivery status; immutable release records are never erased when `DELIVERY_HELD` leads to reassessment. That transition is allowed only if **all** operations are proven not dispatched/applied and the published pointer has not been externally observed (or the plan has not yet been exposed); otherwise treat as uncertain and reconcile. `ELIGIBLE` is not authorization. Automatic policy passes and human quorum both enter through authority transaction. `HOLD_INCOMPLETE` can resume collection only when same source generation and contract remain valid. An expired held batch requires revalidation or a new linked corrected batch; no silent release. Rejected batch need not immediately become superseded; it is already nonreleasable.

Ordering domain is tenant plus all sources/attributes whose mutations or target effects interact. Serialize releases on a durable `domain` row or equivalent serializable transaction; source sequence alone is insufficient if two HR sources change shared identities. Initially allow one unreconciled release per domain. Distinguish source-observed sequence and reconciled approved generation; never advance the latter on receipt or rejection. For independent domains verified noninteracting, process concurrently. For same-domain pending batches, ingest and assess in parallel only against pinned known base; rebase/reassess stale proposals before authorizing. Locks cover short control transitions, not HTTP calls, training or heavy diffs. Use consistent lock ordering for shared domains and retry serialization conflicts with fresh state, not stale decisions.

