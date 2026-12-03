# Rune UI supply chain (2026-12-03)

Target: `ui-rs/` (Cargo workspace, crates `ns-rules` and `ns-ui`), `Cargo.lock` as committed. Toolchain: cargo 1.98.0.

Direct dependencies: `rune` 0.14.2 (default features off, `std` and `alloc` only), `tiny_http` 0.12, `ureq` 3 (no TLS, local HTTP only), `serde_json`, `sha2`, `base64`, `getrandom`.

| Check | Method | Result |
|---|---|---|
| Crate count | `cargo metadata` on the normal dependency graph, all platforms | 107 external crates. `cargo tree` on Linux lists 85 unique entries. |
| Licenses | `license` field from `cargo metadata` | All permissive: MIT, Apache-2.0, BSD-2-Clause, Unlicense, BSL-1.0, Unicode-3.0 (all as part of an OR or AND expression). Two crates offer `LGPL-2.1-or-later` only as one option of an OR with MIT and Apache-2.0. No crate is copyleft-only. |
| Advisories | OSV batch API (`https://api.osv.dev/v1/querybatch`), 107 crate and version pairs. Only public names and versions were sent. | No advisory returned. |
| Tooling | `cargo-audit` and `cargo-deny` are not installed (checked `~/.cargo/bin`). | Not run. OSV was used in their place. |

Limits: the OSV answer is as of the run date. The `cargo metadata` license field is declared by each crate, not verified from source. Repeat before a release. No crate was vendored or patched.
