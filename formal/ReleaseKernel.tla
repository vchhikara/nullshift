---- MODULE ReleaseKernel ----
\* Release kernel and delivery for one identity domain (ADR-0004, ADR-0011, GOV-01, GOV-04, GOV-05, GOV-08).
\* Each action is one atomic database transaction or one network event, so a crash leaves the state
\* before or after it. Bug switches (each must make TLC find a violation):
\*   CheckDomain = FALSE   no domain-pointer check at approval
\*   CheckFence = FALSE    a worker acts without a live, current fencing token
\*   CheckReadback = FALSE the reconciler reconciles without proof of the effect
\*   AllowResend = TRUE    an UNCERTAIN operation may be sent again (blind retry)
\*   CheckStop = FALSE     a stopped release may still start an attempt (ADR-0012, release stop)
\*   AbandonExposed = TRUE an approval may be abandoned after its send started (ADR-0016)
\* Scope: one domain, bounded batches, workers and token values. The network send is not fenced
\* (ADR-0004 point 9). A send may reach the target even when its acknowledgement is lost.
EXTENDS Integers, FiniteSets

CONSTANTS Batches, Base, Workers, MaxTok, CheckDomain, CheckFence, CheckReadback, AllowResend,
          CheckStop, AbandonExposed
ASSUME Base \in [Batches -> Nat] /\ MaxTok \in Nat
ASSUME {CheckDomain, CheckFence, CheckReadback, AllowResend, CheckStop, AbandonExposed} \subseteq BOOLEAN

VARIABLES st,        \* batch -> held | approved | abandoned | rejected | superseded | publishing | uncertain | reconciled | manual_recovery
          approved,  \* domain approved generation
          reconciled,\* domain reconciled generation
          outbox,    \* set of released batches
          ltoken,    \* highest fencing token handed out
          lholder,   \* worker that holds the live lease, or "none"
          wtok,      \* worker -> token it believes it holds (0: none, for example after a crash)
          op,        \* batch -> none | NOT_SENT | ATTEMPTED | CONFIRMED | UNCERTAIN | MANUAL
          att,       \* batch -> attempts committed
          msg,       \* batch -> requests that reached the target
          eff,       \* batch -> the target applied the payload (the independent ledger)
          stopAtt,   \* batch -> -1 (not stopped) or the attempt count when the release was stopped
          bad        \* TRUE once a worker acted without a live, current token (audit variable)

vars == <<st, approved, reconciled, outbox, ltoken, lholder, wtok, op, att, msg, eff, stopAtt, bad>>
Rel == {"approved", "publishing", "uncertain", "reconciled", "manual_recovery"}

Init == /\ st = [b \in Batches |-> "held"] /\ approved = 0 /\ reconciled = 0 /\ outbox = {}
        /\ ltoken = 0 /\ lholder = "none" /\ wtok = [w \in Workers |-> 0]
        /\ op = [b \in Batches |-> "none"] /\ att = [b \in Batches |-> 0]
        /\ msg = [b \in Batches |-> 0] /\ eff = [b \in Batches |-> FALSE] /\ stopAtt = [b \in Batches |-> -1] /\ bad = FALSE

KernelVars == <<ltoken, lholder, wtok, op, att, msg, eff, bad>>

Approve(b) ==
  /\ st[b] = "held"
  /\ CheckDomain => (approved = Base[b] /\ reconciled = Base[b])
  /\ st' = [st EXCEPT ![b] = "approved"]
  /\ approved' = approved + 1
  /\ outbox' = outbox \cup {b}
  /\ UNCHANGED <<stopAtt, reconciled, KernelVars>>

Reject(b) ==
  /\ st[b] = "held" /\ st' = [st EXCEPT ![b] = "rejected"]
  /\ UNCHANGED <<stopAtt, approved, reconciled, outbox, KernelVars>>

Supersede(b) ==
  /\ st[b] = "held" /\ st' = [st EXCEPT ![b] = "superseded"]
  /\ UNCHANGED <<stopAtt, approved, reconciled, outbox, KernelVars>>

\* --- revoke-only stop (ADR-0012) and abandon (ADR-0016) ---
Stop(b) ==       \* one append-only row. It never moves a state, a pointer or a counter.
  /\ st[b] \in {"approved", "publishing", "uncertain"} /\ stopAtt[b] = -1
  /\ stopAtt' = [stopAtt EXCEPT ![b] = att[b]]
  /\ UNCHANGED <<st, approved, reconciled, outbox, KernelVars>>

Abandon(b) ==    \* an unexposed head release (expired or stopped) is withdrawn, the pointer goes back by one
  /\ \/ st[b] = "approved" /\ op[b] = "none"
     \/ AbandonExposed /\ st[b] = "publishing"
  /\ approved = Base[b] + 1
  /\ st' = [st EXCEPT ![b] = "abandoned"] /\ approved' = approved - 1 /\ outbox' = outbox \ {b}
  /\ UNCHANGED <<stopAtt, reconciled, KernelVars>>

\* --- leases and fencing ---
Fence(w) == lholder = w /\ wtok[w] = ltoken
Alive(w) == wtok[w] # 0
Guard(w) == Alive(w) /\ (CheckFence => Fence(w))
Mark(w) == bad' = (bad \/ ~Fence(w))

Acquire(w) ==
  /\ lholder = "none" /\ ltoken < MaxTok
  /\ ltoken' = ltoken + 1 /\ lholder' = w /\ wtok' = [wtok EXCEPT ![w] = ltoken + 1]
  /\ UNCHANGED <<stopAtt, st, approved, reconciled, outbox, op, att, msg, eff, bad>>

Expire ==
  /\ lholder # "none" /\ lholder' = "none"
  /\ UNCHANGED <<stopAtt, st, approved, reconciled, outbox, ltoken, wtok, op, att, msg, eff, bad>>

Crash(w) ==
  /\ Alive(w) /\ wtok' = [wtok EXCEPT ![w] = 0]
  /\ UNCHANGED <<stopAtt, st, approved, reconciled, outbox, ltoken, lholder, op, att, msg, eff, bad>>

\* --- publisher ---
Claim(w, b) ==
  /\ Guard(w) /\ st[b] = "approved" /\ op[b] = "none"
  /\ CheckStop => stopAtt[b] = -1
  /\ st' = [st EXCEPT ![b] = "publishing"] /\ op' = [op EXCEPT ![b] = "NOT_SENT"] /\ Mark(w)
  /\ UNCHANGED <<stopAtt, approved, reconciled, outbox, ltoken, lholder, wtok, att, msg, eff>>

Attempt(w, b) ==   \* ATTEMPTED is committed before the send
  /\ Guard(w) /\ op[b] = "NOT_SENT"
  /\ CheckStop => stopAtt[b] = -1
  /\ op' = [op EXCEPT ![b] = "ATTEMPTED"] /\ att' = [att EXCEPT ![b] = att[b] + 1] /\ Mark(w)
  /\ UNCHANGED <<stopAtt, st, approved, reconciled, outbox, ltoken, lholder, wtok, msg, eff>>

Send(w, b) ==      \* one request per attempt. Not fenced: the network does not know tokens.
  /\ Alive(w) /\ op[b] = "ATTEMPTED" /\ msg[b] < att[b]
  /\ msg' = [msg EXCEPT ![b] = msg[b] + 1] /\ eff' = [eff EXCEPT ![b] = TRUE]
  /\ UNCHANGED <<stopAtt, st, approved, reconciled, outbox, ltoken, lholder, wtok, op, att, bad>>

FailNotSent(w, b) \* connect failed: provably nothing left the host
  == /\ Guard(w) /\ op[b] = "ATTEMPTED" /\ msg[b] < att[b]
     /\ op' = [op EXCEPT ![b] = "NOT_SENT"] /\ att' = [att EXCEPT ![b] = att[b] - 1] /\ Mark(w)
     /\ UNCHANGED <<stopAtt, st, approved, reconciled, outbox, ltoken, lholder, wtok, msg, eff>>

Finish(w, b, ok) ==  \* the response arrived (ok) or was lost (not ok)
  /\ Guard(w) /\ op[b] = "ATTEMPTED" /\ msg[b] = att[b] /\ Mark(w)
  /\ IF ok THEN /\ op' = [op EXCEPT ![b] = "CONFIRMED"] /\ st' = st
           ELSE /\ op' = [op EXCEPT ![b] = "UNCERTAIN"] /\ st' = [st EXCEPT ![b] = "uncertain"]
  /\ UNCHANGED <<stopAtt, approved, reconciled, outbox, ltoken, lholder, wtok, att, msg, eff>>

Recover(w, b) ==    \* a new holder finds a leftover ATTEMPTED operation: the outcome is unknown
  /\ Guard(w) /\ op[b] = "ATTEMPTED" /\ Mark(w)
  /\ op' = [op EXCEPT ![b] = "UNCERTAIN"] /\ st' = [st EXCEPT ![b] = "uncertain"]
  /\ UNCHANGED <<stopAtt, approved, reconciled, outbox, ltoken, lholder, wtok, att, msg, eff>>

Resend(w, b) ==     \* bug switch only: blind retry after UNCERTAIN
  /\ AllowResend /\ Guard(w) /\ op[b] = "UNCERTAIN" /\ Mark(w)
  /\ op' = [op EXCEPT ![b] = "NOT_SENT"] /\ st' = [st EXCEPT ![b] = "publishing"]
  /\ UNCHANGED <<stopAtt, approved, reconciled, outbox, ltoken, lholder, wtok, att, msg, eff>>

\* --- reconciler ---
Reconcile(w, b) ==
  /\ Guard(w) /\ st[b] \in {"publishing", "uncertain"} /\ op[b] \in {"CONFIRMED", "UNCERTAIN"}
  /\ CheckReadback => eff[b]
  /\ st' = [st EXCEPT ![b] = "reconciled"] /\ op' = [op EXCEPT ![b] = "CONFIRMED"]
  /\ reconciled' = approved /\ Mark(w)
  /\ UNCHANGED <<stopAtt, approved, outbox, ltoken, lholder, wtok, att, msg, eff>>

Manual(w, b) ==
  /\ Guard(w) /\ op[b] = "UNCERTAIN" /\ ~eff[b] /\ Mark(w)
  /\ op' = [op EXCEPT ![b] = "MANUAL"] /\ st' = [st EXCEPT ![b] = "manual_recovery"]
  /\ UNCHANGED <<stopAtt, approved, reconciled, outbox, ltoken, lholder, wtok, att, msg, eff>>

Next == \/ \E b \in Batches : Approve(b) \/ Reject(b) \/ Supersede(b) \/ Stop(b) \/ Abandon(b)
        \/ \E w \in Workers : Acquire(w) \/ Crash(w)
        \/ Expire
        \/ \E w \in Workers, b \in Batches :
             Claim(w, b) \/ Attempt(w, b) \/ Send(w, b) \/ FailNotSent(w, b) \/ Recover(w, b)
               \/ Resend(w, b) \/ Reconcile(w, b) \/ Manual(w, b) \/ Finish(w, b, TRUE)
               \/ Finish(w, b, FALSE)
Spec == Init /\ [][Next]_vars

\* Safety properties
ReleasedSet == {b \in Batches : st[b] \in Rel}
NoTwoReleasesFromOneBase ==
  \A b1, b2 \in ReleasedSet : b1 # b2 => Base[b1] # Base[b2]
PointerMatchesReleases == approved = Cardinality(ReleasedSet)
OutboxOnlyForApproved == outbox = ReleasedSet
ReconciledNeverAhead == reconciled <= approved
\* Delivery
StopMeansNoNewAttempt == \A b \in Batches : stopAtt[b] >= 0 => att[b] <= stopAtt[b]
NoUnapprovedEffect == \A b \in Batches : eff[b] => st[b] \in Rel \ {"approved"}
AtMostOneSend == \A b \in Batches : msg[b] <= 1
NotSentMeansNothingSent == \A b \in Batches : op[b] = "NOT_SENT" => msg[b] = att[b]
ReconciledOnlyWithEffect == \A b \in Batches : st[b] = "reconciled" => eff[b]
NoStaleWrite == ~bad
OpMatchesState == \A b \in Batches :
    /\ op[b] = "CONFIRMED" => st[b] \in {"publishing", "reconciled"}
    /\ op[b] = "UNCERTAIN" => st[b] \in {"uncertain"}
    /\ op[b] = "MANUAL" => st[b] = "manual_recovery"
====
