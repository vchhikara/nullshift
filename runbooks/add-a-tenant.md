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

## Not covered by this page

A new tenant has no champion model. The detector cannot score a batch without one. The system then fails closed: the batch stays in the `sealed` state (it does not reach `held`), no assessment exists, and approval is refused. Training and promoting the first model has no operator command yet. See the production readiness report, section "Gaps that remain".
