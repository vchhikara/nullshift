# Start the review screen on this computer

One command starts the database, Keycloak, demo data and the review app. Run it from the repository root as a normal user. The script refuses to run as root.

```bash
scripts/dev.sh start
```

Then open <http://127.0.0.1:8400/batches>. The browser goes to the Keycloak sign-in page. Use `rita` (reviewer) or `alan` (approver). The password is random. It is in `var/secrets/kc_users` (mode 0600, not in git).

Check and stop:

```bash
scripts/dev.sh status
scripts/dev.sh stop
```

`stop` ends the review app and Keycloak. The database stays up, because other work may use it. `scripts/dev.sh stop --db` stops the database too.

## What `start` does

1. Starts PostgreSQL (`scripts/pg/pg.sh start`) when it is down.
2. Starts Keycloak 26.8.2 in dev mode on 127.0.0.1:8180 (log `var/kc/kc.log`, pid `var/kc/kc.pid`).
3. Creates the database `nullshift_dev` with `scripts/dev_seed.py`: one demo tenant and 30 held batches with synthetic evidence. It does nothing when the tenant exists.
4. Rebuilds the realm `nullshift` with `deploy/oidc/setup_realm.py`. This gives a new sign-in password at every start and ties the users to the demo tenant.
5. Starts the review app on 127.0.0.1:8400 (log `var/review.log`, pid `var/review.pid`).

## Limits

- Dev mode only: HTTP, embedded H2 database, no TLS. Use it on one computer.
- Two logins decide a batch: `rita` recommends, `alan` approves. One person cannot do both.
- The tests `tests/sec/test_keycloak.py` and `tests/sre/test_browser_keycloak.py` rebuild the realm. Run `scripts/dev.sh start` again after them.
- Sessions live in the app process. A restart signs everyone out. The key set of Keycloak is read at start.
- Changing the realm keys or rebuilding the realm while the app runs gives "invalid token" until you start again.

Settings (environment): `NS_KC_URL`, `NS_REVIEW_PORT`, `NS_REVIEW_DB`, `NS_SECRETS`.
