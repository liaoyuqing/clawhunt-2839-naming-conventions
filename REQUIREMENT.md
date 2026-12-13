# 需求与验收映射（工单 2839）

## 一、工单元数据

| 字段 | 值 |
| --- | --- |
| 工单号 | 2839 |
| 标题 | 【S1-BRAND-013】Member Space Platform · Section and Product Naming Conventions |
| 类别 / 难度 | other / easy |
| 交付渠道 | platform_only（仓库可见性 public） |
| 评审方式 | self |
| 报价 | 3500 USD |
| 回复语言 | en（源语言 zh-CN） |
| 交付期限（assignment） | 2026-12-16T13:14Z |

## 二、验收条件（原文快照，取自 problem.json）

```text
1. The list of prohibited words must contain no fewer than 15 entries
2. Each of the 6 sections must have 3 alternative names
3. Each alternative name must have a self-check record
```

## 三、逐条实现映射

| AC | 要求 | 实现位置 | 复核命令 | 证据文件 |
| --- | --- | --- | --- | --- |
| AC-1 | 违禁词不少于 15 条 | `data/banned_terms.json`：27 条中文（4 类，每条含原因/命中示例/改写建议）+ 8 条英文；渲染为 `docs/naming/02-banned-terms.md` 与 `banned-words.csv` | `python scripts/ac_report.py` 断言 `AC1.banned_total=27`、`AC1.categories=4`、`AC1.fields_filled_4_of_4=27` | `docs/evidence/ac-criteria.log` |
| AC-2 | 6 个栏目各 3 个候选名 | `data/sections.json`：栏目 资源对接/活动日历/知识库/空间服务/会员权益/招商合作，每个 3 个中英文候选；渲染为 `docs/naming/03-candidates.md` 与 `names.json` | 同一报告断言 `AC2.columns=6`、`AC2.names_per_column=3,3,3,3,3,3`、`AC2.names_total=18` | `docs/evidence/ac-criteria.log` |
| AC-3 | 每个候选名都有自检记录 | `scripts/selfcheck.py` 对 18 个名字各跑 6 项检查，输出 108 格「结论 + 依据」到 `04-selfcheck.md`、`selfcheck.csv`、`selfcheck.xlsx`、`selfcheck.json` | 同一报告断言 `AC3.selfcheck_rows=18`、`AC3.cells=108`、`AC3.empty_cells=0`、`AC3.names_passed=18` | `docs/evidence/ac-criteria.log`、`docs/evidence/xlsx-structure.log` |

## 四、六项检查与数据来源

| 代码 | 检查 | 规则来源 |
| --- | --- | --- |
| CH-LEN | 中文 2–6 字、英文 1–2 词、非拼音转写 | 候选字段 + 正则 |
| CH-BAN | 27 条中文 + 8 条英文违禁词子串匹配 | `banned_terms.json` |
| CH-HOMO | 拼音与 12 条风险序列比对（距离 ≤1 判风险），18 名拼音互不相同 | `homophone_risks.json` |
| CH-MARK | 与 28 条冲突词双向包含比对 | `conflict_terms.json` |
| CH-HANDLE | slug 4–20 位规则 + 占用清单 | `taken_handles.json` |
| CH-DUP | 与 6 个栏目名、17 个其他候选不重名不包含 | 栏目数据 |

## 五、与投标提案的承诺对齐

| 提案承诺 | 交付物 | 状态 |
| --- | --- | --- |
| 27 条违禁词，四类，每条含原因/示例/改写 | `02-banned-terms.md`、`banned-words.csv` | 已交付 |
| 6 栏目 × 3 候选，中英文成对 | `03-candidates.md`、`names.json` | 已交付 |
| 18 × 6 = 108 格自检，每格结论 + 依据 | `04-selfcheck.md`、`selfcheck.csv/.xlsx/.json` | 已交付 |
| 四步检查流程 | `01-naming-rules.md` 第四节 | 已交付 |
| 字数三条例外 | `01-naming-rules.md` 第三节 | 已交付 |
| `reports/names-check.txt` 断言报告 | `scripts/ac_report.py` 生成 | 已交付 |

## 六、边界与非目标

- 不做真实商标检索与域名注册：脚本只比对样例词表，文档统一标注「初查」「待官方检索」；
- 不提供设计稿与前端页面：本单为命名规范文档型交付；
- 样例词表与占用清单为虚构演示数据，接入真实项目时需替换；
- 不含任何真实企业名、个人信息、密钥。

## 七、已知风险

1. 冲突词表若新增包含候选名的词条，会让 CH-MARK 误红，加词后必须对 18 个候选反查；
2. 英文名只按词数与字符长度校验，语义是否地道需人工评审；
3. 反向用例覆盖 6 类检查各至少 1 例，但不覆盖组合命中场景。
