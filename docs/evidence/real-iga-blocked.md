# Real stock IGA test (as-real-iga, blocker B5): not run

Date: 2026-12-03. Rule: `CONTRIBUTING.md`, section "Architecture-study workflow". Label: BLOCKED (no test ran, no result exists).

## What was read and checked

| Item | Observation |
|---|---|
| Tools read | `the Reverse API Engineer usage notes` and `the Reverse Engineer Anything usage notes` (first 60 lines each, which hold the purpose and the tool-use rules). |
| Reverse API Engineer | The tool records HTTP traffic of a website that a browser drives. No midPoint instance exists on this computer, so there is no traffic to record. Not run. The installed tool still fails at start: `reverse-api-engineer --version` ends with `ModuleNotFoundError: No module named 'rich.markdown'` (rich 15, as in `docs/evidence/bootstrap-probes.md`). A disposable venv with `rich<15` was not made, because there is no target. |
| REA (`rea` 6.8.0 installed) | The tool is for shipped binaries, packages and runtimes. No midPoint package or binary exists locally. Not run. |
| Local search | `find / -iname "*midpoint*"` outside this repository and `knowledge/` found only icon files in `/snap/icon-theme-breeze`. `~/.m2/repository` exists and was not searched for midPoint artifacts beyond that name search. `docker` and `podman` are not installed (blocker B4). Java is OpenJDK 25.0.5.1. |
| Earlier records | `docs/adr/0007-delivery-and-mock-targets.md` and `docs/review/architecture-redteam.md`: midPoint code is EUPL-1.2 (copyleft), only a development tag was seen, and the legal position is the owner's. |

## Why nothing ran

1. The owner has not confirmed a midPoint release or the license position (condition in ADR-0007).
2. Getting midPoint means a download of a large third-party package. That needs the owner's explicit permission for the file, its source and its size. It was not requested.
3. Neither tool applies without a local target (a running instance or a package). Both are for observing something that already exists.
4. midPoint needs its own repository database and a Java version that was not checked. These are unverified and may or may not block.

## What this leaves open

- Release authority stays proven against the independent mock IGA only (`services/mock_iga`, own process, own ledger, oracle credential). The mock contract is our own design. A stock IGA may differ in generation semantics, readback and partial-effect behavior (`docs/plan-detail.md` section 10, items 1, 2 and 5).
- GOV-09 stays "partial". The evidence level for integration stays "validated engineering prototype with a mock target". The level "production-capable" is out of reach.

## Next test, when the owner confirms a release and the license position

1. Download the confirmed release into its own empty directory and check its checksum.
2. Run it unmodified as a separate service on 127.0.0.1 with synthetic data only.
3. Observe its HTTP and file behavior with Reverse API Engineer (in a venv with `rich<15`) and REA, in this sandbox only. No production probing.
4. Write an ADR for the connector (pull or push), then repeat the safety matrix rows for delivery against it and compare the effect ledger with NullShift's records.
