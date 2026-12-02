### 17.2 Transactional reliability and formal properties

Test invariants as properties, not just example-path assertions:

- **Noninterference before authorization:** any arbitrary sequence of ingestion, invalidity, assessment, reviewer reads, rejection, stale/failed approval and crashes must produce zero new approved-generation exposures or target effects attributable to those candidates. Authorized emergency actions are separately labeled and excluded only by explicit scope.
- **Immutability and exact binding:** altered part, canonical payload, base, policy, evidence, target plan or expired authorization cannot reuse prior approval. Old evidence remains retrievable under permissions.
- **Ordering:** at most one active unreconciled dependent release per identity domain; rejected/unknown predecessor blocks next dependent publication until linked resolution. Independent domains remain independent.
- **Idempotency and effect uncertainty:** repeated same requests/parts/reviews/authorized operations do not produce duplicate logical intent/effects where supported; conflicting duplicates rejected; unknown remote effect never retried blindly.
- **Isolation:** principals cannot read or change another tenant's data, models, decisions, approved artifacts or target; no scorer/publisher direct authority; all transitions authorized and audited.
- **Adaptation:** no unverified/unknown/fault/withdrawn observations enter active training; dataset/feature/cutoff lineage reproducible, rollback restores compatible bundle.

Implement state machine/property-based tests generating transition sequences with crashes, concurrency and arbitrary stale inputs, and optionally a small model-checkable specification (e.g. TLA+ or equivalent) for release/outbox/ordering safety under stated assumptions. A model checker verifies its abstraction, not actual code/network. Port invariant tests to PostgreSQL with independent concurrent connections, real auth principals, different DB roles, isolation/serialization conflicts, RLS and permission assertions. Test multi-process lease expiry, fencing, race approval/rejection, policy change while evaluating/dispatching, DB restart, corrupted artifact, source resume and target timeout. Include an independent mock target ledger that can expose any unauthorized effect; if source/target mock is the same transaction/database, it cannot model real distributed failure. Test separate process/DB and HTTP connections. No production claim until end-to-end authorized integration and security tests.

