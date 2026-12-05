"""E11: a label that changes after a promotion puts the champion in doubt.

A day was labelled clean, the champion trained on it, and then a person withdrew the label
(verified fault or unverified) after the model was built. That covers the time up to the promotion,
the time after it, and a rollback to an older model. The champion may have learned a fault as normal.
`flag_champion` records one flag per such batch (table `champion_flag`, append-only) and returns the
open flags. A flag is open while the pointer still names that champion at that generation, so a new
promotion or a rollback closes it. The action is a person's: refit (propose a new model) or roll back.
Nothing here moves the pointer. `needs_action` is the alert-ready value.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

import psycopg

from nullshift.artifacts import ArtifactStore
from nullshift.control.release import tenant_tx
from nullshift.training import registry

WITHDRAWN = """
SELECT b.id AS batch_id, a.evidence ->> 'date' AS day, l.status
FROM batch b
JOIN LATERAL (SELECT status, verified_at FROM training_label WHERE batch_id = b.id
              ORDER BY id DESC LIMIT 1) l ON true
JOIN decision d ON d.batch_id = b.id AND d.verdict = 'approve'
JOIN assessment a ON a.id = d.assessment_id
WHERE b.domain_id = %s AND l.status <> 'verified_clean' AND l.verified_at > %s  -- withdrawn after the model was built
  AND EXISTS (SELECT 1 FROM training_label o WHERE o.batch_id = b.id AND o.status = 'verified_clean')
"""


def open_flags(conn: psycopg.Connection[Any], tenant: UUID, domain: UUID) -> list[dict[str, Any]]:
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT f.batch_id, f.day, f.new_status, f.action, f.champion_id, f.generation"
                    " FROM champion_flag f JOIN model_pointer p ON p.domain_id = f.domain_id"
                    " AND p.champion_id = f.champion_id AND p.generation = f.generation"
                    " WHERE f.domain_id = %s ORDER BY f.id", (domain,))
        return list(cur.fetchall())


def flag_champion(conn: psycopg.Connection[Any], store: ArtifactStore, tenant: UUID,
                  domain: UUID) -> list[dict[str, Any]]:
    """Record new flags for the current champion of `domain`. Return every open flag."""
    champ, gen = registry.champion(conn, tenant, domain)
    with tenant_tx(conn, tenant) as cur:
        cur.execute("SELECT created_at FROM model_artifact WHERE id = %s", (champ,))
        since = cur.fetchone()["created_at"]  # type: ignore[index]
        cur.execute(WITHDRAWN, (domain, since))
        withdrawn = cur.fetchall()
    if withdrawn:
        m = registry.load_model(conn, tenant, store, champ)
        used = {iso for iso, _ in m.train} | {iso for iso, _ in m.cal_rows}
        with tenant_tx(conn, tenant) as cur:
            for w in withdrawn:
                if w["day"] in used:
                    cur.execute("INSERT INTO champion_flag (tenant_id, domain_id, champion_id, generation,"
                                " batch_id, day, new_status) VALUES (%s,%s,%s,%s,%s,%s,%s)"
                                " ON CONFLICT DO NOTHING",
                                (tenant, domain, champ, gen, w["batch_id"], w["day"], w["status"]))
    return open_flags(conn, tenant, domain)


def needs_action(flags: list[dict[str, Any]]) -> bool:
    return bool(flags)
