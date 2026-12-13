#!/usr/bin/env python3
"""Acceptance criteria report for the naming deliverable.

Recomputes every promised number from data/ and docs/naming/, prints one
"key=value expected=value" line per assertion, writes the same report to
reports/names-check.txt and exits 0 only when all assertions hold.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs" / "naming"
DATA = ROOT / "data"
REPORT = ROOT / "reports" / "names-check.txt"

spec = importlib.util.spec_from_file_location("selfcheck", ROOT / "scripts" / "selfcheck.py")
selfcheck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selfcheck)


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def main() -> int:
    banned = load(DATA / "banned_terms.json")
    sections = load(DATA / "sections.json")
    names = load(DOCS / "names.json")
    cells = load(DOCS / "selfcheck.json")
    records = cells["records"]
    summary = cells["summary"]

    lines = []
    failed = 0

    def check(key: str, expected: str, actual: str, note: str = "") -> None:
        nonlocal failed
        ok = expected == actual
        failed += 0 if ok else 1
        lines.append("%-26s expected=%-12s actual=%-12s %s %s" % (
            key, expected, actual, "PASS" if ok else "FAIL", note))

    terms = banned["terms"]
    cats = banned["categories"]
    check("AC1.banned_total", "27", str(len(terms)), ">= 15 required")
    check("AC1.categories", "4", str(len(cats)))
    filled = sum(1 for t in terms if t["reason"].strip() and t["example"].strip() and t["fix"].strip())
    check("AC1.fields_filled_4_of_4", "27", str(filled))
    check("AC1.en_terms_extra", "8", str(len(banned["en_terms"])))

    sec = sections["sections"]
    check("AC2.columns", "6", str(len(sec)))
    check("AC2.names_per_column", "3,3,3,3,3,3", ",".join(str(len(s["candidates"])) for s in sec))
    check("AC2.names_total", "18", str(len(names["columns"]) and sum(len(c["names"]) for c in names["columns"])))

    check("AC3.selfcheck_rows", "18", str(summary["names"]))
    check("AC3.cells", "108", str(summary["cells"]))
    empty = sum(1 for r in records for c in r["checks"] if not c["conclusion"].strip() or not c["basis"].strip())
    check("AC3.empty_cells", "0", str(empty))
    check("AC3.names_passed", "18", str(summary["names_passed"]))

    lens = [selfcheck.han_count(r["name_zh"]) for r in records]
    check("rule.char_len_in_2_6", "True", str(all(2 <= n <= 6 for n in lens)), "min=%d max=%d" % (min(lens), max(lens)))
    en_words = [len(r["name_en"].split(" ")) for r in records]
    check("rule.en_words_max_2", "True", str(all(w <= 2 for w in en_words)))

    zh_terms = [t["term"] for t in terms]
    hits = [r["name_zh"] for r in records if any(t in r["name_zh"] for t in zh_terms)]
    check("rule.banned_hits", "0", str(len(hits)), ",".join(hits))

    dup = {n for n in [r["name_zh"] for r in records] if [r["name_zh"] for r in records].count(n) > 1}
    check("rule.dup_names", "0", str(len(dup)), ",".join(sorted(dup)))

    for f in ["02-banned-terms.md", "banned-words.csv", "03-candidates.md", "names.json",
              "04-selfcheck.md", "selfcheck.csv", "selfcheck.xlsx", "selfcheck.json"]:
        check("file." + f, "present", "present" if (DOCS / f).exists() else "missing")

    print("\n".join(lines))
    print("")
    print("assertions=%d failed=%d result=%s" % (len(lines), failed, "PASS" if failed == 0 else "FAIL"))
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n\nassertions=%d failed=%d result=%s\n" % (
        len(lines), failed, "PASS" if failed == 0 else "FAIL"), encoding="utf-8", newline="\n")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
