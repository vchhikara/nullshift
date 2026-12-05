# H2 sparse 1M-employee experiment (completed 2026-12-05)

- What: the reference prototype of the research folder, run once with 1,000,000 employees. The earlier attempt (`knowledge/research/IADS-02/13-Reference-Implementations/evidence/ATTEMPTED-1M.md`) ended at a 120 s tool limit with no result.
- Method: the folder `knowledge/research/IADS-02/13-Reference-Implementations/{nullshift,config,requirements.txt}` was copied to a scratch folder outside the repository. The same command ran there with this repository's Python 3.14 environment (numpy 2.5.5, scikit-learn 1.9.1, newer than the pinned 2.3.5 and 1.8.0), one thread, a systemd scope with 6 GiB memory limit, under `flock var/heavy.lock`:
  `python -m nullshift.benchmark --n 1000000 --seed 41 --out evidence/n1000000-s41`
- Result (measured, one run, exit code 0): wall time 21.9 s (the program reports 21.2 s), peak RSS 568,504 KiB (555 MiB), 3,224,175 events. Files: `docs/evidence/h2/n1000000-s41-result.json`, `docs/evidence/h2/time.txt`. The scratch copy also holds `batch_scores.csv` (not copied).
- Scores on the test split (26 fault batches, 74 other batches): robust multifeature 16 true positives, 3 false positives (recall 0.62, false quarantine rate 0.04). Isolation forest 15 and 3. Ensemble 16 and 3. Designation-rate-only 18 and 33 (false quarantine rate 0.45).
- Reading: the prototype handles 1M employees in 22 s and 0.56 GiB. The earlier timeout came from the 120 s tool limit and not from a failure of the code (INFERRED, because the earlier run was never profiled). The scores are synthetic fault-label classification on one seed. They are not a production claim.
- Limits: one seed. The library versions differ from the pins. The result was not compared to the 100k run score by score.
- `knowledge/` was not changed: `git status --short knowledge` prints nothing.
