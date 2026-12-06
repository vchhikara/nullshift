# Security policy

NullShift is a research and engineering project. It runs against mock HR and mock IGA services and a synthetic company twin. It has not been run against a real IGA platform or real HR data.

## Report a vulnerability

Please report a vulnerability in private.

1. Open the **Security** tab of this repository.
2. Choose **Report a vulnerability** and describe the problem.

Do not post exploit details in a public issue or pull request.

You can expect a first answer within seven days. A report that breaks the [safety invariant](docs/safety-invariant.md) is handled first.

## Scope

In scope: the release path, tenant isolation, sign-in and token checks, the audit store, delivery and the review screens.

Out of scope: the development Keycloak setup, the mock services, the demo seed data and findings that need physical access to the host.

## Known limits

The threat model lists known risks and their status: [docs/threat-model/threat-model.md](docs/threat-model/threat-model.md).
