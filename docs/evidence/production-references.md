# Reference reading for production readiness (2026-12-04)

Rule: `CONTRIBUTING.md`, section "Architecture-study workflow".

| Item | Record |
|---|---|
| Tools | `the Reverse API Engineer usage notes` and `the Reverse Engineer Anything usage notes` were opened and read at the top (purpose and install rules). |
| Do they apply? | No. Both tools reverse engineer a third-party site or binary. This study reads public documentation only. No application was probed, no trace was captured, nothing was uploaded. |
| Tool | official documentation (documentation index) for Keycloak. |
| Target and revision | Keycloak documentation, "latest" at the date above (the project runs Keycloak 26.8.2, see `docs/evidence/keycloak-rootless.md`). |
| Scope | How Keycloak production mode differs from `start-dev`. |

## Observed (read in the documentation)

- Production start is `kc.sh start`. A hostname option is needed. Writing the hostname as a full `https://` URL turns on https for generated URLs.
- The `db` option once defaulted to `dev-file` (H2) in production mode. The documentation says `dev-file` "has never been supported in the production mode". It deprecates that default so that an explicit database must be named. It shows `--db postgres` with a JDBC URL.
- Keycloak 26 has `db-tls-mode` (`disabled`, `verify-server`) for an encrypted database connection.

## Inferred (not tested here)

- A production Keycloak for NullShift needs: an https hostname, a PostgreSQL database for Keycloak (its own database, separate from the NullShift database), and a TLS certificate. Our `deploy/oidc/setup_realm.py` uses the Admin API only, so it can run against such an instance after the production switches in the runbook.
- This computer has no TLS certificate authority and no second database service for Keycloak. A production-mode start with a self-signed certificate and a Keycloak database in the existing private PostgreSQL cluster is the closest local drill. Its result is in `docs/evidence/production-readiness.md`.

## Limits

One documentation source, read through an index. Not a review of every production setting. No claim that following it makes Keycloak safe.

## Change that followed

`runbooks/deployment.md` section "What a real deployment must change". See the report for the drill result.
