# ADR-0016: Abandon an approval that never reached the target

Status: Accepted (2026-12-05). Replaces point 7 of ADR-0012. Gap register item: C5.
Requirements: GOV-01, GOV-03, GOV-08

## Context

Approval moves `identity_domain.approved_generation` from n to n+1 and writes one outbox row with `release_generation = n+1`. If that approval expires (7 days) or is stopped (ADR-0012 point 8) before any operation exists, the domain stays at n+1 and cannot reach `reconciled_generation`. Every later batch with base n is refused ("base generation is not the reconciled approved generation"). Only manual database work can repair it. Three things block a simple repair, and all three must change together:

1. The outbox key `UNIQUE (tenant_id, domain_id, release_generation)` keeps the dead row at n+1, so a new approval at n+1 collides.
2. `domain_guard` allows `approved_generation` only to stay or to advance by one.
3. The batch graph has no edge out of `approved` except `publishing`.

## Decision

1. New function `ns_release_abandon(batch, actor)`, `EXECUTE` for `ns_release` only. It runs in one transaction under the domain row lock.
2. It refuses unless all of these hold: the batch is `approved`, its outbox row is `pending`, no `operation` row and no `generation_activation` row exist for the batch (nothing was exposed), the outbox generation equals the domain approved generation (it is the newest release), and either `outbox.expires_at <= now()` or a `release_stop` row exists for the batch.
3. Effects: outbox status `abandoned`, batch state `abandoned` (new state, new edge `approved -> abandoned`), `approved_generation` goes back by one, one `release_abandon` audit row.
4. The outbox key becomes a partial unique index `(tenant_id, domain_id, release_generation) WHERE status <> 'abandoned'`. The abandoned row stays as history. It is not deleted and not renumbered. A new approval at the same generation then works.
5. `domain_guard` allows `approved_generation` to go back by one only when the outbox row for the old generation of that domain has status `abandoned`, and `reconciled_generation` still does not move back. The outbox status `abandoned` is set only by this function (no role has a column right for it).
6. A batch that was exposed (operation or activation exists) is never abandoned. It follows ADR-0011: reconcile or manual recovery.
7. The TLA+ model has an `Abandon` action, bug switch `AbandonExposed` (abandon after a send) and the existing invariants must still hold.

## Rejected

- Delete or renumber the abandoned outbox row: loses history and breaks the one-release-per-generation proof.
- A direct pointer decrement by an administrator: no audit, no check that nothing was sent.

## Limits

- The abandoned batch is dead. A new batch with the same base must be sealed and reviewed again.
- Expiry uses the database clock. A batch may be abandoned seconds after expiry, never before.
