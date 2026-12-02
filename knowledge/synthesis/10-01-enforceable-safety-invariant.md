## 10. Preventive Governance and Quarantine

### 10.1 Enforceable safety invariant

Define an authorized release record `L=(tenant,domain,source lineage,batch digest,base generation,canonical candidate digest,assessment digest,feature/model/calibration versions,policy version,target-base/impact-plan digest,authorization evidence,expiry,release id)`. An operation or exposed snapshot generation attributable to candidate batch `B` is permitted only when:

1. `B` is sealed, contract-valid, and immutable under the admitted canonical representation;
2. a durable release `L` binds `B`, the exact base and versioned assessed plan, with valid automatic policy or verified human authorization/quorum at dispatch eligibility check;
3. the target request or page is derived exclusively from the approved immutable plan/generation, with scoped connector credentials, stable operation identity and current ordering/fencing checks;
4. the source/IGA architecture offers no alternative path for unapproved candidate content to cause IGA mutation or derived provisioning within the defined protected domain.

Formally, for every dispatched candidate-derived operation `o`, require `exists L: Authorized(L) AND Bind(o,L) AND EligibleAtDispatch(L)`. In a pull integration every returned candidate record must belong to a single approved generation requested through an authorized, pinned cursor. Thus no unapproved batch can reach the adapter; the intended stronger statement of no unauthorized IGA/target effects additionally requires exclusive routing, trusted IGA execution and external operations attributable to that plan. The gate cannot prevent an independent administrator or compromised downstream system from mutating identities outside its controlled boundary. Prove configuration of every connector, scheduler, cached source, manual import and emergency route; validate negative bypass attempts. Do not promise all external side effects are atomic or that a malicious authorized actor cannot abuse authority.

