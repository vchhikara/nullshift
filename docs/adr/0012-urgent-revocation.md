# ADR-0012: Urgent revocation path (task cp-revoke-adr)

Status: Proposed (2026-12-03). Design only. No code in M1c.
Requirements: GOV-07, GOV-03, SEC-01
Source: synthesis section 10.5 (summarised, not copied).

## Context

A reviewer sometimes must remove access fast (a leaver, a compromised account) when the normal batch gate would take hours. The gate must not become a bypass.

## Decision

1. A separate role `ns_revoker`, a separate endpoint and a separate audit class (`revocation`).
2. The path is revoke-only. Allowed actions: disable an identity, remove a named entitlement, remove a named role. Granting, creating, and any attribute change are refused by the function, not by the caller.
3. It sends an operation, never a batch. It uses the push mode and the same operation-ID, ATTEMPTED, UNCERTAIN and readback rules as ADR-0011.
4. Scope: one tenant, one domain, a list of at most N subjects (N set by policy, default 25). A bigger set goes through the normal gate.
5. The request carries a short expiry (default 15 minutes) and the reviewer principal. Separation of duties: the requester differs from the approver. A policy may require two approvers for privileged subjects.
6. The ledger oracle test: every revocation effect maps to a revocation record with a principal, and no revocation effect adds or changes access.
7. Expired unexposed approvals: a release with `expires_at` in the past and status pending can be marked abandoned by `ns_release` through a new function that also moves the domain approved pointer back by one under the domain lock, only while no operation row exists. This lifts the stuck-domain case in ADR-0011. It needs a migration that relaxes `domain_guard`. Not built yet. Warning (reviewer review): the abandoned outbox row still holds generation n+1 under `UNIQUE (tenant, domain, release_generation)`, so a new approval at n+1 would collide. Point 7 must also retire or renumber that row. Do not build it as written.

## Rejected

- A flag on the normal release that skips assessment: becomes a general bypass.
- Direct IGA access for administrators: no audit, no readback.

## Conditions that would change this

A target that cannot take operation-level revokes. Then revocation runs as a serialized verified job.
