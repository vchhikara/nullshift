"""HTTP client for the HR source contract (ING-01, ING-02, ING-06).

It follows signed cursors for one pinned generation. It proves completeness from the source's
own manifest: part count, row count and one digest per part. Anything else raises and nothing
seals. Limits apply while streaming, before parsing.
"""
from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from nullshift.artifacts import sha256_hex

from .errors import (
    ConflictingPart,
    IncompleteSource,
    InconsistentManifest,
    Oversize,
    ScopeMismatch,
    SourceUnavailable,
    WrongGeneration,
)


@dataclass(frozen=True)
class Limits:
    max_parts: int = 10_000
    max_rows: int = 2_000_000
    max_part_bytes: int = 8 * 1024 * 1024
    max_info_bytes: int = 64 * 1024 * 1024
    retries: int = 3
    timeout_s: float = 5.0


@dataclass
class Fetched:
    info: dict[str, Any]
    parts: dict[int, bytes] = field(default_factory=dict)  # raw bytes exactly as received
    plans: list[dict[str, Any]] = field(default_factory=list)  # plan records for the as-of date, see `fetch_plans`

    def rows_of(self, seq: int) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = json.loads(self.parts[seq])["rows"]
        return rows


class HrClient:
    def __init__(self, base_url: str, token: str, source_id: str, domain: str,
                 limits: Limits = Limits(), transport: httpx.BaseTransport | None = None) -> None:
        self.source_id, self.domain, self.limits = source_id, domain, limits
        self.http = httpx.Client(base_url=base_url, headers={"Authorization": f"Bearer {token}"},
                                 timeout=limits.timeout_s, transport=transport)

    def close(self) -> None:
        self.http.close()

    def _send(self, method: str, url: str, **kw: Any) -> httpx.Response:
        last: Exception | None = None
        for attempt in range(self.limits.retries + 1):
            try:
                resp = self.http.request(method, url, **kw)
                if resp.status_code >= 500:
                    last = SourceUnavailable(f"{resp.status_code} from source")
                elif resp.status_code >= 400:
                    raise SourceUnavailable(f"{resp.status_code} from source")  # not retried
                else:
                    return resp
            except httpx.TransportError as e:
                last = SourceUnavailable(f"transport error: {type(e).__name__}")
            if attempt < self.limits.retries:
                time.sleep(min(0.05 * 2 ** attempt, 0.5) * (0.5 + random.random()))
        assert last is not None
        raise last

    def fetch(self, kind: str, generation: int | None = None,
              from_generation: int | None = None) -> Fetched:
        lim = self.limits
        if kind == "snapshot":
            body: dict[str, Any] = {} if generation is None else {"generation": generation}
            resp = self._send("POST", "/v1/snapshots", json=body)
        else:
            assert from_generation is not None
            body = {"from_generation": from_generation}
            if generation is not None:
                body["to_generation"] = generation
            resp = self._send("POST", "/v1/deltas", json=body)
        if len(resp.content) > lim.max_info_bytes:
            raise Oversize("manifest response too large")
        info = resp.json()
        self._check_info(info, kind, generation)
        parts_n, gen = info["parts"], info["generation"]
        got: dict[int, bytes] = {}
        cursor: str | None = info["first_cursor"]
        budget = 2 * parts_n + 5  # a looping source cannot hold us forever
        while cursor and budget > 0:
            budget -= 1
            resp = self._page(cursor)
            raw = resp.content
            part = self._check_part(raw, info, gen)
            if part in got:
                if got[part] != raw:
                    raise ConflictingPart(f"part {part} arrived twice with different bytes")
            else:
                if sha256_hex(raw) != info["part_digests"][part]:
                    raise InconsistentManifest(f"part {part} does not match its manifest digest")
                got[part] = raw
            cursor = resp.headers.get("X-Next-Cursor") or None
        if cursor:
            raise IncompleteSource("source kept paging past the declared part count")
        missing = sorted(set(range(parts_n)) - set(got))
        if missing:
            raise IncompleteSource(f"missing parts {missing[:5]}")
        rows = sum(len(json.loads(got[i])["rows"]) for i in got)
        if rows != info["rows"]:
            raise InconsistentManifest(f"manifest says {info['rows']} rows, received {rows}")
        return Fetched(info=info, parts=dict(sorted(got.items())))

    def fetch_plans(self, date: str) -> list[dict[str, Any]]:
        """Authorized plan records (plan_id, scope_digest, size) for one date, sorted by plan_id.
        Same credential and retries as the data calls. A reply of another shape raises."""
        doc = self._send("GET", "/v1/plans", params={"date": date}).json()
        try:
            if doc["source_id"] != self.source_id or doc["date"] != date:
                raise ScopeMismatch("plan reply is for another source or date")
            plans = [{"plan_id": str(x["plan_id"]), "scope_digest": str(x["scope_digest"]), "size": int(x["size"])}
                     for x in doc["plans"]]
        except (KeyError, TypeError, ValueError):
            raise InconsistentManifest("plan reply is not of the expected shape") from None
        return sorted(plans, key=lambda x: x["plan_id"])

    def _page(self, cursor: str) -> httpx.Response:
        lim = self.limits
        last: Exception = SourceUnavailable("no attempt")
        for attempt in range(lim.retries + 1):
            try:
                with self.http.stream("GET", "/v1/pages", params={"cursor": cursor}) as r:
                    if 400 <= r.status_code < 500:
                        raise SourceUnavailable(f"{r.status_code} from source")
                    if r.status_code >= 500:
                        last = SourceUnavailable(f"{r.status_code} from source")
                    else:
                        buf = bytearray()
                        for chunk in r.iter_raw():  # raw: a compressed bomb is cut by size
                            buf += chunk
                            if len(buf) > lim.max_part_bytes:
                                raise Oversize("part exceeds the byte limit")
                        if r.headers.get("content-encoding"):
                            raise Oversize("compressed parts are not accepted")
                        return httpx.Response(200, content=bytes(buf), headers=r.headers)
            except httpx.TransportError as e:
                last = SourceUnavailable(f"transport error: {type(e).__name__}")
            if attempt < lim.retries:
                time.sleep(min(0.05 * 2 ** attempt, 0.5) * (0.5 + random.random()))
        raise last

    def _check_info(self, info: dict[str, Any], kind: str, want_gen: int | None) -> None:
        lim = self.limits
        if info.get("source_id") != self.source_id or info.get("domain") != self.domain:
            raise ScopeMismatch("source or domain differs from the configured scope")
        if info.get("kind") != kind:
            raise ScopeMismatch("kind differs from the request")
        if info.get("complete") is not True:
            raise IncompleteSource("source did not declare the set complete")
        if want_gen is not None and info["generation"] != want_gen:
            raise WrongGeneration("source answered for another generation")
        if info.get("schema_version") != 1:
            raise InconsistentManifest("unsupported schema version")
        if not (isinstance(info["parts"], int) and 1 <= info["parts"] <= lim.max_parts):
            raise Oversize("part count outside limits")
        if not (isinstance(info["rows"], int) and 0 <= info["rows"] <= lim.max_rows):
            raise Oversize("row count outside limits")
        if len(info["part_digests"]) != info["parts"]:
            raise InconsistentManifest("digest list length differs from part count")

    def _check_part(self, raw: bytes, info: dict[str, Any], gen: int) -> int:
        try:
            doc = json.loads(raw)
            part, pgen, sid = doc["part"], doc["generation"], doc["snapshot_id"]
            doc["rows"]
        except (ValueError, KeyError, TypeError):
            raise InconsistentManifest("part is not valid JSON of the expected shape") from None
        if pgen != gen or sid != info["snapshot_id"]:
            raise WrongGeneration(f"part {part} belongs to generation {pgen}, pinned {gen}")
        if not (isinstance(part, int) and 0 <= part < info["parts"]):
            raise InconsistentManifest(f"part index {part} outside 0..{info['parts'] - 1}")
        return part
