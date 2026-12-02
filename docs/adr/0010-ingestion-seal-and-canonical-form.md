# ADR-0010: Seal, canonical form and digests

Status: Proposed (2026-12-03). Written by the build session. Not reviewed.
Requirements: ING-01..06, STO-02, GOV-02

## Decision

1. Canonical form is NDJSON: one row per line, keys sorted, no spaces, UTF-8, rows sorted by external ID. Parquet is not byte-stable across library versions, so it is not used for digests.
2. Digests are SHA-256, lowercase hex. Part digest covers the raw part bytes. Raw digest covers the ordered list of part digests. Canonical digest covers the full candidate state. Diff digest covers the diff artifact. Manifest digest covers the manifest text, which holds all digests, the scope, the base generation, the source generation and the rules version.
3. `batch.candidate_digest` is the manifest digest. An approval therefore binds the exact manifest and, through it, every artifact.
4. A snapshot seals only with a complete proof: part count, row count and part digests from the source match what the client received. A delta seals only if its `from_generation` equals the source generation of the base batch.
5. Absent rows in a complete snapshot appear as `removed` in the diff. They never apply as deletions by themselves. A delta deletes only with an explicit tombstone.
6. Integrity rules (duplicate ID, bad status value, dangling manager, cycle, self-manager) are deterministic. Blocking violations are written into the manifest. Approve refuses a batch that has no manifest or has a blocking violation.
7. The ingestion role may create batches in `receiving` and move them to `sealed`. The assessment role may move `sealed` to `assessing` to `held`. Row policies limit both.
8. Artifacts live in `root/<tenant>/<digest[:2]>/<digest>`. Files get mode 0444. Finalize order: stage, fsync file, rename, fsync directory. Artifacts exist before any database row refers to them.

## Rejected alternatives

- Parquet digests: not byte-stable.
- Seal with partial parts and a flag: an incomplete batch would exist as a releasable row.
