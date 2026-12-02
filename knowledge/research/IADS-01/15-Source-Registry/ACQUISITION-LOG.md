# Resource acquisition log

Retrieval date 2026-12-03. Acquired original files are enumerated with exact paths, source URLs, blob SHA and SHA256 in [ACQUIRED-ORIGINALS.json](ACQUIRED-ORIGINALS.json). Count: 2 externally acquired files (1 source-code example, 1 license), one upstream project. Both Git blob hashes verified against connector metadata. NAB data README and 12-line data preview were inspected, not archived as a dataset. River PageHinkley implementation and BSD license were inspected via connector; no River files archived in this edition. Registry records source evidence, not blanket full-text downloads.

| Attempt / restriction | Outcome |
|---|---|
| arXiv PDF https://arxiv.org/pdf/2206.09426 | Direct urllib transfer failed: DNS temporary failure. Not archived; identifier not added as a verified paper in registry because bibliographic relevance not established from this attempt. |
| P07 https://proceedings.mlr.press/v48/guha16.pdf | Container download failed; landing-page evidence retained. |
| P36 publisher direct open | Failed direct access; search excerpt retained, author/license unconfirmed. |
| NIST 800-207 direct open https://csrc.nist.gov/pubs/sp/800/207/final | Failed direct open; no source record counted. |
| ODDS https://odds.cs.stonybrook.edu/ | Failed direct open; no source record counted. |
| Candidate graph repo https://github.com/Thung/GraphAnomalyDetection | Failed direct open; candidate excluded (not established as valid canonical resource). |
| D01 and D02 LANL | Public metadata; required access form not submitted. No downloaded data. |
| S09/S10/S11 ISO | Public abstracts only; licensed normative text not acquired. |
| E06 event sourcing | Public excerpt inspected; authorization notice prevented claiming full document access. |

External acquisition totals: original research-paper PDFs 0; full external datasets 0; external original source/code files 1; original associated license files 1. Four direct page open failures (one retained excerpt P36, three excluded); two direct binary transfer failures, distinct from the page failures. Two datasets with access forms not submitted; three ISO abstracts with paid full text not acquired. Rights uncertainty for other resources is not counted as a failed access attempt. Original synthetic data generated locally, not downloaded; see simulation and validation notes. No authentication bypass or external employee data retrieval attempted.

Further acquisitions: use canonical URLs and official links; check license first, retrieve only permitted bytes, inspect content type and actual file (PDF magic/parse, CSV schema, archive member safety), preserve notices, record URL/retrieval timestamp/version/hash and acquisition path. Do not automatically download every registry URL, as many rights are unverified. Update manifest/checksums after adding files.
