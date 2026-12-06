# Safety invariant

NullShift is a private admission controller. It detects unusual HR identity changes before an identity governance (IGA) platform changes identities or access. Every change to this repository must keep the rules below true.

## The invariant

No target-bound operation attributable to a candidate batch may occur without a durable authorized decision.

The decision binds:

- the exact sealed payload digest
- the correct base generation
- the source and identity-domain order
- the assessment, model, feature and policy versions
- the current eligibility

## Rules that follow from it

- A detector never has release authority. A normal batch still needs the integrity and release policy.
- The system never releases a batch on a timeout, a failed detector, missing evidence, a dead letter or a service outage.
- After an ambiguous target effect there is no blind retry. A rejection is not a rollback.
- Model approval is not batch authorization. Batch approval is not training eligibility.
- Two different people take part in a release. A reviewer recommends. A different approver approves.
- Tenants are isolated by PostgreSQL row-level security.

## Where the rules are tested

- Requirement IDs and their tests: [plan-detail.md](plan-detail.md), section 8.
- Safety rules broken one at a time on purpose: `scripts/mutation_check.py`. Every mutation must make a test fail.
- Formal model of the release state machine: `formal/`.
- Threat model: [threat-model/threat-model.md](threat-model/threat-model.md).
