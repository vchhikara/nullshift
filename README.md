# NullShift

NullShift sits between an HR system and an identity governance system (IGA). It holds unusual HR changes before they reach the IGA. A person must approve a held batch. Only then does NullShift let the batch through.

NullShift is a private engineering assessment. It is not a product. No license has been chosen.

## The idea in four lines

1. The HR system sends a batch of changes (people added, removed or changed).
2. NullShift seals the batch, checks it, and scores how unusual it is.
3. A person reads the batch in a review screen. One person recommends. A different person approves.
4. Only an approved batch goes to the IGA. A timeout, an error or a broken detector never releases anything.

## Safety rules in plain words

- **Nothing moves without a decision.** No change reaches the IGA unless a recorded decision allows it. The decision names the exact batch contents (its fingerprint), the version, and the model that scored it.
- **The detector only advises.** It can hold a batch. It can never release one.
- **Fail closed.** A missing answer, a crashed worker, a dead service or a late reply all mean "do not release".
- **No blind retry.** When a send has an unclear result, NullShift does not send again. It reads the IGA back, and a person decides.
- **Two people.** The person who recommends cannot approve the same batch.
- **Tenants are walled off.** The database itself stops one customer from reading another customer's rows.

The full list is in [CONTRIBUTING.md](CONTRIBUTING.md) (section "Safety invariant") and in the [threat model](docs/threat-model/threat-model.md).

## Picture

```
 HR system ──► ingest ──► seal ──► assess ──► HELD ──► review screens ──► decision
 (source)      (fetch)    (freeze)  (score)    │        (Python, Rust)    recommend + approve
                                              │                              │
                                       nothing leaves                        ▼
                                                                        outbox (database)
                                                                             │
                              publisher worker ──► IGA ◄── reconciler worker (read back)
                              (one lease per domain)       confirms, or marks "uncertain"

 Everything above is stored in PostgreSQL (row-level security per tenant) and in write-once artifact files.
 Sign-in is OpenID Connect (Keycloak). Each person has a tenant, domains and a role.
```

## Quick start (one computer, no root, no Docker)

You need Linux, `uv`, Rust (`cargo`) and `curl`. Run all commands from the repository root.

```bash
scripts/pg/pg.sh install     # once: unpack PostgreSQL 18 without root
scripts/pg/pg.sh init        # once: create the cluster, roles and secrets in var/secrets
uv sync                      # Python packages, locked
scripts/dev.sh start --ui    # database, Keycloak, demo data, review app, Rust screen
```

Then open <http://127.0.0.1:8500/batches> (Rust screen) or <http://127.0.0.1:8400/batches> (Python screen).

### How to log in

Two demo people exist. Sign in as `rita` (reviewer) or `alan` (approver). The password is random. It is in `var/secrets/kc_users`:

```bash
cat var/secrets/kc_users
```

To decide a batch: sign in as `rita`, open a batch, choose "Recommend approval". Sign out. Sign in as `alan`, open the same batch, choose "Approve". Then confirm. The demo does not run the delivery workers, so approval stops at the outbox.

Stop everything with `scripts/dev.sh stop` (add `--db` to stop the database too). Status: `scripts/dev.sh status`.

## Run the tests

```bash
scripts/pg/pg.sh start
uv run pytest tests -q                         # Python, real PostgreSQL, separate mock HR and mock IGA processes
uv run ruff check scripts tests src && uv run mypy
(cd ui-rs && cargo test)                       # Rust; start the stack first: scripts/dev.sh start
uv run python scripts/mutation_check.py        # breaks one safety rule at a time. The tests must fail each time
```

The latest counts and results are in [docs/evidence/production-readiness.md](docs/evidence/production-readiness.md).

## Where to read next

| You are | Read |
|---|---|
| A reviewer or approver | [Operator guide](docs/operator-guide.md) and [Glossary](docs/glossary.md) |
| An operator | [Runbooks](runbooks/README.md) and [Deployment](runbooks/deployment.md) |
| A developer | [Docs index](docs/README.md), [PLAN.md](PLAN.md), [Progress.md](Progress.md), [CONTRIBUTING.md](CONTRIBUTING.md) |
| Checking safety claims | [Threat model](docs/threat-model/threat-model.md), [docs/plan-detail.md](docs/plan-detail.md) section 8 |

## What this is not

It is not tested against a real IGA product (see [docs/evidence/real-iga-blocked.md](docs/evidence/real-iga-blocked.md)). It has not run at 1 million rows. The sign-in provider in this repository runs in Keycloak dev mode. The [deployment runbook](runbooks/deployment.md) lists what a real deployment must change.
