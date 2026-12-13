"""Tests for the naming deliverable generator.

The tests read the committed data files and the committed generated files, so a
stale docs/naming directory fails the suite instead of passing silently.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs" / "naming"

spec = importlib.util.spec_from_file_location("selfcheck", ROOT / "scripts" / "selfcheck.py")
selfcheck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selfcheck)


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


SECTIONS = load(DATA / "sections.json")
BANNED = load(DATA / "banned_terms.json")


def test_banned_terms_minimum_and_fields():
    terms = BANNED["terms"]
    assert len(terms) >= 15
    assert len(terms) == 27
    assert {t["category"] for t in terms} == {
        "hyperbolic", "absolute", "financial_guarantee", "generic"}
    for term in terms:
        for field in ("id", "term", "category", "reason", "example", "fix"):
            assert term[field].strip(), (term["id"], field)


def test_six_sections_three_names_each():
    sections = SECTIONS["sections"]
    assert len(sections) == 6
    for section in sections:
        assert len(section["candidates"]) == 3
        ids = [c["id"] for c in section["candidates"]]
        assert ids == ["%s-A" % section["id"], "%s-B" % section["id"], "%s-C" % section["id"]]


def test_every_candidate_passes_six_checks():
    files, records, summary = selfcheck.build_outputs(DATA)
    assert len(records) == 18
    assert summary["cells"] == 108
    for record in records:
        assert [c["code"] for c in record["checks"]] == [c[0] for c in selfcheck.CHECKS]
        assert record["failed"] == [], (record["id"], record["failed"])
        for cell in record["checks"]:
            assert cell["conclusion"].strip() and cell["basis"].strip()


def test_names_are_unique_and_have_english():
    files, records, summary = selfcheck.build_outputs(DATA)
    names = [r["name_zh"] for r in records]
    slugs = [r["slug"] for r in records]
    assert len(set(names)) == 18
    assert len(set(slugs)) == 18
    for record in records:
        assert 2 <= selfcheck.han_count(record["name_zh"]) <= 6
        assert 1 <= len(record["name_en"].split(" ")) <= 2


def test_generated_files_are_current():
    files, records, summary = selfcheck.build_outputs(DATA)
    for name, blob in files.items():
        committed = DOCS / name
        assert committed.exists(), name
        assert committed.read_bytes() == blob, "%s is stale, rerun scripts/selfcheck.py" % name


def test_check_mode_exits_zero():
    # The child prints Chinese section names; pin its stdio encoding so the
    # capture does not depend on the console codepage (cp936 on Windows).
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "selfcheck.py"), "--check"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "0 stale files" in result.stdout


def test_negative_fixture_fails_each_check():
    files, records, summary = selfcheck.build_outputs(
        DATA, ROOT / "tests" / "fixtures" / "negative-sections.json")
    assert summary["status"] == "FAIL"
    by_id = {r["id"]: r for r in records}
    assert "CH-BAN" in by_id["T1-BAN"]["failed"]
    assert "CH-LEN" in by_id["T1-LEN"]["failed"]
    assert "CH-LEN" in by_id["T1-PIN"]["failed"]
    assert "CH-HOMO" in by_id["T1-HOMO"]["failed"]
    assert "CH-MARK" in by_id["T1-MARK"]["failed"]
    assert "CH-HANDLE" in by_id["T1-HANDLE"]["failed"]
    assert "CH-DUP" in by_id["T1-DUP-A"]["failed"]
    assert "CH-DUP" in by_id["T1-DUP-B"]["failed"]


def test_docs_citing_counts():
    text = (DOCS / "02-banned-terms.md").read_text(encoding="utf-8")
    assert "27 条" in text
    table = (DOCS / "04-selfcheck.md").read_text(encoding="utf-8")
    assert "108 格" in table
    assert table.count("PASS") >= 18
