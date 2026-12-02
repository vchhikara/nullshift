## QA - validation, release and engineering discipline

| ID | Required implementation | Acceptance evidence |
|---|---|---|
| QA-01 | Unit, property, model-based state, contract, real PostgreSQL integration, concurrency, end-to-end, security, fuzz and fault tests | Actual commands/results and reproducible fixtures, assertions on independent target effect ledger; no mock-only DB claims |
| QA-02 | Negative regression coverage for failures and independently constructed hidden acceptance suite; targeted mutation tests of critical invariant logic | Demonstrate tests fail on broken checks; no tests weakened to pass; retain failures and fix root cause |
| QA-03 | Evidence-driven code review, strict typing/lint, dependency pinning, versioned migrations/API and schema compatibility; local CI-equivalent gates | Actual build, lint/type/test/security commands, repeat from clean pinned state; compare changes with previous evidence |
| QA-04 | ADRs for important architecture/ML/security choices, traceability from these IDs to plans/tests/evidence, maintain compact CONTRIBUTING.md/PLAN.md/Progress.md | No fake status; missing/blocked tests and exact next step; distinguish proposed, measured, verified, inferred and vendor claims |

Use 03-validation-and-release-gates.md for dependency ordering and claim levels. Requirements may be grouped into efficient test cases, but traceability must remain explicit. Do not implement a service or install a dependency simply because it appears in a technology catalogue.
