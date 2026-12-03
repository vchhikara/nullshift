# Approve or reject a batch

Two people are needed to approve. The same person cannot recommend and approve the same batch.

## Approve

1. Reviewer: open the batch (see [review-a-batch.md](review-a-batch.md)). Choose **Recommend approval**. Check the confirmation page: it shows the fingerprint and the version. Confirm.
2. Approver (a different person): open the same batch. Choose **Approve**. Check the fingerprint and version on the confirmation page. Confirm.
3. The page says "Approval recorded". The batch is now "Approved, not yet delivered". The publisher worker sends it to the IGA. The state later changes to "Delivered and checked".

## Reject

1. Reviewer or approver: open the batch. Choose **Reject**. Confirm.
2. The batch is "Rejected". It will never be released. The HR source sends a new batch later.

## When the system refuses

| Message | Meaning | What to do |
|---|---|---|
| This page is out of date | The batch, the model or the version moved | Open the batch again and read it again |
| Your role cannot do this | A reviewer tried to approve, or the other way round | Ask a person with the right role |
| The decision was not recorded: ... | The server refused. Nothing changed | Read the reason on the page. The reasons are listed in the [glossary](../docs/glossary.md) under "Stale" |
| The result is unknown | The review service did not answer | Open the batch. Look at the history before you try again. The screen never retries by itself |
| Your session ended | Sessions last 15 minutes | Sign in again. Decisions you confirmed are saved |

Check: the batch history lists your action with your name and the time.
