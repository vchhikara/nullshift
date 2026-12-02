# Packaging and local verification report

Verified during archive creation:

- All required named Markdown/CSV files present; all 18 requested numbered directories populated.
- All JSON files present at validation time parsed; source registry has 34 unique complete rows; internal relative Markdown links resolved.
- Draft 2020-12 JSON Schema definitions checked using installed jsonschema, and each passed one valid and one intentionally invalid fixture (incomplete manifest; missing old value). Example fixtures included. These checks do not validate source page/count/hash semantics, which require service implementation.
- OpenAPI JSON parsed, eight path entries and all local schema references resolved. A full OpenAPI spec validator was not installed; no assertion of full semantic spec validation. PostgreSQL migration template not executed, Mermaid source not compiled/rendered, and no API server or production deployment tested.
- Reference unit tests passed twice (14/14 each run; logs retained). One independently repeated seeded 1k run (seed 41) reproduced byte-identical batch_scores.csv, matching batch-model/event metrics and total events. Runtime/RSS deliberately not compared for equality. This verifies deterministic reproduction in this environment, not portable cross-platform bitwise reproducibility.
- Nine completed main experiments and one preliminary run included. 1M attempt timed out; empty redirected log and explanatory note retained. No benchmark fabricated.
- Archive creation script checks file list and SHA-256 digests inside ZIP and CRC integrity. `MANIFEST.json` inventories all payload files excluding itself and `SHA256SUMS.txt`; checksum file includes manifest and excludes itself. No hidden secrets, real employee data, or downloaded third-party code included by design. No security scan or independent audit was performed.

The artifact is a research and implementation blueprint. The local reference code is not a production-capable IGA gate. Unimplemented and unvalidated requirements remain identified in the production-readiness checklist.
