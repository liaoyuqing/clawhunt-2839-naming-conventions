#!/usr/bin/env python3
"""Negative control: prove each of the six checks can actually fail.

Runs the generator against tests/fixtures/negative-sections.json, which holds
one deliberately bad candidate per check, and prints the observed failure of
each. Exit code 0 only when every expected check fired, 2 otherwise.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("selfcheck", ROOT / "scripts" / "selfcheck.py")
selfcheck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selfcheck)

EXPECTED = [
    ("T1-BAN", "CH-BAN", "第一厅 → 命中违禁词 第一"),
    ("T1-LEN", "CH-LEN", "超长候选名称示例 → 8 字超出 2-6"),
    ("T1-PIN", "CH-LEN", "盘场/Panchang → 英文名为拼音转写"),
    ("T1-HOMO", "CH-HOMO", "维依 → 拼音 weiyi 命中唯一"),
    ("T1-MARK", "CH-MARK", "会务通 → 命中冲突词表"),
    ("T1-HANDLE", "CH-HANDLE", "会员 → slug huiyuan 已占用"),
    ("T1-DUP-A", "CH-DUP", "问库 → 与 问库台 子串包含"),
    ("T1-DUP-B", "CH-DUP", "问库台 → 与 问库 子串包含"),
]


def main() -> int:
    _, records, summary = selfcheck.build_outputs(
        ROOT / "data", ROOT / "tests" / "fixtures" / "negative-sections.json")
    by_id = {r["id"]: r for r in records}
    failures = 0
    print("negative fixture: names=%d status=%s" % (summary["names"], summary["status"]))
    for name, code, note in EXPECTED:
        rec = by_id[name]
        ok = code in rec["failed"]
        failures += 0 if ok else 1
        cell = next(c for c in rec["checks"] if c["code"] == code)
        print("%-11s expected=%-9s observed=%s  %s  [%s]" % (
            name, code, "FAIL" if ok else "PASS", note, cell["conclusion"]))
    print("")
    print("expected_failures=%d caught=%d missed=%d" % (len(EXPECTED), len(EXPECTED) - failures, failures))
    return 0 if failures == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
