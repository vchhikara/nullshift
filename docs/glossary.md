# Glossary

Plain words for the terms in NullShift screens, logs and docs. The review screens also show these terms in a "Glossary" page.

## People and roles

| Term | Meaning |
|---|---|
| Reviewer | A person who reads a held batch and may record a recommendation or reject it. A reviewer cannot approve. |
| Approver | A person who may approve or reject a held batch. An approver cannot approve a batch that nobody recommended. One person can never both recommend and approve the same batch. |
| Operator | A person who runs the services, backups and restores. An operator does not decide batches. |
| Owner | The person who owns the project and the data. Only the owner changes who may see the code on GitHub. |

## Data

| Term | Meaning |
|---|---|
| Tenant | One customer or company. Its data is walled off from every other tenant. A sign-in token names exactly one tenant. |
| Domain (identity domain) | One HR source together with the identity area it feeds. A reviewer sees only the domains in the sign-in token. |
| Source | The HR system that sends data. |
| Batch | One delivery of HR changes (people added, removed or changed) that waits to go to the identity system (IGA). Nothing in a batch takes effect until it is approved and released. |
| Snapshot | A batch that holds the full list of people. NullShift works out what changed by comparing it with the last approved state. |
| Seal | The step that freezes a batch. After the seal, any change to the bytes is found. |
| Digest (fingerprint) | A 64-character code worked out from the exact content. One changed byte gives a different code. A decision names the digest it was made on. |
| Version | A counter on the batch. It goes up each time the batch changes state. A decision applies to one version. |
| Generation | A number that counts approved batches in a domain. A new batch starts from the current number. If another batch was approved first, the new batch is stale. |
| Manifest | The list of parts of a batch with their counts and digests. |
| Artifact | A file kept on disk (the sealed batch bytes, a model file). The database holds its digest. |

## Decisions

| Term | Meaning |
|---|---|
| Held | The detector or a rule stopped the batch. It waits for a person. A timeout, an error or a missing answer never releases it. |
| Detector | The program that scores how unusual a batch is. It can hold a batch. It can never release one. |
| Assessment | The detector's report for one version of one batch: score, reasons, and the access changes the batch would cause. |
| Recommend | A reviewer says "this batch looks fine". This alone releases nothing. |
| Approve | An approver, who is a different person, allows the release. It binds the exact version, digest and assessment. |
| Reject | A reviewer or approver stops the batch for good. |
| Stale | The page you hold no longer matches the system (version, digest, assessment or model moved, or someone already decided). The server refuses a stale decision. Nothing changes. |
| Superseded | A newer batch replaced this one. |
| Blocking problem | A failed integrity check, for example a missing page. A batch with one cannot be approved. |

## Delivery

| Term | Meaning |
|---|---|
| IGA | Identity governance and administration system. It gives people accounts and access. NullShift sits in front of it. |
| Release | The act of making an approved batch available to the IGA. |
| Outbox | A list in the database of releases waiting to be sent. |
| Publisher | The worker that sends approved batches to the IGA. |
| Reconciler | The worker that reads the IGA back and checks that the batch arrived. |
| Lease | A short claim that lets one worker act on one domain. |
| Fencing token | A number that grows with each lease. The database refuses a worker that holds an old number. |
| Uncertain | The send had no clear answer (lost reply, "accepted" without proof). NullShift never sends again by itself. The reconciler reads back and a person decides. |
| Readback | Asking the IGA what it holds now, to learn whether a release took effect. |

## Operations

| Term | Meaning |
|---|---|
| Session | Your signed-in period in a review screen. It lasts at most 15 minutes. |
| CSRF token | A hidden value in each form. It stops another web site from posting a decision for you. |
| Realm | A sign-in area in Keycloak, the identity provider. NullShift uses the realm `nullshift`. |
| RLS | Row-level security in PostgreSQL. It lets a database login see only the rows of one tenant. |
| Mutation check | A test run that breaks one safety rule at a time and expects the tests to fail. |
