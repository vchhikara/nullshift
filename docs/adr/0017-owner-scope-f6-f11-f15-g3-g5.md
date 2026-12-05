# ADR-0017: Four items move into the design scope (F11, F15, G3, G5). F6 leaves the scope

Status: Accepted by the owner (2026-12-05). Acceptance criteria are fixed here before any code or test outcome.
Evidence: `docs/review/gap-register-2026-12-05.md`.

## Context

The owner asked to build F6, F11, F15, G3 and G5 now. They were Residual or Deferred. The reviewed the plan on 2026-12-05. Order of work: G5 and G3 first, then F11 and F15 as one refreeze, then F6.

## Decisions and acceptance

### G5. Encryption at rest and an independent audit store
Build: envelope encryption of stored artifacts with a key file in `var/secrets` (mode 0600), and an audit copy kept by a separate process with an insert-only database role and a hash chain (`obs.chain`).
Done means: (1) a test shows that the bytes on disk are ciphertext. (2) A changed byte fails to load. (3) The audit store process cannot update or delete a row (test with its own login). (4) A cut in the chain is found by the verify command. (5) Round trip of backup and restore still passes.
Limit that stays: a key on the same host is not a KMS. A store under the same Unix user is not WORM. The register keeps these as platform limits in the Item text.

### G3. Multi-tenant, saturation, soak and 1M sparse-delta runs
Done means: (1) two tenants with interleaved batches show no cross-reads (test). (2) Saturation: the stop rule is "the gateway returns 503 or 429 and no 5xx of another kind, and no batch is lost". (3) Soak: 30 minutes at a fixed rate with flat memory (peak within 10% after the first 5 minutes) and no hold left behind. (4) A 1M-employee sparse-delta run completes with peak memory recorded. Every result is labelled host-bound (15 GiB, 12 CPUs) and shows the exact command.

### F11. More canonical fields
Add `location`, `tenure_days`, `custom` (key and value map), a weekday context (three contexts) and a holiday and promotion calendar to the canonical record. The fields are synthetic. No real HR feed has been tested. The detector files are frozen, so using the fields in features is a feature-version change and needs one refreeze, shared with F15.
Done means: (1) ingest accepts and stores the fields, old batches still load. (2) The twin generator emits them. (3) The detector uses them only after the refreeze, with F1 to F4 measured again on a fresh draw and no tuning on hidden seeds. (4) The word "validated" is not used for a real feed.

### F15. Entitlement mapping in the impact policy
Replace the title rule `roles-1` with a role-to-entitlement catalog: privilege tiers and separation-of-duty pairs. Label it a synthetic entitlement model. It does not replace a real IGA model.
Done means: (1) a catalog file with a version and a digest. (2) A change that gives two entitlements of a forbidden pair is flagged. (3) A tier-3 grant forces a hold (the rule `gov-rules-1` already holds privileged grants). (4) Tests and one mutation entry.

### F6. Removed from the scope (owner, 2026-12-05)
The data is synthetic, so independent blinding has no value now. Status: Not needed. Revisit when real data exists. The text below is kept as history only.

#### F6 history: independent blinding of hidden configurations
Build the tool: a person generates the hidden configurations, seals them with a commit hash, and publishes the hash before tuning starts. The reveal step checks the hash. The blinding step is a human step (`kind: human` in PLAN.md).
Done means: tool and runbook exist and the commit and reveal steps pass tests. The row stays Residual until a named person has run the blinding step. A process, a helper or another session of this project is not independent.

## Rules for the work

- No edits to the main checkout while a mutation run is going. Work in a worktree or write docs only.
- Heavy runs take `var/heavy.lock`.
- F11 and F15 share one refreeze with `scripts/freeze_detector.py`. Saved models and the perf cache need a refit after it.
- Statuses change only with test evidence.
