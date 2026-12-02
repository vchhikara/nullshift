# ADR-0005: OIDC authentication and tenant isolation

Requirements: SEC-02, SEC-03, STO-05, GOV-07

## Context

Reviewer and service identities need real authentication. Pool reuse, owner bypass and dump bypass can leak tenant data.

## Decision

Keycloak (candidate, Apache-2.0, release 26.8.2 seen) as local OIDC provider if it runs on this host. Scoped service credentials per process. RLS plus application authorization. Backup role is separate and is a privileged identity (it bypasses RLS to dump). A session variable does not stop a compromised service from setting any tenant value. The application layer derives the tenant from the validated token, never from a request field, and the threat model lists this residual risk (T13). Tests run through direct SQL and through the API. If Keycloak does not run, a test-only OIDC issuer is allowed for unit tests. It is labeled and does not count as integrated acceptance.

## Rejected alternatives

- Hand-made auth: not allowed for integrated acceptance.
- Header-trusted actor (as in the old prototype): not allowed.

## Conditions that would change this decision

Keycloak fails on Java 25 or exceeds host resources. Then pick another established OIDC provider with the same tests.
