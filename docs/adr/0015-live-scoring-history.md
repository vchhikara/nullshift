# ADR-0015: Live scoring history (gap register A1, A2, A3, A4, A5, A6)

Status: Proposed (2026-12-05). Design only. No code yet.
Requirements: ML-02, ML-04, ML-08
Evidence: `docs/review/gap-register-2026-12-05.md`.

## Context

`review/assess.py` builds a fresh `Extractor` for each batch. The offline `Stream` keeps one extractor across days. The difference was measured on 2026-12-05 (dev seed 1001, 86 days, the `bank` channel only):

- Mean `n_rare_title` is 15.09 live and 6.35 in the stream. Every title change is rare when the transition counts start empty.
- Mean `n_rare_dept` is 2.55 live and 0.03 in the stream.
- Mean `n_unseen` is 3.08 live and 1.41 in the stream.
- Days above the 99th-percentile calibration threshold: 42 live and 36 in the stream, of 86.

So the committed detection results describe the stream path. The live path scores differently. Plans (A3) and CUSUM (A4) are also missing live.

## Options

1. **Replay at assess time.** Rebuild the extractor from the last N reconciled batches of the domain. No new state. The cost grows with N and needs every old artifact.
2. **Saved extractor state.** Save the extractor state (transition counts, seen categories, orphan and cycle counts, CUSUM value) in the content-addressed store. Advance it only when a batch is reconciled. Assess loads the state of the base generation.
3. **Retrain on the live shape.** Train the model with the same fresh-extractor features. The model then matches the live path. The offline evidence would need a new freeze and a new hidden draw.

## Proposed decision

Option 2, with these rules:

1. The state is an artifact keyed by tenant and domain, written by the reconciler step when the generation advances. A rejected or unreconciled batch never changes it.
2. Assess reads the state that belongs to the reconciled base generation. A missing state (a new domain) starts empty and the evidence says so.
3. The transition counts follow the stream rule: they grow only during the training and calibration window of the model, so a live batch reads them and never writes them. This keeps the live features equal to the frozen stream features. It needs no change in `src/nullshift/detect/`.
4. Plan records (A3) come from a plan feed that does not exist yet. Until then the evidence says "no plan feed". This stays an owner decision (GOV-06).
5. CUSUM (A4): the 2026-12-03 combined-rule decision shows that adding it to `COMBINED` tripled false holds. It runs as an advisory channel with saved state and appears in the evidence. It does not enter the hold score. The owner decides whether it should.
6. Elapsed days (A6): assess records the days between base and candidate `as_of`. When it is more than one, the evidence shows a warning and the batch size per day. Normalizing the model input needs an owner decision, because the model trained on daily batches.
7. Test (A5): a committed test replays one twin seed through `Stream` and through the live path with saved state and asserts equal features for every day.

## Consequences

- The frozen detector files stay untouched. The change lives in `review/`, `delivery/reconciler` hooks and a new state helper.
- A new migration may be needed for the pointer from a domain generation to its state digest (migration 0009 or later).
- The state helper needs a mutation entry in `scripts/mutation_check.py`.

## Open questions for the owner

- Accept option 2? Option 3 gives a simpler runtime but resets the detection evidence.
- CUSUM: advisory channel or keep out?
- Elapsed days: warning only, or normalize?
