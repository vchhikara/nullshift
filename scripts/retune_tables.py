"""Print the markdown tables of docs/evidence/detector-retune-report.md from the retune-*.json files."""
from __future__ import annotations

import json
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "docs/evidence/detect"
SETS = {"tuning": ("retune-tuning-baseline.json", "retune-tuning-final.json"),
        "hidden": ("retune-hidden-baseline.json", "retune-hidden-final.json")}
ROWS = [("stream", "combined", "stream, served score"), ("stream", "policy", "stream, complete policy"),
        ("live", "served", "live, served score"), ("live", "policy", "live, complete policy")]
FAM = ("gradual", "mass_status", "mapping_change", "graph_corruption", "privileged_exposure",
       "bulk_designation", "correlated_org")


def pct(a: int, n: int) -> str:
    return f"{a}/{n} ({100 * a / n:.1f}%)" if n else "0/0"


def main() -> None:
    for name, (b, f) in SETS.items():
        old, new = (json.loads((D / x).read_text()) for x in (b, f))
        print(f"\n### {name}: classes {new['stream']['combined']['classes']}, blocked configs "
              f"{len(new['meta'].get('blocked_configs', []))}\n")
        print("| Mode | Metric (budget 1 %) | Before | After |\n|---|---|---|---|")
        for mode, k, lab in ROWS:
            o, n = old[mode][k]["budgets"]["0.01"], new[mode][k]["budgets"]["0.01"]
            g = lambda e, key: e[key]  # noqa: E731
            print(f"| {lab} | fault-day recall (M1/M4) | {pct(*g(o, 'fault_days')[:2])} | {pct(*g(n, 'fault_days')[:2])} |")
            print(f"| {lab} | gradual day recall | {pct(*o['day_recall']['gradual'][:2])} | {pct(*n['day_recall']['gradual'][:2])} |")
            ep = lambda e: f"{e['episode_recall']['gradual']['caught']}/{e['episode_recall']['gradual']['n']}, median delay {e['episode_recall']['gradual']['median_delay_days']}"  # noqa: E731
            print(f"| {lab} | gradual episode recall | {ep(o)} | {ep(n)} |")
            print(f"| {lab} | mass status day recall (M3) | {pct(*o['day_recall']['mass_status'][:2])} | {pct(*n['day_recall']['mass_status'][:2])} |")
            for c, t in (("legit_ev", "legit with plan held"), ("legit_noev", "legit without plan held"), ("repair", "repair days held")):
                print(f"| {lab} | {t} (M5) | {pct(*o[c])} | {pct(*n[c])} |")
            print(f"| {lab} | normal false holds (M6) | {pct(*o['normal_false_holds'][:2])} | {pct(*n['normal_false_holds'][:2])} |")
            print(f"| {lab} | quiet-normal false holds (M6) | {pct(*o['quiet_false_holds'][:2])} | {pct(*n['quiet_false_holds'][:2])} |")
        print("\nFault-day recall by budget (served score / complete policy), stream mode and live mode:\n")
        print("| Budget | stream served before | after | stream policy before | after | live served before | after | live policy before | after |\n|---|---|---|---|---|---|---|---|---|")
        for bud in ("0.005", "0.01", "0.02", "0.05"):
            cells = [pct(*x[m][k]["budgets"][bud]["fault_days"][:2]) for m, k in (("stream", "combined"), ("stream", "policy"), ("live", "served"), ("live", "policy")) for x in (old, new)]
            print(f"| {bud} | " + " | ".join(cells) + " |")
        print("\nDay recall by family, stream complete policy (before, after):\n")
        print("| Family | Before | After |\n|---|---|---|")
        for fam in FAM:
            o, n = (x["stream"]["policy"]["budgets"]["0.01"]["day_recall"][fam] for x in (old, new))
            print(f"| {fam} | {pct(*o[:2])} | {pct(*n[:2])} |")
        print("\nNormal hold rate needed for 95 % recall, stream policy (descriptive): before "
              f"{old['stream']['normal_hold_rate_at_recall_policy']['0.95']:.3f}, after "
              f"{new['stream']['normal_hold_rate_at_recall_policy']['0.95']:.3f}")


if __name__ == "__main__":
    main()
