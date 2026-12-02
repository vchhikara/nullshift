## ING - ingestion, data model and identity semantics

| ID | Required implementation | Acceptance evidence |
|---|---|---|
| ING-01 | Versioned authoritative source contracts: full snapshot versus delta, generation and cursor semantics, expected coverage, explicit tombstones, stable external identity IDs, schema and field ownership, source authentication and sequence | Contract tests for missing, duplicate and inconsistent pages, duplicate IDs, reorder, malformed payload and conflicting sequence; no target effect on incomplete input |
| ING-02 | Immutable complete batch sealing, tenant/source/domain-scoped manifest, raw/canonical digests, unique part hashes and bounded payload processing | Repeated identical part idempotent, conflicting part held; digest tampering and oversize/decompression rejected; explicit complete-source proof |
| ING-03 | Typed canonical identity model; distinguish absent/null/delete/inactive/terminated; attribute authority; taxonomy and mapping versions, source/candidate/approved/applied/reconciled state separation | Point-in-time diff and replay golden fixtures; mapping/schema evolution, identity merge/split or ID reuse policy; absent row not deletion without complete authorized source semantics |
| ING-04 | Bitemporal evidence (effective time, observed/ingested time, decision time), provenance and historical base generation | Late correction test proves previous decisions reproducible, not rewritten; stale or missing predecessors blocked |
| ING-05 | Deterministic semantic validation and graph checks independent of scores; manager IDs, valid relation types, cycle/orphan rules configurable | Invalid but statistically normal batches held; graph and business schema constraints exercised |
| ING-06 | Independent mock HR HTTP service with snapshot/delta, generation-pinned pagination, retries, faults and realistic versions | End-to-end contract tests use actual HTTP and separate processes/credentials; do not merely call internal methods |

