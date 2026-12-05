# Anomalous scores, high hold rate, drift (alerts ScoreAnomalous, HoldRateHigh, DriftWatchRaised)

Meaning: the detector sees something unusual. The detector only advises. Every batch still waits for a person.

- ScoreAnomalous: a held batch has a score more than 3 times its threshold.
- HoldRateHigh: more than 10 percent of the assessments in the last 24 hours recommend hold. The budget is 1 percent. The gauge stays 0 below 20 assessments.
- DriftWatchRaised: the drift watch of a held batch has `evidence.drift.alert` true.

1. Open the held batch in the review screen and read its evidence (score, reasons, changes, impact).
2. For a score alert, review that batch first. Do not release it only because the score is old news.
3. For a high hold rate, check the source for a mass change (a reorganization, a bulk import). If the HR feed is legitimate, label the batches as legitimate. If the feed is wrong, contact the HR owner.
4. For a drift alert, read `evidence.drift.value`. If drift persists for several days, ask for a retrain with new labels. The alert never changes the hold decision.
5. Never change an assessment by hand.
