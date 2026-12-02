# NullShift | Source section 14.4

### 14.4 Fault-injection acceptance suite

| Test | Expected behavior |
|---|---|
| Change across multiple pages, one missing | Seal rejected or held; target receives no new generation |
| Same part repeated with identical hash, then conflicting hash | Idempotent identical retry; conflict invalidates or quarantines |
| Concurrent approval and rejection | Exactly one legal terminal decision via state version/CAS; other fails visibly |
| Reviewer changed payload or stale base | Approval rejected; new assessment required |
| Crash after approval DB commit before outbox send | Recover committed approved outbox once logically |
| Crash after target mutation before receipt | Reconcile effect or target idempotency; no blind replay of ambiguous operation |
| Network outage, timeout, DB/model unavailable | Hold; no auto-release; existing approved generation preserved |
| Unauthorized raw topic/endpoint or cross-tenant reviewer | Denied and audited; no raw content or side effects |
| Bad batch rejected followed by dependent delta | Hold until corrected/rebased; no divergent state |
| Model training sees unreviewed/quarantined rows | Training admission rejects; lineage proves exclusion |
| Realistic benign reorg mimics error distribution | Hold/abstain or allow only with independent authorization per policy; report ambiguity |
| Target rejects subset of approved operations | Mark partial/uncertain, reconcile and require controlled retry/compensation |

