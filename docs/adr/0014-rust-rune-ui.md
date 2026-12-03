# ADR-0014: Rust UI that embeds the Rune scripting language

Status: Proposed (2026-12-03).
Requirements: SRE-04, SEC-02. Touches ADR-0008 (toolchain) and ADR-0013 (review screen).

## Context

The owner asked for a Rust-based "Rune" application UI. ADR-0008 fixes Python 3.14 and uv as the toolchain. The review screen (ADR-0013) already has browser sign-in and JSON routes under `/api`.

## How "rune" is read

"Rune" means a Rust program that embeds the Rune scripting language (crate `rune`). The owner's request is the concrete requirement that justifies a Rust toolchain next to Python. If the owner meant another product, this ADR is the place to correct it.

## Decision

- Add `ui-rs/`, a Cargo workspace with two crates: `ns-rules` (sandboxed Rune runner) and `ns-ui` (server and pages).
- `ns-ui` listens on 127.0.0.1:8500. It signs in with the OIDC code flow and PKCE (client `nullshift-ui`, redirect `http://127.0.0.1:8500/callback`). It keeps the access token in the process and calls `/api` with a Bearer header.
- A decision form carries version, digest and assessment as the page showed them. The Python server refuses a stale value. The UI shows the refusal and never retries. On any error the UI states that nothing changed.
- Rune scripts filter rows and format row labels. The Rune context has no file, network, process or time module. Each call has an instruction budget.
- The UI has no database access and no release right.

## Rejected alternatives

- A native GUI toolkit (egui, iced): large dependency trees, no way to test it without a display, and the sign-in still needs a browser.
- Rune scripts that decide releases: a script is not release authority.

## Conditions that would change this decision

The owner names another Rune product. A rootless way to ship a smaller UI appears. The crate count or an advisory scan fails the supply-chain record in `docs/evidence/rune-ui-supply.md`.
