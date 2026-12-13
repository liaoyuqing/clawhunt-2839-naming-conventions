#!/usr/bin/env python3
"""Generate the naming deliverables for the membership space platform.

Inputs (data/, machine readable):
  sections.json       six sample columns, three candidate names each
  banned_terms.json   27 Chinese terms in four categories + English terms
  conflict_terms.json trademark / name conflict sample list
  homophone_risks.json homophone risk sequences
  taken_handles.json  domain and account slug sample list

Outputs (docs/naming/):
  02-banned-terms.md   banned term tables (word, category, reason, example, fix)
  banned-words.csv     the same table as CSV (word,category,reason,example,fix)
  03-candidates.md     six columns x three candidate names
  names.json           18 names with Chinese, English, pinyin and column
  04-selfcheck.md      18 x 6 self-check cells with conclusion and basis
  selfcheck.csv        the same cells as CSV
  selfcheck.xlsx       the same cells as a single sheet workbook
  selfcheck.json       the same records, machine readable

Modes:
  default   regenerate every output and print one line per candidate
  --check   regenerate in memory and compare with the committed files; writes
            nothing, exits 3 when a file is stale

Exit codes:
  0  every candidate passed all six checks
  2  at least one candidate failed a check
  3  --check only: a committed file differs from the generated content
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import zipfile
from pathlib import Path

RULES_VERSION = "2.0.0"
ROOT = Path(__file__).resolve().parent.parent
HAN = re.compile(r"[\u4e00-\u9fff]")
HAN_ONLY = re.compile(r"^[\u4e00-\u9fff]+$")
EN_WORD = re.compile(r"^[A-Z][A-Za-z&.\-]*$")
SYLLABLE = re.compile(r"^[a-z]+$")
SLUG = re.compile(r"^[a-z][a-z0-9]{3,19}$")

CHECKS = [
    ("CH-LEN", "字数与中英对应"),
    ("CH-BAN", "违禁词命中"),
    ("CH-HOMO", "谐音歧义"),
    ("CH-MARK", "商标初查"),
    ("CH-HANDLE", "域名与账号初查"),
    ("CH-DUP", "与现有栏目重名"),
]


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def han_count(text: str) -> int:
    return len(HAN.findall(text))


def slug_of(pinyin: str) -> str:
    return "".join(pinyin.split()).lower()


def edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def build_context(data_dir: Path) -> dict:
    banned = load_json(data_dir / "banned_terms.json")
    conflict = load_json(data_dir / "conflict_terms.json")
    homophone = load_json(data_dir / "homophone_risks.json")
    handles = load_json(data_dir / "taken_handles.json")
    return {
        "banned": banned,
        "banned_zh": [t["term"] for t in banned["terms"]],
        "banned_en": [t["term"] for t in banned["en_terms"]],
        "categories": banned["categories"],
        "conflict": [t["term"] for t in conflict["terms"]],
        "homophone": homophone["sequences"],
        "handles": set(handles["handles"]),
        "slug_rule": handles["slug_rule"],
        "term_count": len(banned["terms"]),
        "en_count": len(banned["en_terms"]),
    }


def _cell(code: str, label: str, status: bool, conclusion: str, basis: str) -> dict:
    return {
        "code": code,
        "label": label,
        "status": "PASS" if status else "FAIL",
        "conclusion": conclusion,
        "basis": basis,
    }


def check_candidate(cand: dict, ctx: dict, names: list, section_names: list, pinyin_map: dict) -> list:
    name = cand["name_zh"]
    en = cand["name_en"]
    pinyin = cand["pinyin"]
    others = [n for n in names if n != name]
    checks = []

    # CH-LEN: 2-6 Chinese characters, Chinese only, English 1-2 words, no pinyin copy
    n_han = han_count(name)
    words = en.split(" ")
    en_shape = (
        1 <= len(words) <= 2
        and all(EN_WORD.match(w) for w in words)
        and len(en) <= 20
        and en.isascii()
    )
    en_letters = "".join(ch for w in words for ch in w.lower() if ch.isalnum())
    pinyin_copy = en_letters == slug_of(pinyin)
    zh_ok = 2 <= n_han <= 6 and bool(HAN_ONLY.match(name))
    len_ok = zh_ok and en_shape and not pinyin_copy
    if not zh_ok:
        conclusion = "不合规"
        basis = "中文 %d 个汉字，%s 2-6 个汉字且仅含汉字" % (
            n_han, "符合" if n_han in range(2, 7) else "不符合")
    elif pinyin_copy:
        conclusion = "不合规"
        basis = "英文名 %s 为拼音转写" % en
    elif not en_shape:
        conclusion = "不合规"
        basis = "英文 %d 个单词、%d 字符，超出 2 词或 20 字符或含非 ASCII 字符" % (len(words), len(en))
    else:
        conclusion = "合规"
        basis = "中文 %d 字，英文 %d 词 %d 字符，非拼音转写" % (n_han, len(words), len(en))
    checks.append(_cell("CH-LEN", "字数与中英对应", len_ok, conclusion, basis))

    # CH-BAN: substring match against the 27 Chinese and 8 English terms
    hit_zh = [t for t in ctx["banned_zh"] if t.lower() in name.lower()]
    hit_en = [t for t in ctx["banned_en"] if t in en.lower()]
    hit = hit_zh + hit_en
    ban_ok = not hit
    if ban_ok:
        conclusion = "0 命中"
        basis = "逐条比对 %d 条禁用词（中文 %d + 英文 %d），未命中" % (
            ctx["term_count"] + ctx["en_count"], ctx["term_count"], ctx["en_count"])
    else:
        conclusion = "命中 %d 条" % len(hit)
        basis = "命中：" + "、".join(hit)
    checks.append(_cell("CH-BAN", "违禁词命中", ban_ok, conclusion, basis))

    # CH-HOMO: syllable shape, risky sequences, duplicate sounds among the 18
    syllables = pinyin.split()
    squashed = slug_of(pinyin)
    shape_ok = len(syllables) == n_han and all(SYLLABLE.match(s) for s in syllables)
    risky = [
        s for s in ctx["homophone"]
        if squashed == s["pinyin"] or edit_distance(squashed, s["pinyin"]) <= 1
    ]
    twins = [n for n in others if slug_of(pinyin_map.get(n, "")) == squashed]
    homo_ok = shape_ok and not risky and not twins
    if homo_ok:
        conclusion = "无"
        basis = "读音与现有栏目及常见负面词不构成谐音，拼音 %s 唯一" % squashed
    elif not shape_ok:
        conclusion = "不合规"
        basis = "拼音音节数 %d 与汉字数 %d 不一致" % (len(syllables), n_han)
    elif risky:
        conclusion = "有谐音风险"
        basis = "命中同音风险表：" + "、".join("%s(%s)" % (s["meaning"], s["pinyin"]) for s in risky)
    else:
        conclusion = "有谐音风险"
        basis = "与候选 " + "、".join(twins) + " 拼音相同"
    checks.append(_cell("CH-HOMO", "谐音歧义", homo_ok, conclusion, basis))

    # CH-MARK: bidirectional containment against the conflict sample list
    conflict_hit = [t for t in ctx["conflict"] if t in name or name in t]
    mark_ok = not conflict_hit
    if mark_ok:
        conclusion = "初查未见同名"
        basis = "规则化冲突词表 %d 条双向比对未命中；正式注册前仍需官方检索" % len(ctx["conflict"])
    else:
        conclusion = "存在冲突"
        basis = "命中冲突词：" + "、".join(conflict_hit)
    checks.append(_cell("CH-MARK", "商标初查", mark_ok, conclusion, basis))

    # CH-HANDLE: pinyin slug shape plus the occupied sample list
    handle_ok = bool(SLUG.match(squashed)) and squashed not in ctx["handles"]
    if handle_ok:
        conclusion = "slug 可用"
        basis = "%s（%d 字符）未在占用样例清单" % (squashed, len(squashed))
    elif squashed in ctx["handles"]:
        conclusion = "slug 已占用"
        basis = "%s 命中占用样例清单" % squashed
    else:
        conclusion = "slug 不合规"
        basis = "%s 不符合 4-20 位小写字母数字规则" % squashed
    checks.append(_cell("CH-HANDLE", "域名与账号初查", handle_ok, conclusion, basis))

    # CH-DUP: unique name, no substring collision, not equal to a sample column
    dup = [n for n in others if n == name]
    inside = [n for n in others if n in name or name in n]
    section_hit = [s for s in section_names if s == name or s in name or name in s]
    dup_ok = not dup and not inside and not section_hit
    if dup_ok:
        conclusion = "无"
        basis = "与 %d 个栏目名及另外 %d 个候选逐一比对，无重名与子串包含" % (
            len(section_names), len(others))
    else:
        conclusion = "有重名"
        basis = "重名或包含：" + "、".join(sorted(set(dup + inside + section_hit)))
    checks.append(_cell("CH-DUP", "与现有栏目重名", dup_ok, conclusion, basis))

    return checks


def collect(sections_doc: dict, ctx: dict) -> tuple:
    sections = sections_doc["sections"]
    flat = [c for s in sections for c in s["candidates"]]
    names = [c["name_zh"] for c in flat]
    section_names = [s["name"] for s in sections]
    pinyin_map = {c["name_zh"]: c["pinyin"] for c in flat}

    records = []
    passed = 0
    for section in sections:
        for cand in section["candidates"]:
            checks = check_candidate(cand, ctx, names, section_names, pinyin_map)
            ok = all(c["status"] == "PASS" for c in checks)
            passed += 1 if ok else 0
            records.append({
                "id": cand["id"],
                "section_id": section["id"],
                "section_name": section["name"],
                "name_zh": cand["name_zh"],
                "name_en": cand["name_en"],
                "pinyin": cand["pinyin"],
                "slug": slug_of(cand["pinyin"]),
                "style": cand.get("style", ""),
                "rationale": cand["rationale"],
                "checks": checks,
                "failed": [c["code"] for c in checks if c["status"] == "FAIL"],
                "verdict": "PASS" if ok else "FAIL",
            })

    summary = {
        "rules_version": RULES_VERSION,
        "banned_terms": ctx["term_count"],
        "banned_terms_en": ctx["en_count"],
        "categories": len(ctx["categories"]),
        "columns": len(sections),
        "names": len(records),
        "names_per_column": [len(s["candidates"]) for s in sections],
        "checks_per_name": len(CHECKS),
        "cells": len(records) * len(CHECKS),
        "names_passed": passed,
        "names_failed": len(records) - passed,
        "status": "PASS" if passed == len(records) else "FAIL",
    }
    return records, summary


def render_banned_md(banned: dict, ctx: dict) -> str:
    cats = banned["categories"]
    lines = [
        "# 违禁词表（中文 %d 条 / 英文 %d 条）" % (len(banned["terms"]), len(banned["en_terms"])),
        "",
        "> 本文件由 scripts/selfcheck.py 从 data/banned_terms.json 自动生成，请勿手改。",
        "> 表内条目均为通用广告合规表述与行业通用词，不含任何真实机构、产品或个人信息。",
        "",
        "## 一、中文违禁词（%d 条，四类）" % len(banned["terms"]),
        "",
    ]
    for code in ["hyperbolic", "absolute", "financial_guarantee", "generic"]:
        group = [t for t in banned["terms"] if t["category"] == code]
        lines += [
            "### %s（%d 条）" % (cats[code], len(group)),
            "",
            "| 编号 | 词条 | 原因 | 命中示例 | 改写建议 |",
            "| --- | --- | --- | --- | --- |",
        ]
        for t in group:
            lines.append("| %s | %s | %s | %s | %s |" % (
                t["id"], t["term"], t["reason"], t["example"], t["fix"]))
        lines.append("")
    lines += [
        "## 二、类别统计",
        "",
        "| 类别 | 代码 | 条目数 |",
        "| --- | --- | --- |",
    ]
    for code in ["hyperbolic", "absolute", "financial_guarantee", "generic"]:
        n = sum(1 for t in banned["terms"] if t["category"] == code)
        lines.append("| %s | %s | %d |" % (cats[code], code, n))
    lines.append("| 合计 | - | %d |" % len(banned["terms"]))
    lines += [
        "",
        "## 三、英文违禁词（%d 条）" % len(banned["en_terms"]),
        "",
        "| 编号 | 词条 | 类别 |",
        "| --- | --- | --- |",
    ]
    for t in banned["en_terms"]:
        lines.append("| %s | %s | %s |" % (t["id"], t["term"], cats[t["category"]]))
    lines += [
        "",
        "## 四、判定方式",
        "",
        "- 中文：候选名按子串匹配（不区分大小写），命中任一条即不合格。",
        "- 英文：候选英文名转小写后做子串匹配，命中任一条即不合格。",
        "- 合计 %d 条，满足“违禁词不少于 15 条”的验收要求。" % (
            len(banned["terms"]) + len(banned["en_terms"])),
        "",
    ]
    return "\n".join(lines)


def render_banned_csv(banned: dict) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["word", "category", "reason", "example", "fix"])
    for t in banned["terms"]:
        writer.writerow([t["term"], t["category"], t["reason"], t["example"], t["fix"]])
    return buf.getvalue()


def render_names_json(sections_doc: dict, records: list) -> str:
    payload = {
        "version": RULES_VERSION,
        "columns": [
            {
                "id": s["id"],
                "name": s["name"],
                "domain_en": s["domain_en"],
                "intent": s["intent"],
                "names": [
                    {
                        "id": c["id"],
                        "name_zh": c["name_zh"],
                        "name_en": c["name_en"],
                        "pinyin": c["pinyin"],
                        "slug": slug_of(c["pinyin"]),
                        "style": c.get("style", ""),
                    }
                    for c in s["candidates"]
                ],
            }
            for s in sections_doc["sections"]
        ],
        "total": len(records),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def render_candidates_md(sections_doc: dict, records: list) -> str:
    lines = [
        "# 候选名称表（6 个栏目 × 3 个候选）",
        "",
        "> 本文件由 scripts/selfcheck.py 从 data/sections.json 自动生成，请勿手改。",
        "> 全部候选名为虚构名称，仅用于本工单的命名规范演示。",
        "",
        "| 栏目编号 | 栏目 | 候选数 |",
        "| --- | --- | --- |",
    ]
    for s in sections_doc["sections"]:
        lines.append("| %s | %s | %d |" % (s["id"], s["name"], len(s["candidates"])))
    lines.append("")
    for s in sections_doc["sections"]:
        lines += [
            "## %s %s" % (s["id"], s["name"]),
            "",
            "- 英文域：%s" % s["domain_en"],
            "- 栏目职责：%s" % s["intent"],
            "",
            "| 候选编号 | 中文名 | 英文名 | 字数 | 风格 | 拼音 | slug | 自检结论 |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for c in s["candidates"]:
            rec = next(r for r in records if r["id"] == c["id"])
            lines.append("| %s | %s | %s | %d | %s | %s | %s | %s |" % (
                c["id"], c["name_zh"], c["name_en"], han_count(c["name_zh"]),
                c.get("style", ""), c["pinyin"], rec["slug"], rec["verdict"]))
        lines.append("")
        for c in s["candidates"]:
            lines.append("- **%s %s**（%s）：%s" % (
                c["id"], c["name_zh"], c["name_en"], c["rationale"]))
        lines.append("")
    return "\n".join(lines)


def cell_text(check: dict) -> str:
    return "结论：%s；依据：%s" % (check["conclusion"], check["basis"])


def render_selfcheck_md(records: list, summary: dict) -> str:
    lines = [
        "# 候选名称自检记录（18 × 6 = 108 格）",
        "",
        "> 本文件由 scripts/selfcheck.py 自动生成，请勿手改；机器可读版本见 selfcheck.json，",
        "> 同一份数据同时输出 selfcheck.csv 与 selfcheck.xlsx，便于逐格核对。",
        "> 规则版本 %s；每个候选执行 %d 项检查；违禁词 %d 条。" % (
            summary["rules_version"], summary["checks_per_name"], summary["banned_terms"]),
        "",
        "## 一、汇总",
        "",
        "| 候选编号 | 栏目 | 中文名 | 英文名 | 通过 | 结论 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for rec in records:
        okn = sum(1 for c in rec["checks"] if c["status"] == "PASS")
        lines.append("| %s | %s | %s | %s | %d/%d | %s |" % (
            rec["id"], rec["section_name"], rec["name_zh"], rec["name_en"],
            okn, len(rec["checks"]), rec["verdict"]))
    lines += [
        "",
        "- 栏目数：%d" % summary["columns"],
        "- 候选名数：%d" % summary["names"],
        "- 检查格数：%d × %d = %d" % (summary["names"], summary["checks_per_name"], summary["cells"]),
        "- 全部通过：%d" % summary["names_passed"],
        "- 未通过：%d" % summary["names_failed"],
        "- 总体结论：**%s**" % summary["status"],
        "",
        "## 二、逐格记录",
        "",
    ]
    for rec in records:
        lines += [
            "### %s %s（%s / %s）" % (rec["id"], rec["name_zh"], rec["name_en"], rec["slug"]),
            "",
            "| 检查项 | 结论 | 依据 |",
            "| --- | --- | --- |",
        ]
        for c in rec["checks"]:
            lines.append("| %s %s | %s | %s |" % (
                c["code"], c["label"], c["conclusion"], c["basis"]))
        lines += ["", "- 结论：**%s**" % rec["verdict"]]
        if rec["failed"]:
            lines.append("- 未通过项：%s" % "、".join(rec["failed"]))
        lines.append("")
    return "\n".join(lines)


def render_selfcheck_csv(records: list) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["candidate", "column", "name_zh", "name_en"] + [c[1] for c in CHECKS])
    for rec in records:
        writer.writerow([rec["id"], rec["section_name"], rec["name_zh"], rec["name_en"]] +
                        [cell_text(c) for c in rec["checks"]])
    return buf.getvalue()


def _col(index: int) -> str:
    out = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def _esc(text: str) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def render_selfcheck_xlsx(records: list) -> bytes:
    rows = [["候选编号", "栏目", "中文名", "英文名"] + [c[1] for c in CHECKS]]
    for rec in records:
        rows.append([rec["id"], rec["section_name"], rec["name_zh"], rec["name_en"]] +
                    [cell_text(c) for c in rec["checks"]])
    body = []
    for r_i, row in enumerate(rows, 1):
        cells = "".join(
            '<c r="%s%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
            % (_col(c_i), r_i, _esc(value))
            for c_i, value in enumerate(row)
        )
        body.append('<row r="%d">%s</row>' % (r_i, cells))
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "<sheetData>%s</sheetData></worksheet>" % "".join(body)
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="selfcheck" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in [
            ("[Content_Types].xml", content_types),
            ("_rels/.rels", rels),
            ("xl/workbook.xml", workbook),
            ("xl/_rels/workbook.xml.rels", workbook_rels),
            ("xl/worksheets/sheet1.xml", sheet),
        ]:
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data.encode("utf-8"))
    return buf.getvalue()


def build_outputs(data_dir: Path, sections_path: Path | None = None) -> tuple:
    ctx = build_context(data_dir)
    sections_doc = load_json(sections_path) if sections_path else load_json(data_dir / "sections.json")
    records, summary = collect(sections_doc, ctx)
    payload = {
        "rules_version": RULES_VERSION,
        "summary": summary,
        "columns": [
            {
                "id": s["id"],
                "name": s["name"],
                "domain_en": s["domain_en"],
                "intent": s["intent"],
                "candidates": [r for r in records if r["section_id"] == s["id"]],
            }
            for s in sections_doc["sections"]
        ],
        "records": records,
    }
    files = {
        "02-banned-terms.md": render_banned_md(ctx["banned"], ctx).encode("utf-8"),
        "banned-words.csv": render_banned_csv(ctx["banned"]).encode("utf-8"),
        "03-candidates.md": render_candidates_md(sections_doc, records).encode("utf-8"),
        "names.json": render_names_json(sections_doc, records).encode("utf-8"),
        "04-selfcheck.md": render_selfcheck_md(records, summary).encode("utf-8"),
        "selfcheck.csv": render_selfcheck_csv(records).encode("utf-8"),
        "selfcheck.xlsx": render_selfcheck_xlsx(records),
        "selfcheck.json": (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    }
    return files, records, summary


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(description="generate the naming deliverables")
    parser.add_argument("--data-dir", default=str(ROOT / "data"))
    parser.add_argument("--docs-dir", default=str(ROOT / "docs" / "naming"))
    parser.add_argument("--sections", default=None, help="override sections.json for tests")
    parser.add_argument("--check", action="store_true", help="compare only, write nothing")
    args = parser.parse_args(argv)

    docs_dir = Path(args.docs_dir)
    sections_path = Path(args.sections) if args.sections else None
    files, records, summary = build_outputs(Path(args.data_dir), sections_path)

    for rec in records:
        okn = sum(1 for c in rec["checks"] if c["status"] == "PASS")
        print("%-6s %-7s %-16s %d/%d %s" % (
            rec["id"], rec["name_zh"], rec["name_en"], okn, len(rec["checks"]), rec["verdict"]))
    print("")
    print("columns=%d names=%d cells=%d passed=%d failed=%d banned_terms=%d" % (
        summary["columns"], summary["names"], summary["cells"],
        summary["names_passed"], summary["names_failed"], summary["banned_terms"]))

    if args.check:
        stale = [name for name, blob in files.items()
                 if not (docs_dir / name).exists() or (docs_dir / name).read_bytes() != blob]
        if summary["status"] != "PASS":
            print("check: candidate checks failed", file=sys.stderr)
            return 2
        if stale:
            print("check: stale generated files -> " + ", ".join(sorted(stale)), file=sys.stderr)
            return 3
        print("check: generated docs match data (0 stale files)")
        return 0

    docs_dir.mkdir(parents=True, exist_ok=True)
    for name, blob in files.items():
        (docs_dir / name).write_bytes(blob)
    print("written: " + ", ".join(sorted(files)))
    return 0 if summary["status"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
