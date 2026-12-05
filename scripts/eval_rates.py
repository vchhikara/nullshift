"""F5: one table per report with the rate of each day class next to fault recall.

Usage: uv run python scripts/eval_rates.py <report.json> [detector] [--md out.md]
Reads a report made by scripts/eval_detect.py (read-only). The old "quiet-normal rate" mixed the classes.
Here normal, legitimate (with and without plan evidence), repair and fault days have their own columns.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def pct(k: int, n: int) -> str:
    return f"{k}/{n} ({100 * k / n:.1f}%)" if n else "none"


def rows(rep: dict[str, Any], det: str) -> list[dict[str, str]]:
    out = []
    for b, e in rep["dets"][det]["budgets"].items():
        k, n = e["false_holds"][:2]
        out.append({"budget": f"{float(b) * 100:g}%",
                    "normal": pct(k, n),
                    "legit_ev": pct(*e["legit_ev"]), "legit_noev": pct(*e["legit_noev"]),
                    "repair": pct(*e["repair"]),
                    "fault recall": pct(*e["all_fault_days"][:2])})
    return out


def table(rep: dict[str, Any], det: str = "policy") -> str:
    r = rows(rep, det)
    head = ["budget", "normal", "legit_ev", "legit_noev", "repair", "fault recall"]
    c = rep["classes"]
    lines = [f"Detector `{det}`, split `{rep['split']}`. Day classes in the split: "
             + ", ".join(f"{k} {v}" for k, v in sorted(c.items())) + ".",
             "Hold rate of each class. Normal = false holds. Legit and repair are holds that a person must review.",
             "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(x[h] for h in head) + " |" for x in r]
    return "\n".join(lines)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    rep = json.loads(Path(a[0]).read_text())
    txt = table(rep, a[1] if len(a) > 1 else "policy")
    if "--md" in sys.argv:
        Path(sys.argv[sys.argv.index("--md") + 1]).write_text(txt + "\n")
    print(txt)
