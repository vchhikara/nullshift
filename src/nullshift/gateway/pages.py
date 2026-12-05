"""G1: page cache for the pull gateway.

Without it every page request reads the whole canonical artifact, checks its digest and splits it into lines,
so a pull of N lines in pages costs N / page_rows full reads. The cache keeps the verified bytes and the line
start offsets of a few artifacts. The key holds the digest, so the content can never change under a key. Bytes
enter the cache only through `store.get`, which checks the digest. Authorization is not cached: the caller
checks the cursor and the reader lease on every request before it asks for a page."""
from __future__ import annotations

import threading
from array import array
from collections import OrderedDict
from uuid import UUID

from nullshift.artifacts import ArtifactStore

Entry = tuple[bytes, "array[int]"]


def _offsets(body: bytes) -> array[int]:
    out = array("Q", [0])
    find, pos = body.find, 0
    while (pos := find(b"\n", pos)) != -1:
        pos += 1
        out.append(pos)
    return out  # n + 1 entries for n newline-terminated lines


class PageCache:
    def __init__(self, max_bytes: int = 256 * 1024 * 1024) -> None:
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._d: OrderedDict[tuple[UUID, str], Entry] = OrderedDict()
        self._size = 0
        self.hits = self.loads = 0

    def _entry(self, store: ArtifactStore, tenant: UUID, digest: str) -> Entry:
        key = (tenant, digest)
        with self._lock:
            if key in self._d:
                self._d.move_to_end(key)
                self.hits += 1
                return self._d[key]
        body = store.get(tenant, digest)  # verifies the digest on these bytes
        ent: Entry = (body, _offsets(body))
        cost = len(body) + 8 * len(ent[1])
        with self._lock:
            self.loads += 1
            if cost <= self.max_bytes:
                self._d[key] = ent
                self._size += cost
                while self._size > self.max_bytes:  # drop the least recently used
                    _, (b, o) = self._d.popitem(last=False)
                    self._size -= len(b) + 8 * len(o)
        return ent

    def page(self, store: ArtifactStore, tenant: UUID, digest: str, start: int, count: int) -> tuple[list[str], int]:
        """Return (lines start..start+count, total number of lines). A line has no trailing newline."""
        body, off = self._entry(store, tenant, digest)
        total = len(off) - 1
        end = min(total, start + count)
        return [body[off[i]:off[i + 1] - 1].decode() for i in range(start, end)], total
