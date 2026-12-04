# Threat model (SEC-01), version 2, 2026-12-04 (rows T23 to T28 added; version 1 was 2026-12-03)

Supersedes `outline.md`. Status label per row: **verified** (a test fails when the control is removed), **built** (control exists, test is thin), **planned** (no code yet).

Trusted base: PostgreSQL administrators and the `ns_owner` and `nsadmin` logins, the host OS, the key store, the identity provider and its administrators. If these are compromised the guarantees end. Every release report must say so. A hash chain or an append-only trigger does not stop an administrator. This model makes no compliance claim.

## Assets and entry points

Assets: the release decision, the sealed payload, the audit log, the tenant boundary, the target (IGA) credentials. Entry points: HR source feed, reviewer sign-in (OIDC token), publisher and reconciler to IGA, pull gateway, operator shell.

## Threats

| ID | Threat | Control | Evidence | Status |
|---|---|---|---|---|
| T01 | Source forgery or replay | source scope check, generation check, payload digest | `tests/ing/` | verified |
| T02 | Payload changed after approval | digest check at approve, at publish and at pull exposure (activation fence) | `tests/safety/` tamper tests, 38 mutations | verified |
| T03 | Reviewer abuse: self-approval, stale review, wrong scope, wrong role | `nullshift.auth.release`, SQL function `ns_has_recommendation` | `tests/sec/test_authz_release.py`, mutations (self-approval, stale approval, scope, role) | verified |
| T04 | Connector bypass | own DB logins, `SECURITY DEFINER` functions, release role limited to held to decided | `tests/gov/test_delivery_schema.py`, `tests/safety/` | verified |
| T05 | Model or training poisoning | eligibility gate | none yet (M3, M4) | planned |
| T06 | Audit tamper | append-only triggers for every role | `test_append_only_for_every_role` | verified. Residual: administrator can disable triggers. No off-host copy yet |
| T07 | Cross-tenant read or write | forced row security, composite keys, tenant from token | `tests/sto/`, `tests/sec/` (other tenant token sees no batch) | verified |
| T08 | Oversize input, queue flood | size bounds, page limits, publisher budget with tenant rotation | `tests/ing/`, `test_backpressure_and_tenant_fairness`, rotation mutation | built. Rate limits on gateway and mock IGA are not built (API-04) |
| T09 | Ambiguous delivery | `UNCERTAIN`, readback, no blind resend | `tests/safety/test_push_delivery.py`, TLA+ | verified |
| T10 | Secrets in logs or artifacts | key files mode 0600 and git-ignored | `detect-secrets` run in M5 | planned |
| T11 | Urgent revocation abuse | design only (ADR-0012) | none | planned |
| T12 | Restore mismatch | backup manifest pairing | none | planned |
| T13 | Service sets an arbitrary tenant value | tenant derived from the verified token in `nullshift.auth`, DB roles per process | `tests/sec/` | built. A fully compromised service can still act as itself. The DB session variable is set by the application |
| T14 | Token forgery: wrong key, unknown `kid`, algorithm `none`, HS256 with the public key, tampered payload | keys from a fixed key set, algorithm pinned to RS256, claims required | `tests/sec/test_tokens.py` | verified (PyJWT itself also refuses `none` and HS256 with an RSA key, so a mutation that only widens our algorithm list changes nothing a test can see: equivalent mutant, not kept) |
| T15 | Token for another audience or issuer, expired token | issuer, audience and expiry checks | `tests/sec/test_tokens.py`, real Keycloak test, audience mutation | verified |
| T16 | Caller uses the `ns_release` login directly and skips the authorization wrapper | only the release service may hold that login | none (deployment rule) | open. Move the policy into a SQL function if the service boundary is not trusted |
| T17 | Identity provider compromise or a user with an edited `tenant` attribute | `tenant` and `domains` are admin-managed attributes in the realm | `docs/evidence/keycloak-rootless.md` | residual. IdP is in the trusted base. Dev setup uses password grant |
| T18 | Supply chain: vulnerable or hostile dependency | locked versions with hashes, advisory scan, SBOM | `docs/evidence/supply/` | built. Scan finds no known flaw today. Scan must be repeated before a release |
| T19 | Recommendation replay: an old recommendation reused for a new batch | recommendation names batch, version and digest, and has a maximum age | `test_stale_recommendation_is_denied` | verified |
| T20 | Two approvers collude | not prevented. Quorum policy is not built (GOV-07 quorum part) | none | planned (M4) |
| T21 | CSRF: another site makes the browser post a decision or sign-out | per-session CSRF token in a hidden field, constant-time compare on every cookie POST (Python screen and Rust UI), SameSite=Lax cookie, Bearer requests never use the cookie | `tests/sre/test_browser_login.py` (Python), `ui-rs/ns-ui/tests/live.rs` (wrong token gives 403, nothing sent), mutation of the compare in `ns-ui` fails the test | verified for both screens. The token lives in the page HTML, so script injection would defeat it. CSP forbids script |
| T22 | Session fixation: attacker plants a session cookie before sign-in | a new random id at every sign-in, unknown ids are never accepted, login state is single use and bound to the browser cookie | `ui-rs/ns-ui/tests/live.rs` (planted cookie redirects to sign-in, replayed callback gives 401, other browser's state gives 401), Python session tests | verified. Sessions live in process memory, so they do not survive a restart. No refresh token |
| T23 | Request flood: many clients make a screen slow or stop it | the Rust screen caps requests in flight (503 with Retry-After above the cap). Both screens cut a body at 64 KiB (413). Page numbers and ids are checked before the database sees them | `ui-rs/ns-ui/tests/hermetic.rs` (cap answers 503 and recovers, huge body cut), `tests/sre/test_review_negative.py`, `benchmarks/http_load.py` (300 clients: only 200 and 503). Rust mutation of the cap is detected | verified for the cap. The Python screen has no per-client rate limit. Put a proxy with limits in front for real use |
| T24 | Malformed or hostile input crashes a screen or reaches the database | typed checks on every id, number, digest and body. A refusal gives 400, 409, 413 or 422 with a plain body, never a stack trace | `tests/sre/test_review_negative.py` (56 cases found 6 crashes before the fix), `tests/ing/test_ingest_properties.py` | verified for the listed inputs. A finite test is not a proof for every input |
| T25 | A rollback leaves extra database rights behind | every `downgrade()` restores exactly the schema and the rights of the revision below | `tests/sre/test_migrations.py` (found three leftovers before the fix) | verified |
| T26 | A long send loses its lease and a second worker starts the same send | a worker renews its own live lease. The renewal refuses an expired lease or a wrong token. Fencing in SQL still refuses a stale worker | `tests/safety/test_lease_renewal.py`, three mutations detected | verified. A worker that hangs keeps its lease until the IGA timeout ends the send |
| T27 | A stolen backup copy shows every tenant | backup folder mode 0700, files 0600, manifest with SHA-256 digests, verify before restore | `tests/sre/test_backup_cli.py` | built. The copy is not encrypted. Encrypt it on the host that stores it |
| T28 | A secret reaches a log, a process list or the repository | secrets are files with mode 0600 in a folder with mode 0700. The settings checker refuses open modes. Logs hold the error type only. The rotation script sends the new password through stdin | `tests/sre/test_config.py`, `tests/sre/test_deploy_scripts.py`, `tests/safety/test_worker_e2e.py` (no secret in worker output), a search of the tree and all history for the real secret values found none | verified for this repository on 2026-12-04 |

## Reviewer log

An independent review of this model is recorded in `docs/review/` (reviewer review, same date). The reviewer does not name its model. A named external review is still open ({#boot-review}).
