# Operator guide: the two review screens

NullShift has two review screens. They show the same facts and apply the same rules. Use the Rust screen for daily work. Keep the Python screen as a second view and as the host of the API that the Rust screen calls.

| | Rust screen | Python screen |
|---|---|---|
| Address (this computer) | <http://127.0.0.1:8500/batches> | <http://127.0.0.1:8400/batches> |
| Made for | Reviewers and approvers | A plain fallback. Also the API |
| Filters, sort, decision log, glossary page | Yes | No. The list is a plain table |
| Confirmation page before a decision | Yes. It shows the exact fingerprint and version | No. The buttons act at once |
| Words | Plain words everywhere | Plain words (same list of names) |

Words you do not know are in the [glossary](glossary.md). Task pages are in the [runbooks](../runbooks/README.md).

## Sign in and out

1. Open the address. The browser goes to the sign-in page of the identity provider (Keycloak).
2. Sign in with your own account. In the demo, use `rita` (reviewer) or `alan` (approver). The demo password is in `var/secrets/kc_users`.
3. The header shows your name and role. The Rust screen also shows how many minutes your session has left. A session ends after at most 15 minutes. After that you see "Your session ended". Sign in again. A decision you already confirmed is saved.
4. Choose **Sign out** when you leave. It ends the session on the screen and at the identity provider.

You see only the batches of your own tenant and your own domains. Another tenant's batches do not exist for you. The database enforces this rule.

## The list

The list shows batches that wait for a decision. Each row shows the batch reference (the first 8 characters of its id), the version, when it was sealed, how many employee records it holds, and how many blocking problems it has. A batch with a blocking problem cannot be approved.

On the Rust screen you can search by batch reference, show batches in every state, filter by size and check, and sort by a column title.

## Read one batch

Open a batch. Read the sections from the top. The page keeps this order on purpose:

1. **About this batch.** State, version, batch reference and the fingerprint. Your decision applies to exactly this version and fingerprint.
2. **What the system saw today, compared with normal days.** Counts today against the usual value and the highest normal value. A large gap explains the hold.
3. **What the detector found.** The counts that stand out, and the unusualness score. The score is advice. Read it as a rank, with no probability meaning. The detector can only recommend a hold. It can never release a batch.
4. **How sure the system is.** How much history it learned from. A short history means the system holds more.
5. **What would change in access if you approve.** The number of changes to access, privileged grants and role changes, with a page of people. Look at privileged grants and role changes first.
6. **Approved plans that cover these changes.** A plan on record means someone approved a reorganisation that covers part of the batch. An empty list means no plan is on record.
7. **People whose records changed.** Employee codes (`emp-1a2b3c4d`) stand in for names. The screen shows what changed in plain words (Department, Manager, Job title).
8. **Decision.** The buttons. See below.
9. **History.** Earlier recommendations and decisions, with who and when.

## Decide

Two people are needed to approve a batch. The person who recommends cannot approve the same batch.

- **Reviewer.** Recommend approval, or reject.
- **Approver.** Approve (after a recommendation by another person), or reject.

On the Rust screen each button opens a confirmation page. It repeats the version and the fingerprint. Read them. Choose **Yes, ...** to record the decision, or **Cancel and go back** to record nothing. Step-by-step: [decide-a-batch.md](../runbooks/decide-a-batch.md).

If you cannot tell, do nothing. A held batch stays held. Nothing is released by waiting. A timeout, an error or a broken detector never releases a batch.

## When the screen refuses

| What you see | Meaning | What to do |
|---|---|---|
| This page is out of date | The batch changed after you opened it | Open it again. Nothing was recorded |
| Your role cannot do this | Wrong role for this action | Ask a person with the right role |
| The security token is missing or wrong | The page is old, or a request came from another site | Open the batch again from the list |
| Your session ended | 15 minutes passed | Sign in again |
| The review service does not answer | The Python app or the database is down | Wait. Tell the operator. Do not retry in a loop |
| Too many requests (503) | The Rust screen is busy | Wait two seconds and try again |
| Refused: Open this page as ... | You used another address (for example `localhost`) | Use the address in the table above |

## What the screens do not do

- They do not show employee names or numbers, only codes.
- They do not retry a decision. One click is one request.
- They do not deliver anything. Delivery is done by the publisher worker after approval.
- They do not keep your session after a restart of the service. You sign in again.

## For the operator

- Health: `/healthz` (alive) and `/readyz` (ready). Both answer without sign-in.
- Every answer has an `X-Request-Id` header. The same id is in the JSON log line of that request.
- Start, stop and check on one computer: [review-launch.md](../runbooks/review-launch.md). As user services: [deployment.md](../runbooks/deployment.md).
- Failure practice: [failure-drills.md](../runbooks/failure-drills.md).
