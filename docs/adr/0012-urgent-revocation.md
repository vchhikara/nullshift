# ADR-0012: Urgent revocation path (task cp-revoke-adr)

Status: Accepted (2026-12-05) for the release stop, points 8 to 11. Points 1 to 6 (sending identity revocations to the target) stay a design and are not built. Point 7 moved to ADR-0016.
Requirements: GOV-07, GOV-03, SEC-01
Gap register item: C4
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
7. Expired or stopped unexposed approvals: see ADR-0016 (abandon an approval). It replaces the earlier text of this point, which would have broken the outbox key.
8. The release stop (built, migration 0015). The login role `ns_revoker` has `EXECUTE` on one function, `ns_release_stop(batch, reason, actor)`, and no other right. It cannot approve, reject, publish, reconcile or change any pointer, and it cannot read `batch` or `decision`.
9. A stop writes one append-only row in `release_stop` and one `release_stop` audit row. The row is permanent for that batch. Nothing undoes it. A new batch must be reviewed and approved to continue. This is why the path is revoke-only: it can only remove the ability to send.
10. A trigger refuses every step that starts a send for a stopped batch: `approved -> publishing` (push claim and pull activation) and `NOT_SENT -> ATTEMPTED`. The check is in SQL, so no caller can skip it. A stop does not undo an effect already sent. It also never moves a state: reading back, reconciling and manual recovery still work for a stopped batch.
11. A stop is allowed for a batch in `approved`, `publishing` or `uncertain`. It needs no second person, because it only reduces what the system can do. The actor and the reason are recorded. Acceptance test: a login with only the `ns_revoker` rights stops an approved release, the publisher then cannot claim or attempt it, and the same login is refused when it tries to approve, insert a decision or change a batch (`tests/gov/test_release_stop.py`). The TLA+ model has a `Stop` action and the invariant `StopMeansNoNewAttempt` (`formal/`).

## Limits

- The stop does not recall a request that already left the host. The operation then ends in UNCERTAIN, CONFIRMED or MANUAL as ADR-0011 says.
- `ns_revoker` is a login made by `scripts/pg/pg.sh roles` (add it to its role list). The migration grants `EXECUTE` only when the role exists.

## Rejected

- A flag on the normal release that skips assessment: becomes a general bypass.
- Direct IGA access for administrators: no audit, no readback.

## Conditions that would change this

A target that cannot take operation-level revokes. Then revocation runs as a serialized verified job.
