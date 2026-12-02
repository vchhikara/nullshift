---- MODULE ReleaseKernel ----
\* Release kernel for one identity domain (ADR-0004, GOV-01, GOV-05).
\* Each action is one atomic database transaction, so a crash leaves the state before or after it.
\* CheckDomain = FALSE removes the domain-pointer check. TLC must then find a violation.
\* Scope: held batches only. Delivery, lease expiry and uncertain delivery are not modeled yet.
EXTENDS Naturals, FiniteSets

CONSTANTS Batches, Base, CheckDomain
ASSUME Base \in [Batches -> Nat] /\ CheckDomain \in BOOLEAN

VARIABLES st,         \* batch -> "held" | "approved" | "rejected" | "superseded"
          approved,   \* domain approved generation
          reconciled, \* domain reconciled generation
          outbox      \* set of released batches

vars == <<st, approved, reconciled, outbox>>

Init == st = [b \in Batches |-> "held"] /\ approved = 0 /\ reconciled = 0 /\ outbox = {}

Approve(b) ==
  /\ st[b] = "held"
  /\ CheckDomain => (approved = Base[b] /\ reconciled = Base[b])
  /\ st' = [st EXCEPT ![b] = "approved"]
  /\ approved' = approved + 1
  /\ outbox' = outbox \cup {b}
  /\ UNCHANGED reconciled

Reject(b) ==
  /\ st[b] = "held" /\ st' = [st EXCEPT ![b] = "rejected"] /\ UNCHANGED <<approved, reconciled, outbox>>

Supersede(b) ==
  /\ st[b] = "held" /\ st' = [st EXCEPT ![b] = "superseded"] /\ UNCHANGED <<approved, reconciled, outbox>>

Reconcile ==
  /\ reconciled < approved /\ reconciled' = approved /\ UNCHANGED <<st, approved, outbox>>

Next == (\E b \in Batches : Approve(b) \/ Reject(b) \/ Supersede(b)) \/ Reconcile
Spec == Init /\ [][Next]_vars

\* Safety properties
ApprovedSet == {b \in Batches : st[b] = "approved"}
NoTwoReleasesFromOneBase ==
  \A b1, b2 \in ApprovedSet : b1 # b2 => Base[b1] # Base[b2]
PointerMatchesReleases == approved = Cardinality(ApprovedSet)
OutboxOnlyForApproved == outbox = ApprovedSet
ReconciledNeverAhead == reconciled <= approved
====
