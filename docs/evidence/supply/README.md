# Supply chain record (SEC-05), 2026-12-03

| Item | Tool and version | Scope | Result |
|---|---|---|---|
| Lock file | `uv.lock` (uv 0.12.9), `uv lock --check` | 47 packages resolved (`uv lock --check` passed) | consistent with `pyproject.toml` |
| Advisory scan | `pip-audit 2.10.1` (run with `uvx --with "rich<15"`), `pip-audit.json` | the 51 pinned entries (rerun 2026-12-03 after adding numpy, scipy, scikit-learn) of `uv export --frozen --no-emit-project` (3 resolved packages are not in that export: not investigated), OSV/PyPI advisory data fetched online on 2026-12-03 | No known vulnerabilities found |
| SBOM | `cyclonedx-py 9.0.2`, CycloneDX 1.6 JSON, `sbom.cdx.json` | installed `.venv` (52 components) | written |
| Licenses | `pip-licenses`, `licenses.md` | installed `.venv` | see below |

Licenses: mostly MIT, BSD and Apache-2.0. Three packages are LGPL-3.0-only (`psycopg`, `psycopg-binary`, `psycopg-pool`). Used as unmodified libraries through normal import, so LGPL obligations stay with the package. A distribution of this project would need a legal check. MPL-2.0: `certifi`, `pathspec`, `hypothesis` (dev). The project `nullshift` has no license (owner rule: do not invent one).

Not covered: JVM and Keycloak (a download used only for tests), PostgreSQL packages, TLA+ tools, container images (none exist). Advisory data covers known flaws only. Not a claim that the dependencies are safe. Package hash pinning is in `uv.lock`. Build provenance (signed wheels) was not checked.

## Update 2026-12-04 (production sweep)

| Item | Tool | Result |
|---|---|---|
| Python advisories | `pip-audit` again, file `pip-audit-2026-12-04.json` | 52 packages, no known vulnerabilities (measured, online advisory data of that day) |
| Rust advisories | `cargo-audit` (project-local in `.tools/cargo/bin`), file `cargo-audit-2026-12-04.txt` | 1597 advisories checked against 112 crates, no finding (measured) |
| Licenses | `licenses-2026-12-04.md` | No GPL or AGPL. Python: `psycopg` family is LGPL-3.0, `certifi`, `pathspec` and `hypothesis` are MPL-2.0. Rust: MIT or Apache-2.0 (a few dual-licensed with other terms). The two project crates (`ns-rules`, `ns-ui`) have no license, on purpose |
| Secrets | `detect-secrets` over the tree and over the lines added in all 56 commits (159k lines) | Only fixtures, digests and file-name strings. A search for the 14 real secret values in tracked files and history found none (measured) |

Limit: advisory scans show known flaws only. They do not show that a dependency is safe.
