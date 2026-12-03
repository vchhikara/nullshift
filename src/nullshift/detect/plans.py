"""Plan evidence (ML-09). A plan record holds only a digest and a size, so the detector tries a
fixed set of candidate groupings of today's changed ids and checks which one hashes to the digest.
Measured hit rate on dev days 0-574: 14 of 24 plans (see docs/evidence/detect/)."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from nullshift.detect.features import digest
from nullshift.twin.feed import ObservedDay


def candidates(od: ObservedDay, prev: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    ch = od.changes
    out: dict[str, list[str]] = {"all": list(ch),
                                 "added": [i for i, r in ch.items() if r and i not in prev]}
    g: dict[tuple[Any, ...], list[str]] = defaultdict(list)
    for i, r in ch.items():
        o = prev.get(i)
        if r is None or o is None:
            continue
        fs = tuple(sorted(k for k in r if r[k] != o[k]))
        for key in (("fs", fs), ("newdept", r["department"], fs), ("olddept", o["department"], fs),
                    ("newmgr", r["manager_id"], fs), ("oldmgr", o["manager_id"], fs),
                    ("newtitle", r["title"], fs), ("oldtitle", o["title"], fs),
                    ("olddept_only", o["department"]), ("newdept_only", r["department"]),
                    ("newtitle_only", r["title"])):
            g[key].append(i)
    out.update({"|".join(map(str, k)): v for k, v in g.items()})
    return out


def explained(od: ObservedDay, prev: dict[str, dict[str, Any]]) -> set[str]:
    """Ids covered by a plan whose digest matches a candidate group. Empty when nothing matches."""
    if not od.plans:
        return set()
    want = {p["scope_digest"] for p in od.plans}
    ids: set[str] = set()
    for v in candidates(od, prev).values():
        if v and digest(v) in want:
            ids |= set(v)
    return ids
