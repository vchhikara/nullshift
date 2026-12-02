## 2. Problem definition and system boundary

### 2.1 Reference incident

An HR source is authoritative for designation, department, manager, work location, employment status and organizational relationships. An upstream defect produces 1,000 unexpected designation changes. The IGA may use those attributes in policy evaluation, role assignment, birthright provisioning, access revocation and lifecycle workflows. Even syntactically valid values can cause extensive operational damage.

The correct observation is a *change* from an acknowledged prior state, not just a new row. The correct unit of preventive control is a *sealed logical batch*, not a page, HTTP request, employee or event partition. A batch can be a complete source snapshot, a manifest-bounded delta, or a deliberately defined time/event window with explicit completeness semantics. The terms must be specified by source contract.

### 2.2 Required safety properties

1. Every authoritative input path is intercepted before IGA identity mutation or provisioning based on the incoming batch.
2. An input is complete, versioned, deduplicated, attributable to a source, and immutable before evaluation. Missing rows in incomplete snapshots are not termination instructions.
3. Baselines are tenant/source/cohort-specific; changes are compared with the correct prior identity state and relevant historical context.
4. Detection covers deterministic integrity, abnormal count/rate, category distributions, transitions, cross-field correlations and hierarchy, and employee-level atypicality. Statistical models supplement hard invariants rather than replace them.
5. A sealed suspicious batch is held without downstream side effects. Review can release or reject the exact payload with recorded reason, role and authorization. Expiry never silently authorizes release.
6. The system distinguishes anomaly, estimated business impact and confidence/uncertainty. It does not assert that anomaly severity is a calibrated probability of a harmful HR incident absent evidence.
7. After release, delivery is traceable, idempotent to the extent supported by the downstream system, and reconciled. Detection, review and replay are separated from downstream compensation.
8. Model updates are based on separately validated observations. Quarantined and rejected inputs cannot normalize an ongoing incident.

### 2.3 Threat and failure scope

| Failure | Illustrative mechanism | Required countermeasure |
|---|---|---|
| Bulk overwrite | Default designation applied to 1,000 employees | Prior-state diff; concentration, counts and transition tests |
| Wrong but plausible updates | Grade/job-title codes swapped only within one department | Cohort baselines; transition matrix; mapping/version changes |
| Relationship corruption | Managers reassigned to a root node or cycles inserted | Graph invariants, fan-out changes, peer distributions |
| Partial source read | REST pagination error, missed final page, duplicated cursor | Source manifest, source watermark, unique-key/cardinality checks, no release |
| Valid mass reorganization | Planned department consolidation | Corroborated HR change manifest, human review, controlled regime change |
| Slow corruption | Small systematic changes over several weeks | Sequential monitoring, change-point tests, frozen reference windows |
| Access-policy amplification | Small identity change affects privileged memberships | Dry-run/impact estimate with policy and entitlement version |
| Delivery fault | HTTP timeout after partial success; replays | Durable outbox, target receipts, reconciliation, idempotency and compensation |
| Model poisoning | Accepted/released bad inputs enter learning loop | Delayed confirmed-label admission; protected baseline; shadow updates |
| Control-plane bypass | IGA still pulls the original HR endpoint | Exclusive credentials/network path, audit and fail-closed enforcement |

**Out of scope:** deciding whether an employee deserves a promotion; detecting compromised sessions; deriving individual intent; rebuilding payroll; replacing all IAM/IGA controls. An IGA remains the policy/provisioning authority.

