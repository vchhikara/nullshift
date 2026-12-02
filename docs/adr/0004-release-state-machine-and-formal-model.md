# ADR-0004: Release state machine, outbox and formal model

Requirements: GOV-01..05, GOV-08, STO-03, QA-01, QA-02

## Context

Release must bind the exact digest, base generation, versions and eligibility. Local atomicity does not give atomic remote effects. A compare-and-set on the batch row alone allows write skew: two batches with the same base generation could both be approved.

## Decision

1. One DB-backed state machine. States as in GOV-01. Every transition is `UPDATE ... WHERE state=$old AND version=$v`.
2. Lock order in every approval and dispatch transaction: first the identity-domain row (`SELECT ... FOR UPDATE`), then the batch row. Never the reverse.
3. The approval transaction checks `domain.approved_generation = batch.base_generation` and advances the domain pointer in the same transaction. It follows the `authorize` pattern in synthesis §10.3.
4. Two pointers exist per domain: `approved_generation` and `reconciled_generation`. A dependent batch builds on `reconciled_generation`. If the predecessor is `publishing` or `uncertain`, the next batch in that domain holds until reconciliation. Domains release serially at first.
5. The approval binds: candidate digest, base digest, release-plan digest, impact-estimate version, assessment ID and digest, model, feature, calibration and policy versions, scope, expiry and reviewer principal.
6. The approval transaction also writes the decision, the release plan and the outbox row. No network call runs inside it.
7. Dispatch order per domain: one lease per domain (or an advisory lock) with head-of-line processing. `SKIP LOCKED` is allowed only across different domains.
8. At dispatch, a compare-and-set from `approved` to `publishing` rechecks expiry, supersession and policy version. The publisher reads artifact bytes once, verifies the digest on those bytes and sends exactly those bytes.
9. Fencing tokens protect receipt and state writes in PostgreSQL only. They do not stop a request already sent. They do not bind a real IGA. Target safety comes from: operation IDs where the target supports them (declared per target under API-03), one publisher per domain, a target precondition (ETag or conditional request) where available, and the `uncertain` state. This limit is part of the threat model.
10. Ambiguous delivery moves the batch to `uncertain`. Only readback or an authenticated receipt moves it forward. No blind retry.
11. Formal model: TLA+ checked with TLC (tla2tools 1.7.4; a trivial model ran on OpenJDK 25). The model covers approve versus reject, supersession, stale base, lease expiry, crash and retry, uncertain delivery and dependent delta after rejection. Conformance: a model-based test drives the real PostgreSQL implementation with the same action traces. The model checks bounded instances. State the bounds and assumptions with every result.
12. Urgent revocation: separate role, endpoint and audit class. Revoke-only. Short expiry. It cannot release a candidate batch. Needs its own ADR in M1 (synthesis §10.5).

## Rejected alternatives

- Workflow engine (Temporal): adds a second authority. No measured need.
- Broker-based saga: adds ordering and dedup problems. No measured need.
- Tests without a model: weaker coverage of interleavings.
- Batch-row CAS only: allows write skew (see Context).

## Conditions that would change this decision

A state or actor set that the TLA+ model cannot cover within bounds. A measured lock or retry bottleneck on the state table. A target that supports atomic multi-operation transactions.
