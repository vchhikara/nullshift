# ADR-0011: Delivery through database functions, leases and fencing tokens

Status: Accepted for M1c (2026-12-03). Builds on ADR-0004 and ADR-0009. One external review before the work. Its advice is applied: the publisher stays unable to read `batch`, `ns_release` is limited to its own edge, and the gateway role comes from `scripts/pg/pg.sh roles`.
Requirements: GOV-03, GOV-04, GOV-08, GOV-09, API-03, API-04, SEC-02

## Decision

1. Publisher, reconciler and gateway have no direct write right on release tables. They call `SECURITY DEFINER` functions owned by `ns_owner` (migration 0003). The owner stays under forced row security, so `app.tenant` still scopes every function. `EXECUTE` is revoked from PUBLIC and granted per role.
2. One lease row per (tenant, domain). `ns_acquire_lease` returns a token that only grows. A live lease held by another holder gives NULL. Every state-changing function calls `ns_fence_ok`, which checks token equality and expiry in SQL. A stale or expired worker cannot commit.
3. Fencing protects PostgreSQL state only (ADR-0004 point 9). A request already sent is not stopped. Target safety rests on operation IDs, one publisher per domain, the ATTEMPTED record and the UNCERTAIN state.
4. Operation ID is uuid5 of (tenant, target, release generation, action). A restarted worker reuses it. Pull operations use the batch ID in place of the generation.
5. Attempt states: NOT_SENT, ATTEMPTED, CONFIRMED, UNCERTAIN, MANUAL. ATTEMPTED is committed before the send. A trigger lists the legal edges. UNCERTAIN has no edge back to a send state, even for the table owner.
6. Error classes: connect failure (`ConnectError`, `ConnectTimeout`, `PoolTimeout`) is provably not sent: bounded retry with exponential backoff and jitter. Every other transport error, every 202, 4xx, 5xx and unauthentic acknowledgement is UNCERTAIN. Only HTTP 200 with a valid HMAC receipt for this operation and payload digest gives CONFIRMED.
7. A leftover ATTEMPTED operation (crash) becomes UNCERTAIN when the next lease holder claims the batch. It is never sent again.
8. Reconcile needs an authenticated readback. `ns_reconcile` checks the readback digest against the sealed payload digest. The only way to move `reconciled_generation` is this function. After `manual_after` readbacks without proof the operation and batch go to manual recovery. No automatic resend after UNCERTAIN.
9. `ns_release` may only decide a held batch (restrictive policy). This closes a direct-publication bypass in migration 0001, where `ns_release` could have moved a batch to publishing or reconciled.
10. Publisher read access: `ns_release_view` returns the manifest only for a batch with an outbox row and a valid fence. The publisher has no `SELECT` on `batch`.
11. Gateway (ADR-0009): activation fence in `ns_gw_activate` (state, expiry, supersession) plus a recheck of the sealed bytes. Cursors are HMAC-signed and bind tenant, target, domain, generation, batch, reader lease and expiry. The key comes from the environment. A reader lease keeps its pinned generation readable after a newer one is active.
12. Publisher scheduling: head of line per domain (`DISTINCT ON`), a budget per run (backpressure), a rotating start across tenants (fairness).

## Limits

- The readback MAC key is shared between the mock IGA and NullShift. A real target needs its own receipt scheme.
- Only the database function checks the readback digest. The database cannot check the MAC. The reconciler role is trusted to report readback honestly.
- An approval that expires before first exposure leaves the domain at `approved_generation = base + 1` with no way forward except manual recovery. ADR-0012 sets the repair path.
- One lease serves publisher and reconciler. A long send can outlive the lease. The late write is then refused and the operation stays ATTEMPTED, then UNCERTAIN.
- The artifact store has no access control of its own beyond the tenant directory. Publisher and gateway share the store path in tests.
- The TLA+ model covers push mode. Delivery has no trace-based conformance test yet.
- Amended 2026-12-03 (migration 0004): a pulled batch now goes approved -> publishing -> uncertain inside the activation function. Its operation starts as UNCERTAIN, so batch and operation agree (`OpMatchesState`). `model_invariants` in `tests/delfix.py` checks this on real rows.
