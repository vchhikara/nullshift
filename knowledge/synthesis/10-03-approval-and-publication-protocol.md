### 10.3 Approval and publication protocol

Create assessment `A` with signed/digested canonical evidence and a proposed release plan `P` containing immutable candidate and intended effects or approved generation. The reviewer sees the same exact digest/version the authority verifies. Bind human approval to a canonical authorization envelope including tenant/domain, batch/candidate digest, base source and approved generation, assessment ID/digest, mapping/feature/model/calibration versions, policy version, target base version and effect plan digest, permitted scope, expiry and reviewer principal. Include an independent change evidence reference/digest and reason. A human action is authenticated by short-lived scoped identity and server-side authorization, not a caller-supplied `actor` or `role` string. For high-impact exceptional release use distinct authenticated source-owner confirmation and separate reviewer/approver authority, with two-person or policy-defined quorum; submitter may not self-approve, principal aliases cannot count twice. Automatic approval is a distinct recorded service principal and policy rule with no ability to change thresholds or input. Approval of an exact payload alone is insufficient if base, assessment, policy or target plan has changed.

```mermaid
sequenceDiagram
  participant R as Reviewer / source owner
  participant API as Authenticated review API
  participant DB as Control database
  participant AU as Release authority
  participant W as Publisher
  participant T as IGA / target
  R->>API: Review immutable assessment and plan digest
  R->>API: Decision, If-Match, reason, evidence reference
  API->>DB: Authorize principal, CAS and append review
  AU->>DB: Lock identity domain; validate seal, base, policy, quorum, expiry
  alt stale, invalid or insufficient
    DB-->>AU: Hold/reassess, no new release
  else exact plan eligible
    AU->>DB: Commit release, approved generation/outbox, operations, audit
    W->>DB: Claim authorized plan with lease/fence; verify digest and eligibility
    W->>T: Approved snapshot or stable operation IDs
    T-->>W: Acknowledgement or uncertain outcome
    W->>DB: Record receipt / uncertainty; reconcile actual state
  end
```

An approval transaction cannot atomically perform an arbitrary remote HTTP mutation. Separate intent, dispatch and reconciliation. Representative authority pseudocode:

```python
def authorize(batch_id, expected_version, plan_id, authenticated_authority):
    require_scope(authenticated_authority, "release.authorize")
    with db.transaction(isolation="serializable") as tx:
        domain = tx.lock_domain_for_batch(batch_id)
        b = tx.lock_batch(batch_id)
        p = tx.load_immutable_plan(plan_id)
        require(b.version == expected_version and b.state == "ELIGIBLE")
        require(sealed_and_integrity_valid(b))
        require(exact_digest_binding(b, p) and artifacts_verified(p))
        require(domain.reconciled_generation == p.approved_base)
        require(no_unresolved_predecessor(domain, p.source_lineage))
        require(current_mapping_policy_and_assessment_valid(p, domain))
        require(target_base_fresh_or_verified_precondition(p))
        require(valid_machine_policy_or_human_quorum(p, tx, now()))
        release = tx.insert_release_once(p, authenticated_authority)
        tx.insert_operation_ledger_and_outbox_once(release)
        # For pull sources the approved generation becomes eligible; expose only
        # through the approved endpoint with its own activation/expiry fence.
        tx.reserve_approved_generation(domain, release)
        tx.cas_state(b, expected_version, "RELEASE_AUTHORIZED")
        tx.append_audit("RELEASE_AUTHORIZED", release)
    return release.id  # intent committed, not target completion
```

External version freshness cannot be guaranteed just by a DB lock. Obtain a pinned snapshot/dry-run precondition and use target ETag/conditional request or exclusive target maintenance/connector lock when available. If the target cannot enforce the precondition, recheck immediately before dispatch, constrain allowed operations and mark residual race risk; for high-impact operations requiring strong freshness, hold until a sufficient mechanism is available. A local fence token prevents stale workers from committing local state; it does not prevent a network request already sent or a target ignoring the fence. Design target idempotency or serialized dispatch plus reconciliation accordingly.

