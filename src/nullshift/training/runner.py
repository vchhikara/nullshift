"""Isolated training (OPSML-04). `launch` starts a child process with a memory limit and a
timeout. The child holds only the training login. A failed, killed or timed-out run changes
nothing for the champion: the pointer is out of the training login's reach.

Spec (JSON on stdin): tenant, domain (optional for a one-domain tenant), store_root, anchor_digest, dsn, seed, max_fraction, proposer.
"""
from __future__ import annotations

import json
import resource
import subprocess
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg

from nullshift.artifacts.store import FileArtifactStore
from nullshift.training import artifact, eligibility, registry


def train(spec: dict[str, Any]) -> dict[str, Any]:
    tenant = UUID(spec["tenant"])
    domain = UUID(spec["domain"]) if spec.get("domain") else None
    store = FileArtifactStore(Path(spec["store_root"]))
    anchor = artifact.load(store.get(tenant, spec["anchor_digest"]), spec["anchor_digest"])
    with psycopg.connect(spec["dsn"]) as conn:
        limit = eligibility.cap(conn, tenant)  # the database policy. The spec may lower it, never raise it
        wanted = spec.get("max_fraction")
        train_rows, cal_rows = eligibility.adapt(
            anchor.train[:anchor.anchor_n], anchor.cal_rows[:anchor.anchor_cal_n],
            eligibility.eligible_rows(conn, tenant, domain), eligibility.effective_fraction(limit, None if wanted is None else float(wanted)))
        if len(train_rows) == anchor.anchor_n and len(cal_rows) == anchor.anchor_cal_n:
            raise SystemExit("no new eligible days: nothing to train")
        data = artifact.build(train_rows, cal_rows, int(spec["seed"]), anchor.anchor_n,
                              anchor.anchor_cal_n)
        model = registry.register(conn, tenant, store, data, spec["proposer"],
                                  domain)
    return {"model": str(model), "rows": len(train_rows), "new_rows": len(train_rows) - anchor.anchor_n,
            "new_cal_rows": len(cal_rows) - anchor.anchor_cal_n}


def launch(spec: dict[str, Any], mem_bytes: int, timeout: float) -> dict[str, Any]:
    """Run `train` in a child. Raises RuntimeError on nonzero exit or timeout."""
    def limit() -> None:
        resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))

    try:
        r = subprocess.run([sys.executable, "-I", "-m", "nullshift.training.runner"],
                           input=json.dumps(spec), capture_output=True, text=True, timeout=timeout,
                           preexec_fn=limit, check=False)
    except subprocess.TimeoutExpired as e:
        raise RuntimeError("training timed out") from e
    if r.returncode != 0:
        raise RuntimeError(f"training failed (exit {r.returncode}): {r.stderr[-300:]}")
    return json.loads(r.stdout)  # type: ignore[no-any-return]


if __name__ == "__main__":
    print(json.dumps(train(json.loads(sys.stdin.read()))))
