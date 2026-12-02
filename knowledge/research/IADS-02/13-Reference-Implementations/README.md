# Runnable offline reference

This original code is a research demonstration, not production service. It never accesses network, actual HR data or IGA. `twin.py` is a seeded sparse simulator, `detect.py` transparent transition/rate/robust features and rank calibrator, `benchmark.py` temporal evaluation of designation-rate baseline, robust, IF, and fusion, `gate.py` SQLite mock safety control, `tests/test_reference.py` 14 tests. The gate and benchmark are separate examples: no integration into automatic policy, no actual API or connector. Test code calls trusted local actor/role arguments; never expose these methods directly on a network. See limitations in ML design and twin specification.

## Reproduce locally (Linux / macOS with Python 3.13, resource module; on Windows use WSL or adapt RSS measurement)

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v
mkdir -p my-results
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 python -m nullshift.benchmark --n 1000 --seed 41 --out my-results/n1000-s41
for n in 1000 10000 100000; do
  for seed in 41 72 103; do
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 python -m nullshift.benchmark --n "$n" --seed "$seed" --out "my-results/n${n}-s${seed}"
  done
done
# Optional, resource-intensive and not completed in original environment:
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 python -m nullshift.benchmark --n 1000000 --seed 41 --out my-results/n1000000-s41
```

Use fresh `--out` paths to preserve supplied evidence; command writes result.json and batch_scores.csv, stdout summary. Do not infer reproducibility of wall-clock metrics on other hardware. Direct dependencies were available locally; installing from package index requires network and environment permission. Reference run used Linux Python 3.13.5, NumPy 2.3.5, scikit-learn 1.8.0. `evidence/environment.txt` records relevant versions. No deployment dependencies or containers installed. The code is designed for repeatability under pinned versions, but full lock with wheel hashes not generated; results depend on platform RNG/numerical libraries. Event-level output is aggregated, but generator seed + config reproduces event truth. No full raw employee data stored; no real PII. Preserve benchmark outputs and test logs.

## External references (links, not vendored)

- [scikit-learn outlier detection](https://scikit-learn.org/stable/modules/outlier_detection) (S11), use licensed library API; source BSD-3-Clause.
- [Twitter AnomalyDetection](https://github.com/twitter/AnomalyDetection) (S25), GPLv3 historical R reference, not copied or used. S07 paper gives technique background.
- [River ADWIN](https://github.com/online-ml/river/blob/main/river/drift/adwin.py) (S13), potential online drift reference; not used in prototype.
- [TFDV](https://www.tensorflow.org/tfx/data_validation/get_started) (S12), schema/skew/drift validation; not used.
- [MLflow registry](https://mlflow.org/docs/latest/registry/) (S23), optional registry; not installed.

No proprietary or restricted implementation obtained. Original algorithms/pseudocode are independently written. See root LICENCES.md for rights and caveats. Benchmarks are exploratory. The preliminary run was preserved; threshold sweep fixed to handle arbitrary real scores and ties efficiently. Test labels were not used in model fitting or threshold selection, but the analyst has seen exploratory results; a fresh confirmatory experiment is needed. Prototype does not implement the full synthetic specification, graph, complete identity snapshots, dynamic population, real risk simulator, HR plans, audit external anchoring, production authentication, concurrency across distributed processes, rebase or recovery of a real target. The simulated sink has a durable SQLite idempotency table; real target may not support this. No claims of enterprise readiness.
