## API - software design, API and integration

| ID | Required implementation | Acceptance evidence |
|---|---|---|
| API-01 | Contract-first versioned OpenAPI/JSON schemas for create/parts/seal/assessment/review/decision/approved retrieval/receipts/model operations; async processing and stable error taxonomy | Spec validation and actual HTTP contract tests, stale state/conflict/validation/auth errors, payload-bound idempotency, compatibility checks |
| API-02 | Modular domain/application/infrastructure/interface architecture, typed boundaries, pure deterministic core where appropriate, dependency inversion, replaceable connectors/stores/models | Strict type checks/lint; dependency boundary tests; unit tests for domain behavior; no vendor SDK in domain core |
| API-03 | Connector capability declarations and verification: supported snapshot generation, ordering, pagination, bulk, idempotency, versioned conditional updates, simulation/readback, quotas | RAE/REA research evidence when applicable, local authorized contract tests; documented unsupported behaviors and safe abstention/recovery |
| API-04 | Authenticated receipts/callbacks, bounded source/target rate limits and payload/queue sizes, retry classification, API authorization on every operation | Invalid auth/scope/replay, overload, timeout, quota and duplicate requests tested |

