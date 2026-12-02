# NullShift | IADS-02 Expert Engineering Blueprint

Research and implementation package, 2026-12-03. Private research / independent reproduction. This is not a vendor design, certification, or production deployment. The design is original engineering synthesis grounded in the public evidence indexed in `17-Source-Registry/SOURCE-REGISTRY.csv` (source IDs S01-S34). No non-public materials or proprietary code were obtained; non-commercial use does not override copyright, contractual or access restrictions.

## Start here

1. [Executive engineering summary](00-Executive-Engineering-Summary/EXECUTIVE-SUMMARY.md) and [master blueprint](MASTER-ENGINEERING-BLUEPRINT.md).
2. [Architecture decisions](ARCHITECTURE-DECISION-RECORDS.md), [algorithm report](05-Machine-Learning-Design/ALGORITHM-SELECTION-REPORT.md), [ML design](05-Machine-Learning-Design/ML-SYSTEM-DESIGN.md).
3. [Safety gate](09-Identity-Governance/QUARANTINE-STATE-MACHINE.md), [contracts](14-API-and-Data-Contracts/CONTRACTS.md), [threat model](11-Security-and-Reliability/THREAT-MODEL.md), [failure analysis](11-Security-and-Reliability/FAILURE-MODE-ANALYSIS.md).
4. [Synthetic specification](07-Synthetic-Digital-Twin/SYNTHETIC-DATA-SPECIFICATION.md), [benchmark protocol](08-Evaluation-Framework/BENCHMARK-PROTOCOL.md), [actual results](08-Evaluation-Framework/EXPERIMENT-REPORT.md), [reference code](13-Reference-Implementations/README.md).
5. [Technology choices](12-Technology-Selection/TECHNOLOGY-SELECTION.md), [roadmap](15-Implementation-Roadmap/IMPLEMENTATION-ROADMAP.md) and [readiness checklist](15-Implementation-Roadmap/PRODUCTION-READINESS-CHECKLIST.md).

The source registry contains direct public links, not downloaded papers. Source citations use stable local identifiers. Mermaid source files are editable; rendering requires a Mermaid-compatible viewer. The API and PostgreSQL artifacts are design contracts/templates; they were not deployed. The Python prototype is offline, synthetic and intentionally non-networked. It does not process real employee data or issue access changes.

## Reproduce

From `13-Reference-Implementations/` use an isolated Python environment and the pinned direct dependencies. See its README for exact commands. The recorded environment and per-run configuration are in each evidence result. Nine completed main runs cover three seeds at each of 1k, 10k and 100k employees; the 1M attempt timed out and has no results. A preliminary run and the 14-unit-test log are retained. The report describes limitations and failures, including a detector that selects a no-review boundary under a validation constraint.

## Verify

From the root of the extracted IADS-02 directory, run `sha256sum -c SHA256SUMS.txt` on Linux/macOS with GNU coreutils or a compatible checksum utility. `MANIFEST.json` inventories content and records evidence scope. The checksum file excludes itself (necessarily); it includes the manifest. Integrity does not establish correctness or suitability for production.
