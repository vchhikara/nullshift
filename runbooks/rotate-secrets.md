# Rotate secrets

Secrets are files in `var/secrets/` (mode 0600, folder mode 0700). They are never in git, logs or the environment. Rotate on a schedule, and at once after a suspected leak or when a person with access leaves.

| Secret | How to rotate | What breaks until you restart |
|---|---|---|
| Database login (`ns_release`, `ns_publisher`, `ns_reconciler`, `ns_ingestion`, `ns_assessment`, `ns_gateway`, `ns_training`, `ns_backup`) | `scripts/rotate_secret.sh <role>` | The services that use the login: restart them |
| `nsadmin` (database superuser) | By hand, see below | Migrations, tests, `add_tenant.py` |
| `review_session_key` | Delete the file, restart the review app. It makes a new key | Everyone is signed out |
| `review_pepper` | Delete the file, restart the review app | Employee codes (`emp-...`) change. Nothing else |
| `kcadmin` (Keycloak admin) | Change it in Keycloak, then write the new value into the file | `scripts/dev.sh start` |
| `iga_push_token`, `iga_readback_token`, `iga_mac_key` | Issue new values at the IGA, then replace the files | Publisher and reconciler. Change the IGA and the files in the same minute and restart both workers |

## Rotate one database login

```bash
scripts/rotate_secret.sh ns_publisher
systemctl --user restart nullshift-publish        # when installed as user services
```

The script writes the new file first, changes the password in PostgreSQL, then moves the file into place. Check: the service starts, and `scripts/dev.sh status` shows the database up.

## Rotate `nsadmin` by hand

1. Stop every service that uses the database.
2. Use `psql` as `nsadmin`: `ALTER ROLE nsadmin PASSWORD '<new>'`. Take the new value from `openssl rand -hex 24`.
3. Write the new value to `var/secrets/nsadmin` with `umask 077`.
4. Start the services.

## Check for a leak

```bash
for f in var/secrets/*; do v=$(tr -d '\n' < "$f"); [ ${#v} -ge 8 ] && echo "$(basename $f) in history: $(git log --all --oneline -S"$v" | wc -l)"; done
```

Every line must say 0.
