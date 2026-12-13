# 会员空间平台栏目命名交付

为会员空间平台的 6 个栏目各给出 3 个候选名称（共 18 个），并给每个候选名生成
6 项机器可复核的自检记录（18 × 6 = 108 格）。全部数据与文档由脚本从 JSON 生成，
不接受手写 Markdown。

## 快速开始

```bash
python scripts/selfcheck.py          # 生成 docs/naming 下 8 个交付文件
python scripts/selfcheck.py --check  # 只比对不写盘，0 退出码表示文档与数据一致
python scripts/check_negatives.py    # 反向验证：6 类检查各自都能判红
python -m pytest -q                  # 数据断言 + 文档新鲜度 + 反向用例
python scripts/ac_report.py          # 打印并写出验收断言，0 退出码表示全部通过
python scripts/run_evidence.py       # 重跑上面全部命令，把原始输出写进 docs/evidence
```

环境：Python 3.11+，pytest 8.x；生成 xlsx 只用标准库 `zipfile`，不依赖第三方库。

## 仓库结构

```
data/                     机器可读的规则数据（唯一真源）
  banned_terms.json       27 条中文违禁词（4 类）+ 8 条英文违禁词
  sections.json           6 个栏目、18 个候选名（中英文、拼音、风格、理由）
  conflict_terms.json     商标/名称冲突样例词表（双向包含比对）
  homophone_risks.json    12 条谐音风险拼音序列
  taken_handles.json      slug 规则 + 占用样例清单
scripts/
  selfcheck.py            生成器：8 个交付文件 + --check 新鲜度校验
  check_negatives.py      反向控制：确认每类检查确实能失败
  ac_report.py            验收断言，输出 reports/names-check.txt
  run_evidence.py         把真实命令与原始输出写进 docs/evidence
docs/naming/
  01-naming-rules.md      命名规范、四步流程、验收口径
  02-banned-terms.md      违禁词表（含原因、命中示例、改写建议）
  banned-words.csv        违禁词表 CSV 版
  03-candidates.md        6 栏目 × 3 候选名
  names.json              18 个名称的机器可读清单
  04-selfcheck.md         108 格自检记录（结论 + 依据）
  selfcheck.csv / .json / .xlsx   同一份自检记录的三种格式
reports/names-check.txt   验收断言报告
docs/evidence/*.log       每条命令的原始输出与退出码
```

## 验收对照

| 验收项 | 要求 | 实际 |
| --- | --- | --- |
| 违禁词数量 | 不少于 15 条 | 27 条中文 + 8 条英文，分 4 类 |
| 栏目候选名 | 6 个栏目各 3 个 | 18 个，每栏目 3 个 |
| 自检记录 | 每个候选名都有 | 18 × 6 = 108 格，空单元格 0 |

## 设计取舍

- **数据与文档分离**：所有结论从 `data/` 计算，改规则只改 JSON，文档重新生成，
  避免「文档说 27 条、实际数据 25 条」这种对不上账的问题。
- **每个格子带结论词**：不使用 ✔/✘ 纯符号，而是「结论：slug 可用；依据：yinjiantai（10 字符）未在占用样例清单」，
  便于评审逐格追问。
- **反向控制**：只证明「全部通过」不够，`check_negatives.py` 用一份故意写坏的候选表
  证明 6 类检查都会判红，避免检查项退化成永远通过的空壳。
- **商标与域名只做初查**：机器只能比对样例词表与占用清单，正式注册前的官方检索必须人工完成，
  文档中统一标注「初查」，不夸大结论。

## 使用限制

样例词表与占用清单是虚构的演示数据，接入真实项目时需替换为法务检索结果与注册商查询结果；
本仓库不包含任何真实企业名、个人信息或密钥。
