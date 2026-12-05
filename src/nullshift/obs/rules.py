"""Read deploy/alerts.yml without a YAML library. It accepts only the shape that file uses:
groups -> rules with alert, expr, for, annotations.runbook. Any other shape raises ValueError."""
from __future__ import annotations

import re
from pathlib import Path

_RULE = re.compile(r"      - alert: (\w+)\n        expr: (.+)\n        for: (\d+[smh])\n"
                   r"        annotations:\n          runbook: (\S+)\n")
_TOP = re.compile(r"^groups:\n  - name: \w+\n    rules:\n", re.MULTILINE)


def load_rules(path: Path) -> list[dict[str, str]]:
    body = "".join(ln for ln in path.read_text().splitlines(keepends=True) if not ln.startswith("#"))
    head = _TOP.match(body)
    if not head:
        raise ValueError("alerts file: expected 'groups:' with one group and 'rules:'")
    rest = body[head.end():]
    out: list[dict[str, str]] = []
    pos = 0
    while pos < len(rest):
        m = _RULE.match(rest, pos)
        if not m:
            raise ValueError(f"alerts file: unexpected text at: {rest[pos:pos + 60]!r}")
        out.append({"alert": m[1], "expr": m[2], "for": m[3], "runbook": m[4]})
        pos = m.end()
    if len({r["alert"] for r in out}) != len(out):
        raise ValueError("alerts file: duplicate alert name")
    return out
