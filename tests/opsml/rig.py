"""Database rig for eligibility and lifecycle tests: tenants with batches in any review state."""
import json
import uuid

from conftest import World, connect
from nullshift.training import eligibility

F = {"n_chg": 3.0}


class Rig:
    def __init__(self, db: str, world: World, delay: str | None = None) -> None:
        self.db, self.world = db, world
        self.t = world.tenant()
        self.d = world.domain(self.t)
        world.champion(self.t)
        if delay:
            world.admin.execute("INSERT INTO training_policy (tenant_id, label_delay) VALUES (%s, %s::interval)",
                                (self.t, delay))
        self.n = 0

    def mk(self, *, state: str = "approved", verdict: str = "approve", reviewer: str = "alan",
           label: str | None = "verified_clean", verifier: str = "vera", method: str = "human_check",
           age: str = "30 days", tenant: uuid.UUID | None = None, day: str | None = None,
           features: dict[str, float] | None = None) -> uuid.UUID:
        t = tenant or self.t
        d = self.d if tenant is None else self.world.domain(t)
        b, digest = self.world.batch(t, d, state=state)
        self.n += 1
        ev = json.dumps({"date": day or f"2025-01-{self.n:02d}", "features": features or F})
        self.world.assessment(t, b, digest, evidence=ev)
        self.world.admin.execute(
            "INSERT INTO decision (tenant_id, batch_id, verdict, reviewer, batch_version,"
            " candidate_digest, decided_at) VALUES (%s,%s,%s,%s,0,%s, now() - %s::interval)",
            (t, b, verdict, reviewer, digest, age))
        if label:
            self.label(b, label, verifier, method, t)
        return b

    def label(self, b: uuid.UUID, status: str, verifier: str = "vera", method: str = "human_check",
              t: uuid.UUID | None = None) -> None:
        self.world.admin.execute(
            "INSERT INTO training_label (tenant_id, batch_id, status, method, verifier)"
            " VALUES (%s,%s,%s,%s,%s)", (t or self.t, b, status, method, verifier))

    def seen(self) -> list[str]:
        with connect("ns_training", self.db) as c:
            return [d for d, _ in eligibility.eligible_rows(c, self.t)]
