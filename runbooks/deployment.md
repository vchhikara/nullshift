# Deploy, upgrade and roll back

This page installs NullShift as systemd **user** services. It needs no root and no container. Read "What a real deployment must change" before you use this for anything but a trial.

Run all commands from the repository root as a normal user.

## What you get

| Unit | What it runs | Port |
|---|---|---|
| `nullshift-postgres` | The private PostgreSQL 18 cluster (`scripts/pg/pg.sh`) | 127.0.0.1:54329 |
| `nullshift-review` | Review app and API (Python) | 127.0.0.1:8400 |
| `nullshift-ui` | Review screen (Rust) | 127.0.0.1:8500 |
| `nullshift-publish` | Sends approved batches to the IGA | none |
| `nullshift-reconcile` | Reads the IGA back, settles uncertain sends | none |
| `nullshift-backup` and `.timer` | Nightly backup (`python -m nullshift.ops backup`) | none |

Each unit runs with `NoNewPrivileges=yes` and `PrivateTmp=yes`. The services can write only below `var/`. The workers log JSON lines to the journal.

## Install

1. Prepare once (see [local-deploy.md](local-deploy.md)): `scripts/pg/pg.sh install`, `scripts/pg/pg.sh init`, `uv sync`.
2. Write the units and the settings file. Nothing starts yet.

   ```bash
   scripts/install.sh
   ```

   The script builds the Rust screen when needed, writes `~/.config/systemd/user/nullshift-*`, writes `~/.config/nullshift/env` (mode 0600, kept when it exists), and checks every unit with `systemd-analyze`.
3. Open `~/.config/nullshift/env`. Every setting has a comment. The file holds no secrets. Secrets are files in `var/secrets` (mode 0600, folder 0700).
4. Start the sign-in provider (Keycloak) and create the realm. The units do not include Keycloak. The review app refuses to start while it cannot read the signing keys. A production Keycloak is yours to run (see "What a real deployment must change"). For a trial on this computer, start the dev Keycloak by hand (do not use `scripts/dev.sh start`: it starts its own review app on port 8400):

   ```bash
   scripts/pg/pg.sh start    # skip when the database already runs
   (cd .tools/keycloak-dl/keycloak-26.8.2 && KC_BOOTSTRAP_ADMIN_USERNAME=admin KC_BOOTSTRAP_ADMIN_PASSWORD="$(cat ../../../var/secrets/kcadmin)" setsid nohup bin/kc.sh start-dev --http-host=127.0.0.1 --http-port=8180 > ../../../var/kc/kc.log 2>&1 &)
   ```

   Create the realm with `uv run python deploy/oidc/setup_realm.py http://127.0.0.1:8180 "$(cat var/secrets/kcadmin)" <tenant-id> <domain-id>`. Put the Keycloak address in `NS_KC_URL`. The drill that tested these units started Keycloak with the command above and reused a realm from earlier dev runs. The realm command itself was not run against a fresh Keycloak in that drill.
5. Start the main services and the nightly backup.

   ```bash
   scripts/install.sh --enable
   ```

6. Check:

   ```bash
   curl -s http://127.0.0.1:8400/readyz     # {"status": "ready"}
   curl -s http://127.0.0.1:8500/readyz     # ready
   systemctl --user status nullshift-review nullshift-ui
   journalctl --user -u nullshift-review -o cat -n 20
   ```

7. Add a tenant ([add-a-tenant.md](add-a-tenant.md)), put its id in `NS_WORKER_TENANTS`, then start the workers:

   ```bash
   systemctl --user enable --now nullshift-publish nullshift-reconcile
   uv run python -m nullshift.worker check publish     # "ok, last cycle N seconds ago"
   ```

The review app and the workers use `Wants=` for the database unit. When the database stops, they stay up. `/readyz` answers 503 on the review app until the database returns. A worker without tenants refuses to start (exit 2).

Keep the services running after you log out: `loginctl enable-linger "$USER"`.

## Health, logs and metrics

- `GET /healthz` says the process is alive. `GET /readyz` says it can reach what it needs (the database for the review app. For the Rust screen it means the review app answers `/healthz`). Both answer without sign-in.
- Every answer carries `X-Request-Id`. Every request writes one JSON log line with the same id. The line holds the method, the path without query, the status and the time. It holds no cookie, token or body.
- A worker writes `var/run/worker-<mode>.json` after each cycle. `python -m nullshift.worker check <mode>` exits 1 when the last cycle is old or three cycles in a row failed.
- Business metrics are in `nullshift.obs.Registry` (Prometheus text). No endpoint serves them yet. See [telemetry.md](telemetry.md).

## Upgrade

1. Read the change list (`git log`). Stop the writers: `systemctl --user stop nullshift-publish nullshift-reconcile nullshift-review nullshift-ui`.
2. Take a backup and check it: `uv run python -m nullshift.ops backup`.
3. Update the code: `git pull`, `uv sync`, `(cd ui-rs && cargo build --release -p ns-ui)`.
4. Migrate the database. The password is read from the secret file for this one command only.

   ```bash
   NS_DB_URL="postgresql+psycopg://ns_owner:$(cat var/secrets/ns_owner)@127.0.0.1:54329/nullshift_dev" uv run alembic upgrade head
   ```

5. Run `scripts/install.sh` again (it rewrites the units and keeps your settings). Start the services. Run the checks above.

## Roll back

Pick one:

- **The new code is bad, the schema is fine.** Check out the old code, `uv sync`, rebuild the Rust screen, start. Old code runs on a newer schema only when the migration only added things. Read the migration first.
- **Go back one schema step.** `alembic downgrade -1` with the same `NS_DB_URL`. Every step restores exactly the schema of the revision below (`tests/sre/test_migrations.py`). Two steps lose data by design: 0006 drops the `assessment` table with its rows, and 0001 drops everything.
- **Anything unclear.** Restore the last verified backup into a new database ([backup-restore.md](backup-restore.md)), set `NS_REVIEW_DB` to it, and start. Compare with the IGA before the workers start.

## Remove

```bash
scripts/install.sh --uninstall      # removes the units. Keeps ~/.config/nullshift/env and var/
```

## What a real deployment must change

This repository proves the control logic. It does not prove a hardened deployment. Before real people's data goes through it, change at least this:

1. **TLS.** The Rust screen speaks plain HTTP. Put a TLS proxy in front (and set `NS_UI_SECURE=1`). The Python app can serve TLS itself with `NS_TLS_CERT` and `NS_TLS_KEY`. This was tested with a test certificate only, never with a real certificate authority.
2. **Keycloak in production mode.** The launcher runs Keycloak in dev mode with an embedded database and plain HTTP. Production needs `kc.sh start` with an external PostgreSQL, an https hostname and a database TLS mode. See `docs/evidence/production-references.md`. Create the realm with `NS_REALM_PRODUCTION=1 NS_REVIEW_PUBLIC_URL=https://... uv run python deploy/oidc/setup_realm.py ...`. That mode has no password grant, no demo users, never deletes a realm, and requires https. Only the plan of this mode is tested. It was never run against a production-mode Keycloak.
3. **Secrets.** Secrets are files with mode 0600. A real deployment needs a secret store or an encrypted disk, a rotation schedule ([rotate-secrets.md](rotate-secrets.md)) and a rule for who may read them.
4. **Sessions.** Both screens keep sessions in memory. A restart signs everyone out. This is safe and a little annoying. There is no refresh token, so a session ends when the sign-in token ends (at most 15 minutes).
5. **Database.** One cluster on one disk, no write-ahead-log archive, no replica. The recovery point is the age of the last backup (nightly by default). A real deployment needs archiving, a replica or a tested point-in-time plan.
6. **Network.** Nothing here listens on a public address. The workers connect to the IGA over the address in `NS_IGA_URL`. A real IGA needs its own client code and test. See `docs/evidence/real-iga-blocked.md`.
7. **First model.** A new tenant has no champion model, so its batches cannot be assessed and stay blocked (fail closed). There is no command yet to train and promote the first model.
8. **Host.** Disk quotas, memory limits per unit, log shipping, alert routing and patching belong to the host owner. The units set only the basic hardening listed above.

## What was tested on this computer

Facts, with the test that shows each one, are in [docs/evidence/production-readiness.md](../docs/evidence/production-readiness.md). Not tested: a second machine, a real IGA, a real certificate authority, Keycloak production mode, a real full disk.
