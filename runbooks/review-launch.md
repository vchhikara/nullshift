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

## LAN mode (opt-in): open the Rust UI from other devices

```bash
scripts/dev.sh start --lan          # address of the default-route interface
NS_LAN_IP=192.168.1.9 scripts/dev.sh start   # or name the address yourself
scripts/lan_check.sh                # curl checks against the running stack
```

Then open `http://<address>:8500/batches` on another device and sign in as `rita` or `alan`. The password is in `var/secrets/kc_users` (mode 0600). The default is still loopback only. `scripts/dev.sh stop` ends LAN mode.

**Read these warnings first.**

- **Clear text.** The LAN mode uses HTTP. The sign-in password and the session cookie cross the network without encryption. Anyone who can see the network traffic can read them. Use it only on a network you trust.
- **Keycloak dev mode.** Keycloak runs in dev mode (embedded database, no TLS). It is not meant for a network.
- **Admin console.** Keycloak has no path rules of its own. A small filter (`src/nullshift/review/kc_gate.py`) listens on the LAN address at port 8180 and forwards to Keycloak on 127.0.0.1. It answers 403 for `/admin`, `/realms/master`, `/metrics`, `/health` and for the password grant (the test client). It answers 421 for any Host other than `<address>:8180`. So the admin console is not reachable from the network. The filter is a development tool. It is not a full web firewall.
- **Sign-in page.** Anyone on the network can open the sign-in page and try passwords. Sessions live in process memory.
- **Cookies.** No Secure flag (it would stop the cookie on HTTP). They keep HttpOnly and SameSite=Lax.

What is open and what is closed:

| Port | Service | Listens on |
|---|---|---|
| 8500 | Rust UI | the LAN address only |
| 8180 | Keycloak filter | the LAN address only |
| 8180 | Keycloak itself | 127.0.0.1 |
| 8400 | review app (Python) | 127.0.0.1 |
| 54329 | PostgreSQL | 127.0.0.1 |

Nothing listens on 0.0.0.0, so the tailscale and bridge interfaces stay closed. The launcher accepts only a private address (10/8, 172.16/12, 192.168/16). The realm registers the exact URIs `http://<address>:8500/callback` and `http://<address>:8500/signed-out`, with no wildcards. The Rust UI accepts only the Host `<address>:8500`.

Tests in LAN mode: `scripts/lan_check.sh`, and `NS_LAN_IP=<address> cargo test --test lan -- --ignored` from `ui-rs/`. The pytest and cargo default tests rebuild the realm. Run `scripts/dev.sh start --lan` again after them.

## Demo names and rebuild

The demo evidence carries placeholder names such as "Sample Person 0017" (clearly fake, made from a hash of the HR id, so one id always gets one name). Both review screens show them as "Sample Person 0017 (emp-1a2b3c4d)". A real HR feed has no name field. Production rows show only the employee code. The real assessment producer never emits a name (a test checks this).

Demo data made before this change has no names. To get them, rebuild the demo database:

```bash
uv run python scripts/dev_seed.py --rebuild
scripts/dev.sh start --ui
```

`--rebuild` drops the database `nullshift_dev` and builds it again with 30 held batches. The name of this database is fixed in the script, so no other database is touched. Decisions that you made in the demo are lost. The review app must be started again afterwards (`dev.sh start` does this).

## Limits

- Dev mode only: HTTP, embedded H2 database, no TLS. Use it on one computer.
- Two logins decide a batch: `rita` recommends, `alan` approves. One person cannot do both.
- The tests `tests/sec/test_keycloak.py` and `tests/sre/test_browser_keycloak.py` rebuild the realm. Run `scripts/dev.sh start` again after them.
- Sessions live in the app process. A restart signs everyone out. The key set of Keycloak is read at start.
- Changing the realm keys or rebuilding the realm while the app runs gives "invalid token" until you start again.

Settings (environment): `NS_KC_URL`, `NS_REVIEW_PORT`, `NS_REVIEW_DB`, `NS_SECRETS`, `NS_LAN_IP`.
