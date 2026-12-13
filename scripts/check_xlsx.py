#!/usr/bin/env python3
"""Structural check for docs/naming/selfcheck.xlsx.

The workbook is written with the standard library only, so this script also
opens it with the standard library: unzip, parse the sheet XML and confirm
19 rows (1 header + 18 names) x 10 columns, every check cell non-empty.
Exit 0 when the structure holds, 2 otherwise.
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOOK = ROOT / "docs" / "naming" / "selfcheck.xlsx"
HEADER = ["候选编号", "栏目", "中文名", "英文名", "字数与中英对应", "违禁词命中",
          "谐音歧义", "商标初查", "域名与账号初查", "与现有栏目重名"]


def main() -> int:
    if not BOOK.exists():
        print("missing: %s" % BOOK)
        return 2
    with zipfile.ZipFile(BOOK) as zf:
        bad = zf.testzip()
        names = sorted(zf.namelist())
        sheet = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
    rows = re.findall(r"<row r=\"(\d+)\">(.*?)</row>", sheet, re.S)
    cells = [re.findall(r"<t xml:space=\"preserve\">(.*?)</t>", body, re.S) for _, body in rows]
    header = cells[0] if cells else []
    widths = {len(row) for row in cells}
    empty = sum(1 for row in cells[1:] for value in row if not value.strip())
    problems = []
    if bad is not None:
        problems.append("corrupt entry: %s" % bad)
    if "xl/workbook.xml" not in names:
        problems.append("workbook part missing")
    problems += [] if len(rows) == 19 else ["row count %d != 19" % len(rows)]
    problems += [] if widths == {10} else ["row widths %s != 10" % sorted(widths)]
    problems += [] if header == HEADER else ["header mismatch: %s" % header]
    problems += [] if empty == 0 else ["empty cells: %d" % empty]
    print("file=%s size=%d" % (BOOK.name, BOOK.stat().st_size))
    print("parts=%s" % ",".join(names))
    print("rows=%d columns=%d header_ok=%s empty_cells=%d" % (
        len(rows), max(widths) if widths else 0, header == HEADER, empty))
    print("result=%s" % ("PASS" if not problems else "FAIL"))
    for problem in problems:
        print("problem: " + problem)
    return 0 if not problems else 2


if __name__ == "__main__":
    sys.exit(main())
