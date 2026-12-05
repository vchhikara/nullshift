"""First model of a new tenant from a warm-up replay (E2, ADR-0015 rule 4).

Operator command: `uv run python -m nullshift.training.first_model --tenant T --history DIR --db DB`.
DIR holds one canonical NDJSON snapshot per day, named `YYYY-MM-DD.ndjson`. The operator asserts that
this history is clean. The command replays the days through the same extractor the live path uses,
fits and registers the first model, makes it champion and saves the warm-up scoring state. After
that a `sealed` batch of the tenant can be held and assessed. It refuses a tenant that has a
champion, a domain that has saved state, or a history with fewer than 60 distinct training days.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg

from nullshift.artifacts.store import ArtifactStore, FileArtifactStore
from nullshift.control.release import Refused, tenant_tx
from nullshift.detect import bank
from nullshift.ingest.canon import parse_ndjson
from nullshift.review import state as sv
from nullshift.training import artifact, registry
from nullshift.twin.feed import ObservedDay

Rows = dict[str, dict[str, Any]]
MIN_CAL = 30  # calibration days needed for a threshold


def replay(days: list[tuple[str, Rows]]) -> tuple[artifact.Rows, sv.State]:
    """Feature rows for days 1.. (day 0 is the baseline) and the state after the last day."""
    ex = sv.extractor(None, {}, days[0][0])
    out: artifact.Rows = []
    prev: Rows = {}
    for n, (iso, rows) in enumerate(days):
        changes: dict[str, dict[str, Any] | None] = {i: r for i, r in rows.items() if prev.get(i) != r}
        changes.update({i: None for i in prev if i not in rows})
        f = ex.step(ObservedDay(n, iso, "train", rows, changes))
        if n > 0:
            out.append((iso, f))
        prev = rows
    return out, sv.State(ex.trans, ex.seen, ex.prev_orphans, ex.prev_cycles)


class Logins:
    """The three runtime logins the steps need. Each keeps its own database rights."""

    def __init__(self, training: psycopg.Connection[Any], release: psycopg.Connection[Any],
                 assessment: psycopg.Connection[Any]) -> None:
        self.training, self.release, self.assessment = training, release, assessment


def make_first_model(lg: Logins, store: ArtifactStore, tenant: UUID, domain: UUID,
                     days: list[tuple[str, Rows]], actor: str, cal_days: int | None = None,
                     seed: int = 0) -> UUID:
    if len({iso for iso, _ in days}) != len(days):
        raise Refused("the history has a repeated day")
    rows, state = replay(days)
    k = min(80, len(rows) // 3) if cal_days is None else cal_days
    train, cal = rows[:len(rows) - k], rows[len(rows) - k:]
    if len(train) < bank.MIN_HISTORY or len(cal) < MIN_CAL:
        raise Refused(f"need {bank.MIN_HISTORY} training days and {MIN_CAL} calibration days, "
                      f"got {len(train)} and {len(cal)}")
    try:
        registry.champion(lg.release, tenant)
    except Refused:
        pass
    else:
        raise Refused("the tenant already has a champion model")
    if sv.latest(lg.assessment, store, tenant, domain)[1] is not None:
        raise Refused("the domain already has saved scoring state")
    model = registry.register(lg.training, tenant, store,
                              artifact.build(train, cal, seed, shape="live"), "first-model")
    with tenant_tx(lg.release, tenant) as cur:
        cur.execute("SELECT ns_model_bootstrap(%s, %s)", (model, actor))
    sv.save(lg.assessment, store, tenant, domain, None, state, None)
    return model


def read_history(d: Path) -> list[tuple[str, Rows]]:
    return [(f.name.removesuffix(".ndjson"), parse_ndjson(f.read_bytes())) for f in sorted(d.glob("*.ndjson"))]


def main(argv: list[str], lg: Logins | None = None, store: ArtifactStore | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tenant", required=True)
    ap.add_argument("--domain", help="the domain id, needed only when the tenant has more than one")
    ap.add_argument("--history", required=True, type=Path)
    ap.add_argument("--actor", required=True, help="the name of the person who approves this first model")
    ap.add_argument("--db", default=os.environ.get("NS_REVIEW_DB", "nullshift_dev"))
    a = ap.parse_args(argv)
    tenant = UUID(a.tenant)
    if lg is None:
        from nullshift import config
        cfg = config.load()

        def login(role: str) -> psycopg.Connection[Any]:
            return psycopg.connect(f"host={cfg.pg_host} port={cfg.pg_port} dbname={a.db} user={role}"
                                   f" password={(cfg.secrets_dir / role).read_text().strip()}")
        lg = Logins(login("ns_training"), login("ns_release"), login("ns_assessment"))
    store = store or FileArtifactStore(Path(os.environ.get("NS_ARTIFACTS", Path(__file__).resolve().parents[3] / "var" / "artifacts")))
    with tenant_tx(lg.assessment, tenant) as cur:
        cur.execute("SELECT id FROM identity_domain ORDER BY id")
        ids = [r["id"] for r in cur.fetchall()]
    domain = UUID(a.domain) if a.domain else (ids[0] if len(ids) == 1 else None)
    if domain is None or domain not in ids:
        print("refuse: give --domain (one of the tenant's domains)", file=sys.stderr)
        return 2
    try:
        m = make_first_model(lg, store, tenant, domain, read_history(a.history), a.actor)
    except (Refused, psycopg.Error) as e:
        print(f"refuse: {e}", file=sys.stderr)
        return 2
    print(json.dumps({"model": str(m), "domain": str(domain)}))
    return 0


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("refuse: do not run as root")
    sys.exit(main(sys.argv[1:]))
