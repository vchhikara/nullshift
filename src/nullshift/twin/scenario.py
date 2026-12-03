"""Run the twin: routine truth, legitimate exceptional changes, persistent observed faults.

The observed state follows truth through daily changes, except fields held by a fault
(`stuck`). A stuck field keeps its wrong value until a modeled repair or until truth changes
that field. Truth is never altered by a fault.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np

from . import faults
from .config import DEV_SEEDS, Config, date_of, split_of
from .feed import ObservedDay
from .org import Org
from .policy import parse, privileged, role_policy
from .truth import FAULT_FAMILIES, LEGIT_KINDS, Label, ids_digest

MOCK_FAULTS = ("duplicate_row", "missing_part", "duplicate_conflict", "replay_part", "reorder")
FIXTURE = Path(__file__).resolve().parents[3] / "docs/evidence/freeze/fingerprints.json"


class Refused(Exception):
    """A hidden-seed config without a committed fingerprint."""


def check_frozen(cfg: Config) -> None:
    if cfg.seed in DEV_SEEDS:
        return
    ok = FIXTURE.exists() and cfg.digest() in json.loads(FIXTURE.read_text())["configs"]
    if not ok:
        raise Refused("config digest is not in the committed fingerprint file")


def streams(seed: int) -> list[np.random.Generator]:
    """One independent stream each: population, routine, plans, corruption, legit."""
    return [np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(5)]


def simulate(cfg: Config) -> Iterator[tuple[ObservedDay, list[Label]]]:
    check_frozen(cfg)
    pop, routine, plans_rng, corr, legit_rng = streams(cfg.seed)
    org = Org(cfg, pop, routine, plans_rng)
    obs = {i: dict(r) for i, r in org.rows.items()}
    stuck: dict[tuple[str, str], str] = {}
    tprev = dict(org.rows)  # truth before today's change
    episodes: dict[str, dict[str, Any]] = {}  # open faults: repair day, keys
    gradual: dict[str, Any] | None = None
    serial = 0

    def apply_fault(eff: faults.Effect, ep: str) -> list[str]:
        for i, f in eff.items():
            if i in obs:
                for k, v in f.items():
                    obs[i][k] = v
                    stuck[(i, k)] = ep
        return sorted(eff)

    for day in range(cfg.days):
        sp = split_of(day)
        labels: list[Label] = []
        plans: list[dict[str, Any]] = []
        tch = org.step(day)
        # legitimate exceptional changes (truth changes, so observed follows)
        lp = cfg.legit_rate * {"train": 0.3, "calibration": 0.0}.get(sp, 1.0)
        if legit_rng.random() < lp:
            kind = str(legit_rng.choice(LEGIT_KINDS, p=[0.3, 0.2, 0.25, 0.15, 0.1]))
            pre = dict(org.rows)
            extra, ids = org.legit(kind, legit_rng, day)
            tch.update(extra)
            serial += 1
            ev = bool(legit_rng.random() < 0.5)
            if ev:
                plans.append({"plan_id": f"P{serial:05d}", "day": day, "kind": kind,
                              "scope_digest": ids_digest(ids), "size": len(ids),
                              "authorized_by": "hr-governance"})
            fl = {f for i, new in extra.items() if new and i in pre for f in new
                  if pre[i][f] != new[f]}
            labels.append(Label(day, "legit", kind, f"L{serial:05d}", len(ids), ids_digest(ids),
                                evidence=ev, extra={"profile": profile(
                                    {**org.rows}, ids, fl, org.dept_family)}))
        # follow truth
        changes: dict[str, dict[str, Any] | None] = {}
        for i, new in tch.items():
            if new is None:
                if i in obs:
                    del obs[i]
                    changes[i] = None
                for sk in [s for s in stuck if s[0] == i]:
                    del stuck[sk]
                continue
            cur = obs.get(i)
            merged = dict(new)
            if cur is not None:
                for f in new:
                    if (i, f) in stuck:
                        if tprev[i][f] != new[f]:
                            del stuck[(i, f)]  # truth changed the field: the source rewrote it
                        else:
                            merged[f] = cur[f]
            if cur != merged:
                obs[i] = merged
                changes[i] = merged
        for i, new in tch.items():
            if new is None:
                tprev.pop(i, None)
            else:
                tprev[i] = new
        # repairs of earlier faults
        for ep in [e for e, v in episodes.items() if v["repair"] == day]:
            fixed = [k for k, e in stuck.items() if e == ep]
            for i, f in fixed:
                del stuck[(i, f)]
                if i in obs and i in org.rows:
                    obs[i][f] = org.rows[i][f]
                    changes[i] = obs[i]
            ids = sorted({i for i, _ in fixed})
            labels.append(Label(day, "repair", "repair", ep, len(ids), ids_digest(ids)))
            del episodes[ep]
        # faults (development and test only), at random times, never on a fixed cycle
        if sp in ("development", "test"):
            for fam in FAULT_FAMILIES:
                if fam == "gradual" or corr.random() >= cfg.fault_rate:
                    continue
                serial += 1
                ep = f"F{serial:05d}"
                k = faults.cohort_size(corr, cfg.population)
                eff = _make(fam, obs, org, corr, k, day)
                mock = str(corr.choice(MOCK_FAULTS)) if fam == "integrity" else None
                fl = {f for v in eff.values() for f in v}
                ids = apply_fault(eff, ep)
                if fam != "integrity" and not ids:
                    continue
                if fam != "integrity":  # an integrity fault has no rows to repair
                    rep = day + 1 + int(corr.geometric(1 / 8)) if corr.random() > 0.15 else -1
                    episodes[ep] = {"repair": rep}
                labels.append(Label(day, "fault", fam, ep, len(ids), ids_digest(ids),
                                    mock_fault=mock,
                                    extra={"profile": profile(obs, ids, fl, org.dept_family)}))
                for i in ids:
                    changes[i] = obs[i]
            if gradual is None and corr.random() < cfg.fault_rate:
                serial += 1
                gradual = {"ep": f"F{serial:05d}", "start": day, "len": int(corr.integers(4, 12)),
                           "ids": set(), "peak": max(2, faults.cohort_size(corr, cfg.population) // 4)}
            if gradual is not None:
                n = gradual["peak"] * (day - gradual["start"] + 1) // gradual["len"]
                ids = apply_fault(faults.wrong_designation(obs, corr, max(1, n), org.managers_by_dept(),
                                                           org.title), gradual["ep"])
                gradual["ids"] |= set(ids)
                for i in ids:
                    changes[i] = obs[i]
                if day - gradual["start"] + 1 >= gradual["len"]:
                    g = sorted(gradual["ids"])
                    labels.append(Label(gradual["start"], "fault", "gradual", gradual["ep"],
                                        len(g), ids_digest(g), extra={"days": gradual["len"]}))
                    episodes[gradual["ep"]] = {"repair": day + 1 + int(corr.geometric(1 / 10))}
                    gradual = None
        yield (ObservedDay(day, date_of(day).isoformat(), sp, {i: dict(r) for i, r in obs.items()},
                           changes, plans), labels)


def _make(fam: str, obs: dict[str, Any], org: Org, rng: np.random.Generator, k: int, day: int,
          ) -> faults.Effect:
    mg = org.managers_by_dept()
    if fam == "bulk_designation":
        return faults.wrong_designation(obs, rng, k, mg, org.title)
    if fam == "correlated_org":
        return faults.cohort_remap(obs, rng, k, mg, org.dept_family, org.title)
    if fam == "privileged_exposure":
        return faults.privilege_flip(obs, rng, k, mg, org.title)
    if fam == "mass_status":
        return faults.mass_status(obs, rng, k)
    if fam == "graph_corruption":
        return faults.graph_break(obs, rng, max(2, k // 10))
    if fam == "mapping_change":
        tgt = faults.rename_target(obs, rng)
        return faults.rename(obs, tgt[0], tgt[1], day) if tgt else {}
    return {}  # integrity: no row effect, the transport is faulted in the mock source


def profile(rows: dict[str, Any], ids: list[str], fields: set[str],
            dept_family: dict[str, str]) -> dict[str, Any]:
    """Observable shape of a change: which fields moved and how many rows keep title family
    equal to department family. Used to prove matched pairs look alike."""
    live = [rows[i] for i in ids if i in rows and rows[i]["status"] == "active"]
    ok = [r for r in live if (p := parse(r["title"])) and p[0] == dept_family.get(r["department"])]
    return {"fields": sorted(fields), "family_match": len(ok) / len(live) if live else None,
            "policy_ok": all(r["privileged"] == privileged(*(parse(r["title"]) or ("", 0)))
                             for r in live)}


def run_digest(cfg: Config) -> str:
    h = hashlib.sha256()
    for d, labs in simulate(cfg):
        h.update(json.dumps([d.day, d.changes, d.plans, [x.dict() for x in labs]],
                            sort_keys=True).encode())
    return h.hexdigest()


def write_run(cfg: Config, out: Path) -> dict[str, str]:
    """Write the observed stream and the truth in separate folders, with hashes."""
    (out / "observed").mkdir(parents=True, exist_ok=True)
    (out / "truth").mkdir(exist_ok=True)
    plans, labels = [], []
    with (out / "observed/batches.jsonl").open("w") as f:
        for d, labs in simulate(cfg):
            f.write(json.dumps({"day": d.day, "date": d.date, "split": d.split,
                                "changes": d.changes}, sort_keys=True) + "\n")
            plans += d.plans
            labels += [x.dict() for x in labs]
    (out / "observed/plans.jsonl").write_text("".join(json.dumps(p) + "\n" for p in plans))
    (out / "truth/truth_labels.jsonl").write_text("".join(json.dumps(x) + "\n" for x in labels))
    (out / "role_policy.json").write_text(json.dumps(role_policy(), indent=1))
    (out / "generation_config.json").write_text(json.dumps(
        {**cfg.__dict__, "digest": cfg.digest()}, indent=1))
    hashes = {p.relative_to(out).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(out.rglob("*")) if p.is_file() and p.name != "hashes.json"}
    (out / "hashes.json").write_text(json.dumps(hashes, indent=1))
    return hashes
