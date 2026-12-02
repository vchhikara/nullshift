## 5. Direct solution analysis

### 5.1 Closest products and interception semantics

| Product / feature | Trigger | What is stopped or staged | Decision/recovery | Critical limitation |
|---|---|---|---|---|
| Omada staged import thresholds [D01] [D02] [D03] | Configured percentage of changed/created/deleted objects | Import commit for supported collector/content modes | Owner accepts staged changes or rejects; subsequent import handles outcome | Not learned per-attribute distribution; initial/zero and content-type semantics need tests; Horizon differs |
| Veza Predictive Safety Limits [D04] | Projected workflow/policy change count exceeds configured limit | Tasks before execution, according to release note | Admin review behavior must be validated for current SKU | Source ingestion may already have occurred; no proof of adaptive ML, payload identity or transactional release |
| SailPoint IdentityIQ identity process thresholds [D06] [D07] | Count or percentage of identities meeting applicable processing condition | Applicable identity refresh/lifecycle processing | Correct source/configuration, rerun or operational handling | Not a full source-batch gateway; scope and processing mode matter |
| Entra accidental deletion prevention [D09] | Fixed deletion count threshold | Pending deletions in applicable provisioning cycle | Allow pending deletes or fix and restart | Does not establish interception of designation/manager updates |
| Okta import safeguards [D12] [D13] | Fixed app/org unassignment percentage | Affected imports paused/roadblocked | Resume or cancel | Group-rule changes due to profile property changes can bypass safeguard scope |
| midPoint task thresholds/simulation [D14] [D15] | Configured task/object policy or explicitly invoked preview | Task/activity can suspend; simulation computes proposed effects | Operator can review, adjust, rerun | Earlier object changes may have occurred; preview is not atomic admission control |
| One Identity Manager process limit [D22] | Process-generation count/limit | Affected queued process execution | Operator can reactivate relevant processing | Does not imply upstream batch was rejected before identity state changes |
| SAP Identity Provisioning deletion thresholds [D25] | Configured target deletion counts | Certain delete operations | Correct configuration/data, rerun | Deletes rather than general attribute-change anomalies |

### 5.2 Why the closest products are not interchangeable

Omada provides a particularly strong **source-import** precedent. Veza provides a particularly strong **prospective lifecycle impact** precedent. SailPoint IdentityIQ provides a strong **lifecycle event processing threshold** precedent. The three represent different blast-radius boundaries. An implementation may use all three patterns together; none publicly establishes the complete ML/approval/replay chain required by NullShift.

### 5.3 Other direct candidates and disambiguation

- **Saviynt:** public REST connector and API documentation establish relevant integration surface; Terraform user-import parameters include threshold-related fields. The semantics of full-batch hold, relevant field types, approval, re-entry and adaptive detection remain **UNKNOWN**. Do not mark unsupported solely because a customer manual was unavailable. [D20] [D21]
- **CyberArk:** current provisioning materials describe JML, HR integration and AI-supported access profiles; SEC filing confirms historical lifecycle, flows and Zilla acquisition. CyberArk was acquired by Palo Alto Networks on 11 February 2026 [D43]. These are entitlement/lifecycle capabilities, not proof of learning HR attribute changes. [D23] [D24]
- **Ping Identity:** Workday provisioning and authoritative-source mapping plus configurable workflows and PingIDM managed-object validation provide extension points. A per-object script can reject an update but cannot independently prove whole-batch withholding before any write. [D26] [D31] [D32]
- **IBM Verify:** feeds, mappings and workflow involvement cover source integration and identity transitions. Some workflows operate on individual entries, and role enrollment can have separate behavior. No documented complete learned batch gate was established. [D33] [D34]
- **Oracle Identity Governance:** reconciliation, validation, matching, bulk processing and retry are documented. Validation is not equivalent to distribution monitoring or rollback of a full HR batch. [D35]
- **SecurEnds:** public descriptions establish an IGA/JML positioning, with limited public technical evidence of the exact boundary. [D36]
- **Radiant Logic:** especially relevant to a source-centric identity integrity layer: identity mapping, relationship graph, configurable controls and remediation. It is a better comparator for identity data integrity than a login-risk detector. No evidence of synchronous adaptive admission control across a sealed HR batch. [D27] [D28] [D29] [D30]

