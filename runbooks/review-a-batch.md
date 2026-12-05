# Review a held batch

Use this page when a batch is in the list "Waiting for a decision". Both screens show the same facts. See the [operator guide](../docs/operator-guide.md) for the screens.

1. Sign in. A reviewer or approver role is needed. The page header shows your name and role.
2. Open the batch list. A batch is listed when a rule or the detector held it. The list shows when it was sealed, how many people it holds, and any blocking problems.
3. Open the batch. Read these parts in order:
   - **Summary.** State, version and fingerprint (digest).
   - **Observed and expected.** Today's counts against past normal days. A large gap explains the hold.
   - **What the detector found.** The measures that stand out. The score is advice. It is not a probability.
   - **Predicted effect on access.** What the IGA would change. Look at privileged access and role changes first.
   - **Authorization evidence.** A plan on record means someone approved a reorganisation that covers part of the batch. An empty list means no plan is on record.
   - **Changed identities.** The drill-down. Each person shows as a code (`emp-1a2b3c4d`). The employee number is never shown.
   - **History.** Earlier recommendations and decisions.
4. Decide, using [decide-a-batch.md](decide-a-batch.md). If you cannot tell, do nothing. A held batch stays held. Nothing is released by waiting.

Check: after your decision the batch leaves the held list and the history shows your action.

If the page says "out of date", the batch changed after you opened it. Open it again and read it again. Nothing was recorded.
