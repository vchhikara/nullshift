"""Latent organization (SIM-01). Truth rows use the exact ingest schema.

Invariant: a manager always has a higher grade than the report, so no cycle can form.
Grade and hire day stay latent and never appear in observed rows. Location, tenure and the cost
center are observed fields (F11, synthetic): tenure is the tenure at the first feed record (reset on
rehire), so rows do not change every day. The cost center follows the department in truth.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from . import faults
from .config import FAMILIES, Config, calendar
from .policy import parse, privileged, role_policy  # noqa: F401

Row = dict[str, Any]
ROOT_GRADE, HEAD_GRADE = 6, 5
GRADE_P = (0.35, 0.30, 0.20, 0.15)
LOCATIONS = ("north", "south", "east", "west")


def cost_center(dept: str | None) -> dict[str, str]:
    return {"cost_center": f"CC{dept}"} if dept else {}


class Org:
    def __init__(self, cfg: Config, pop: np.random.Generator, routine: np.random.Generator,
                 plans: np.random.Generator) -> None:
        self.cfg, self.rng, self.routine, self.plans = cfg, pop, routine, plans
        self.rows: dict[str, Row] = {}
        self.latent: dict[str, dict[str, Any]] = {}  # grade, family, location, hire_day
        self.reports: dict[str, set[str]] = {}
        self.title_names: dict[tuple[str, int], str] = {}
        self.next_id = 1
        self.heads: dict[str, str] = {}
        self.dept_family: dict[str, str] = {}
        self.removal: dict[int, list[str]] = {}  # day -> terminated rows to drop
        self.rehire: dict[int, list[str]] = {}
        self.n_dept = max(4, cfg.population // 150)
        self._build()

    # --- construction -------------------------------------------------------------------
    def title(self, family: str, grade: int) -> str:
        return self.title_names.get((family, grade), f"{family} L{grade}")

    def _new(self, grade: int, dept: str, mgr: str | None, day: int, family: str | None = None,
             ) -> str:
        i = f"E{self.next_id:06d}"
        self.next_id += 1
        fam = family or self.dept_family[dept]
        self.rows[i] = {"id": i, "status": "active", "manager_id": mgr, "department": dept,
                        "title": self.title(fam, grade), "privileged": privileged(fam, grade),
                        "location": str(self.rng.choice(LOCATIONS)), "tenure_days": max(0, -day),
                        "custom": cost_center(dept)}
        self.latent[i] = {"grade": grade, "family": fam, "hire_day": day}
        self.reports[i] = set()
        if mgr:
            self.reports[mgr].add(i)
        return i

    def _build(self) -> None:
        root = self._new(ROOT_GRADE, "D00", None, -3000, "Executive")
        self.dept_family["D00"] = "Executive"
        for d in range(1, self.n_dept + 1):
            name = f"D{d:02d}"
            self.dept_family[name] = FAMILIES[d % len(FAMILIES)]
            self.heads[name] = self._new(HEAD_GRADE, name, root, -2000)
        grades = sorted((int(g) for g in self.rng.choice(
            [1, 2, 3, 4], size=self.cfg.population - 1 - self.n_dept, p=GRADE_P)), reverse=True)
        for g in grades:
            dept = f"D{int(self.rng.integers(1, self.n_dept + 1)):02d}"
            self._new(g, dept, self.pick_manager(dept, g),
                      -int(self.rng.integers(1, 2500)))

    def pick_manager(self, dept: str, grade: int, avoid: str | None = None) -> str:
        cands = [i for i, r in self.rows.items()
                 if r["status"] == "active" and r["department"] == dept and i != avoid
                 and self.latent[i]["grade"] > grade and self.latent[i]["grade"] >= 3
                 and len(self.reports[i]) < self.cfg.span]
        return str(self.rng.choice(sorted(cands))) if cands else self.heads.get(dept) or next(iter(self.rows))  # D00 has no head: the root

    def managers_by_dept(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for i, r in self.rows.items():
            if r["status"] == "active" and self.latent[i]["grade"] >= 4 and r["department"]:
                out.setdefault(r["department"], []).append(i)
        return {d: sorted(v) for d, v in out.items()}

    # --- mutation helpers (keep latent state consistent) --------------------------------
    def _set(self, i: str, ch: dict[str, Row | None], **f: Any) -> None:
        old = self.rows[i]
        if "manager_id" in f:
            self.reports.get(old["manager_id"] or "", set()).discard(i)
            if f["manager_id"]:
                self.reports[f["manager_id"]].add(i)
        if f.get("department") and "custom" not in f:
            f = {**f, "custom": cost_center(f["department"])}
        self.rows[i] = {**old, **f}
        ch[i] = self.rows[i]

    def _regrade(self, i: str, grade: int, ch: dict[str, Row | None]) -> None:
        lat = self.latent[i]
        lat["grade"] = grade
        self._set(i, ch, title=self.title(lat["family"], grade),
                  privileged=privileged(lat["family"], grade))

    def _active_ids(self) -> list[str]:
        return sorted(i for i, r in self.rows.items() if r["status"] == "active")

    # --- routine daily events -------------------------------------------------------------
    def step(self, day: int) -> dict[str, Row | None]:
        cal, n = calendar(day), self.cfg.population
        ch: dict[str, Row | None] = {}
        scale = 0.1 if cal["off"] else 1.0
        for i in self.rehire.pop(day, []):
            if self.rows[i]["status"] == "terminated":
                g = self.latent[i]["grade"]
                d = self.rows[i]["department"] or "D01"
                self._set(i, ch, status="active", manager_id=self.pick_manager(d, g), tenure_days=0)
                self.latent[i]["hire_day"] = day
        for i in self.removal.pop(day, []):
            if i in self.rows and self.rows[i]["status"] == "terminated":
                self._drop(i, ch)
        k = self.routine.poisson(n * self.cfg.hire_rate * scale * float(cal["hire_season"]) *
                                 (3 if cal["month_start"] else 1))
        for _ in range(int(k)):
            dept = f"D{int(self.routine.integers(1, self.n_dept + 1)):02d}"
            g = int(self.routine.choice([1, 2, 3, 4], p=GRADE_P))
            i = self._new(g, dept, self.pick_manager(dept, g), day)
            ch[i] = self.rows[i]
        k = self.routine.poisson(n * self.cfg.leave_rate * scale * (3 if cal["month_end"] else 1))
        for _ in range(int(k)):
            c = [i for i in self._active_ids() if self.latent[i]["grade"] < HEAD_GRADE]
            if len(c) > n // 2:
                self._leave(str(self.routine.choice(c)), day, ch)
        for _ in range(int(self.routine.poisson(n * self.cfg.move_rate * scale))):
            self._move(day, ch)
        mult = 25 if cal["promo_cycle"] else 1
        for _ in range(int(self.routine.poisson(n * self.cfg.promo_rate * scale * mult))):
            self._promote(ch)
        return ch

    def _drop(self, i: str, ch: dict[str, Row | None]) -> None:
        m = self.rows[i]["manager_id"]
        self.reports.get(m or "", set()).discard(i)
        del self.rows[i], self.latent[i]
        self.reports.pop(i, None)
        ch[i] = None

    def _leave(self, i: str, day: int, ch: dict[str, Row | None]) -> None:
        mgr = self.rows[i]["manager_id"]
        for r in sorted(self.reports[i]):  # reports move up one level, grades stay valid
            self._set(r, ch, manager_id=mgr)
        self._set(i, ch, status="terminated", manager_id=None)
        if self.routine.random() < 0.06:
            self.rehire.setdefault(day + int(self.routine.integers(20, 55)), []).append(i)
        self.removal.setdefault(day + 60, []).append(i)

    def _move(self, day: int, ch: dict[str, Row | None]) -> None:
        c = [i for i in self._active_ids() if self.latent[i]["grade"] <= 3]
        if not c:
            return
        i = str(self.routine.choice(c))
        dept = f"D{int(self.routine.integers(1, self.n_dept + 1)):02d}"
        lat = self.latent[i]
        lat["family"] = self.dept_family[dept]
        self._set(i, ch, department=dept, title=self.title(lat["family"], lat["grade"]),
                  privileged=privileged(lat["family"], lat["grade"]),
                  manager_id=self.pick_manager(dept, lat["grade"]))

    def _apply(self, i: str, f: dict[str, Any], ch: dict[str, Row | None]) -> None:
        lat = self.latent[i]
        p = parse(f.get("title"))
        if p:
            lat["family"], lat["grade"] = p
        if "department" in f:
            lat["family"] = self.dept_family[f["department"]]
        self._set(i, ch, **f)

    def _promote(self, ch: dict[str, Row | None], rng: np.random.Generator | None = None) -> bool:
        rng = rng or self.routine
        c = [i for i in self._active_ids() if self.latent[i]["grade"] < 4]
        if not c:
            return False
        i = str(rng.choice(c))
        g = self.latent[i]["grade"] + 1
        if any(self.latent[r]["grade"] >= g for r in self.reports[i]):
            return False
        eff = faults.regrade(self.rows, rng, [i], self.managers_by_dept(), self.title)
        m = eff.get(i, {}).get("manager_id", self.rows[i]["manager_id"])
        if i not in eff or m is None or self.latent[m]["grade"] <= g:
            return False
        self._apply(i, eff[i], ch)
        return True

    # --- legitimate exceptional changes (applied to truth) --------------------------------
    def legit(self, kind: str, rng: np.random.Generator, day: int,
              ) -> tuple[dict[str, Row | None], list[str]]:
        ch: dict[str, Row | None] = {}
        k = faults.cohort_size(rng, self.cfg.population)
        ids: list[str] = []
        if kind == "reorg":
            eff = faults.cohort_remap(self.rows, rng, k, self.managers_by_dept(),
                                      self.dept_family, self.title)
            for i, f in eff.items():
                self._apply(i, f, ch)
            ids = list(eff)
        elif kind == "title_revision":
            tgt = faults.rename_target(self.rows, rng)
            if tgt:
                self.title_names[tgt] = f"{tgt[0]} L{tgt[1]}-rev{day}"
                eff = faults.rename(self.rows, tgt[0], tgt[1], day)
                for i, f in eff.items():
                    self._apply(i, f, ch)
                ids = list(eff)
        elif kind == "promotion_burst":
            for _ in range(max(3, k // 3)):
                before = set(ch)
                if self._promote(ch, rng):
                    ids += sorted(set(ch) - before) or [list(ch)[-1]]
        elif kind == "relocation":  # the observed location field changes (F11)
            ids = faults._pick(self.rows, rng, faults.active(self.rows), k)
            for i in ids:
                self._set(i, ch, location=str(rng.choice(LOCATIONS)))
        else:  # acquisition: a new department and many new identities
            name = f"D{self.n_dept + 1:02d}"
            self.n_dept += 1
            self.dept_family[name] = "Acquired"
            self.heads[name] = self._new(HEAD_GRADE, name, next(iter(self.rows)), day)
            ch[self.heads[name]] = self.rows[self.heads[name]]
            ids = [self.heads[name]]
            for _ in range(max(5, k)):
                g = int(rng.choice([1, 2, 3, 4], p=GRADE_P))
                i = self._new(g, name, self.pick_manager(name, g), day)
                ch[i] = self.rows[i]
                ids.append(i)
        return ch, ids
