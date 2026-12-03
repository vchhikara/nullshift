# Keycloak 26.8.2 runs rootless on this host (checked 2026-12-03)

Label: verified for dev mode. Production settings are not tested.

| Item | Result |
|---|---|
| Download | `https://github.com/keycloak/keycloak/releases/download/26.8.2/keycloak-26.8.2.tar.gz`, 173550645 bytes |
| Checksum | SHA-1 from the release page `...tar.gz.sha1` equals `sha1sum` of the file: `7918de2786c7db466152128bea350becbd40a58f`. Only the vendor SHA-1 is published. No signature was checked. |
| Java | OpenJDK 25.0.5.1, no root, no container |
| Start | `bin/kc.sh start-dev --http-host=127.0.0.1 --http-port=8180` in `.tools/keycloak-dl/keycloak-26.8.2` (git-ignored). Admin password is random in `var/secrets/kcadmin` (mode 0600, git-ignored). |
| Log line | `Keycloak 26.8.2 on JVM (powered by Quarkus 3.40.1.1) started in 10.728s. Listening on: http://127.0.0.1:8180` |
| Database | embedded H2 (dev mode). Keycloak state is lost when the files are removed. |
| Realm setup | `deploy/oidc/setup_realm.py` creates realm `nullshift`, roles `reviewer` and `approver`, client `nullshift-api`, claims `tenant`, `domains`, audience, two users |
| Test | `tests/sec/test_keycloak.py` (3 passed): real tokens drive a two-person release, wrong audience and issuer are refused, a wrong password gets no token |

Limits: dev mode uses HTTP, H2 and a password grant that suits tests only. A real deployment needs TLS, a production database, the authorization-code flow with PKCE, and a managed `tenant` attribute (users must not edit it). Tenant and domain attributes are set by an administrator in this setup. Keycloak administrators are inside the trusted base.
