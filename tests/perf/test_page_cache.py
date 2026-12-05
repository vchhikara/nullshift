"""G1: the gateway page cache returns the same lines as a plain split, loads once, and stays inside its budget."""
import uuid
from pathlib import Path

import pytest

from nullshift.artifacts import ArtifactError, FileArtifactStore
from nullshift.gateway.pages import PageCache

T = uuid.uuid4()
ROWS = [f'{{"id":"E{i:05d}","note":"a b"}}' for i in range(10)]
BODY = ("\n".join(ROWS) + "\n").encode()


def test_pages_equal_a_plain_split_and_load_once(tmp_path: Path) -> None:
    s = FileArtifactStore(tmp_path)
    d = s.put(T, BODY)
    c = PageCache()
    got: list[str] = []
    for start in range(0, 10, 3):
        part, total = c.page(s, T, d, start, 3)
        got += part
        assert total == 10
    assert got == [x.decode() for x in BODY.split(b"\n")[:-1]]  # same as the code before the cache
    assert (c.loads, c.hits) == (1, 3) and c.page(s, T, d, 10, 3) == ([], 10)


def test_budget_evicts_and_a_big_artifact_is_not_kept(tmp_path: Path) -> None:
    s = FileArtifactStore(tmp_path)
    a, b = s.put(T, BODY), s.put(T, BODY + b"x\n")
    c = PageCache(max_bytes=len(BODY) + 8 * 12 + 4)  # room for one entry (bytes plus offsets), not two
    c.page(s, T, a, 0, 1)
    c.page(s, T, b, 0, 1)
    c.page(s, T, a, 0, 1)
    assert c.loads == 3 and len(c._d) == 1
    off = PageCache(max_bytes=0)
    off.page(s, T, a, 0, 1)
    off.page(s, T, a, 0, 1)
    assert off.loads == 2 and not off._d


def test_tampered_file_is_refused_on_load_and_never_cached(tmp_path: Path) -> None:
    s = FileArtifactStore(tmp_path)
    d = s.put(T, BODY)
    p = tmp_path / str(T) / d[:2] / d
    p.chmod(0o644)
    p.write_bytes(BODY.replace(b"E00001", b"E99999"))
    c = PageCache()
    with pytest.raises(ArtifactError):
        c.page(s, T, d, 0, 1)
    assert not c._d


def test_gateway_reader_peak_rss_stays_under_the_documented_limit():
    """G1: a full cached scan in a fresh gateway-like process. The 1M run (docs/evidence/perf) peaks at 120 MiB.
    This test scans 200,000 lines and allows 1 GiB, the documented limit for the 1M run."""
    import subprocess
    import sys
    from pathlib import Path

    script = Path(__file__).parents[2] / "benchmarks" / "gateway_pages.py"
    r = subprocess.run([sys.executable, str(script), "200000", "--uncached-pages", "5", "--limit-mib", "1024"],
                       capture_output=True, text=True, timeout=300, check=False)
    assert r.returncode == 0, r.stdout + r.stderr
