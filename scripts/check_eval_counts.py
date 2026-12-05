"""F7: print each evaluation count with its source and flag disagreements.

Usage: uv run python scripts/check_eval_counts.py
Reads README.md, test-report.json, hidden2-counts.json and hidden2-all.json in docs/evidence/detect (read-only).
Exit 1 when the numbers disagree in a way that `docs/evidence/eval-counts-note.md` does not explain.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "docs/evidence/detect"


def numbers() -> list[tuple[str, str, int]]:
    """(what, source, value) rows."""
    readme = (D / "README.md").read_text()
    test = json.loads((D / "test-report.json").read_text())["dets"]["policy"]["budgets"]
    h2c = json.loads((D / "hidden2-counts.json").read_text())
    h2 = json.loads((D / "hidden2-all.json").read_text())["dets"]["policy"]["budgets"]["0.01"]
    row = re.search(r"\| Test, 5 dev seeds \|.*?\| (\d+) / (\d+) / (\d+) / (\d+) of 358 \|", readme)
    held = re.search(r"Repair days held: (\d+) of 93", readme)
    gr = re.search(r"Gradual episodes are (\d+) in the evaluator and (\d+) by label id", readme)
    assert row and held and gr, "README layout changed"
    return [
        ("fault days held at 0.5% budget (test, policy)", "README.md table", int(row[1])),
        ("fault days held at 0.5% budget (test, policy)", "test-report.json all_fault_days", test["0.005"]["all_fault_days"][0]),
        ("repair days held of 93 (test, policy, 1% budget)", "README.md text", int(held[1])),
        ("repair days held of 93 (test, policy, 1% budget)", "test-report.json repair", test["0.01"]["repair"][0]),
        ("gradual episodes (second draw)", "README.md, evaluator", int(gr[1])),
        ("gradual episodes (second draw)", "hidden2-all.json episode_recall", h2["episode_recall"]["gradual"][1]),
        ("gradual episodes (second draw)", "README.md, by label id", int(gr[2])),
        ("gradual episodes (second draw)", "hidden2-counts.json", h2c["fault_episodes_by_family"]["gradual"]),
    ]


def main() -> int:
    rows = numbers()
    bad = 0
    for what in dict.fromkeys(r[0] for r in rows):
        vals = [(s, v) for w, s, v in rows if w == what]
        print(what)
        for s, v in vals:
            print(f"  {v:>5}  {s}")
    # Pairs that must agree. The two gradual counts differ by design: see eval-counts-note.md.
    for a, b in ((0, 1), (2, 3), (4, 5), (6, 7)):
        if rows[a][2] != rows[b][2]:
            bad += 1
            print(f"DISAGREE: {rows[a][1]} {rows[a][2]} against {rows[b][1]} {rows[b][2]}")
    ev, lab = rows[5][2], rows[7][2]
    print(f"evaluator {ev} against label id {lab}: the difference is explained in docs/evidence/eval-counts-note.md"
          if ev != lab else "evaluator and label id agree")
    print("RESULT:", "numbers agree" if not bad else f"{bad} source pair(s) disagree")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
