# ADR-0009: Pull gateway is the primary delivery mode, push is the second

Requirements: GOV-03, GOV-08, GOV-09, API-03, API-04
Source: synthesis §10.4 (read in full).

## Context

The baseline allows an approved-only publisher or a pull gateway. The choice sets the credential model, the readback semantics and what counts as a target effect. Stock IGAs such as midPoint usually pull from a resource through a connector. Some IGAs accept inbound REST or SCIM operations.

## Decision

1. Pull is the primary mode for identity-attribute generations. NullShift exposes only the last active approved generation through an approved-only endpoint. The IGA credential cannot read raw, candidate or quarantined data.
2. Activation fence: the release authority reserves a generation. The endpoint activates it after rechecking eligibility, before first exposure. It records activation and a reader lease. If release is revoked or expired before first exposure, the previous generation stays served.
3. Pagination: every cursor binds tenant, target, release, generation and expiry (opaque signed cursor or durable server token). A generic endpoint that serves the current pointer for every page is not allowed. It would mix generations.
4. Retention: keep the previous immutable generation until all readers finish or are invalidated.
5. Dependent releases pause after first exposure until the import completes and reconciles. No rollback of visibility before reconciliation.
6. Push is the second mode. It serves operation-level effects (for example a revoke-only urgent path and grants through a SCIM-like API). Authorization and outbox commit before any network call. Operation keys bind tenant, target, release ID, canonical action, subject, entitlement and expected version. An operation is marked `ATTEMPTED` before send. HTTP 200 or 202 is not proof of effect. Readback decides.
7. Each target declares its capabilities (generation pinning, idempotency, conditional update, readback, rate limits). A target that cannot pin a generation or cannot show a failed full import is limited to serialized verified jobs, or rejected (API-03).
8. The mock IGA implements both modes with an independent ledger and injected faults (mid-import new generation, lost acknowledgement, 202 then delayed apply, partial chunk).

## Rejected alternatives

- Push only: does not match the common connector pattern and gives weak pinning tests.
- Pull only: cannot test operation IDs and uncertain delivery (GOV-08).
- Shared current-pointer endpoint: mixes generations.

## Conditions that would change this decision

A real target that supports only one mode. Then keep the safety tests for that mode and mark the other as not applicable with the reason.
