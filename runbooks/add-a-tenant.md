# Add a tenant

A tenant is one customer. It has its own rows, walled off in the database. Adding one takes three steps.

1. **Create the tenant, one domain and one HR source.** Run:

   ```bash
   uv run python scripts/add_tenant.py --name "Acme" --source-id hr-acme --dry-run
   uv run python scripts/add_tenant.py --name "Acme" --source-id hr-acme
   ```

   The first command shows the ids it would create. The second writes them. A tenant with the same name is never changed: the script prints the existing ids and stops. Keep the printed `tenant` and `domain` ids.
2. **Give people access.** In Keycloak (realm `nullshift`) create each user. Set the attribute `tenant` to the tenant id and `domains` to the domain id. Give the realm role `reviewer` or `approver`. A token carries exactly one tenant. The database refuses any other.
3. **Tell the workers.** Add the tenant id to `NS_WORKER_TENANTS` in `~/.config/nullshift/env` (comma separated). Restart `nullshift-publish` and `nullshift-reconcile`.

## Check

- Sign in as the new user. The batch list is empty. It does not show another tenant's batches.
- `scripts/add_tenant.py` with the same name prints `"created": "no"`.

## Make the first model

A new tenant has no champion model. Until one exists the system fails closed: a batch stays `sealed`, it does not reach `held`, and no assessment exists.

Put the tenant's clean history in one folder. Use one canonical NDJSON snapshot per day, named `YYYY-MM-DD.ndjson`. You assert that this history is clean. The first day is the baseline. Keep at least 91 consecutive days (60 for training, 30 for calibration, plus the baseline).

```bash
uv run python -m nullshift.training.first_model --tenant <tenant id> --history <folder> --actor <your name> --db nullshift_dev
```

The command replays the days through the same extractor the live path uses, fits and registers the first model, makes it champion (the actor is the person on record who approves it) and saves the warm-up scoring state of the domain. Add `--domain <domain id>` when the tenant has more than one domain. It prints the model id. It refuses a tenant that already has a champion, a domain that already has saved state, and a history that is too short. After it ran, the next sealed batch of the tenant becomes `held` and gets an assessment.

Later batches advance the saved state only after they are reconciled and labelled `verified_clean` (see ADR-0015).
