# 郑州大学分站赛 第二期 · 科研绘图与学术 PPT · 九题 Skill 套件

本仓库是 **郑州大学分站赛第二期（科研绘图与学术 PPT）** 九道赛题的参赛作品。

赛期：2026-12-09 至 2026-12-15
赛事页：https://play.bohrium.com/station/zzu/p2

每个目录是一个独立的 Skill，可单独安装、单独运行。

---

## 题目对照

| 目录 | 赛题 | Challenge ID |
|---|---|---|
| `q01_editable_relationship_schematic` | 科研示意图生成与编辑 | `challenge-98e5a474` |
| `q02_source_value_chart` | 科研数据图表生成与编辑 | `challenge-1bd90d8a` |
| `q03_biological_mechanism_pathway` | 生物机制图与通路图 | `challenge-83d4f050` |
| `q04_apparatus_and_technical_route` | 实验装置与技术路线图 | `challenge-9034312d` |
| `q05_graphical_abstract` | Graphical Abstract（图形摘要） | `graphical-abstract-7030fff2` |
| `q06_paper_to_slides` | 论文转学术 PPT | `ppt-c7b80f0d` |
| `q07_academic_slides_editing` | 学术 PPT 生成与编辑 | `ppt-6ad93034` |
| `q08_audience_time_narrative` | 学术汇报内容组织 | `challenge-20870c35` |
| `q09_template_layout_adaptation` | 学术 PPT 模板与格式适配 | `ppt-710fbc72` |

---

## 每个 Skill 的结构

```
qNN_xxx/
├── SKILL.md            # 入口：YAML frontmatter（name / description）+ 用途 + 调用 + 限制
├── meta.json           # entrypoint 声明
├── src/reproduce.py    # 平台执行入口（按 meta.json 转发到 scripts/run.py）
├── scripts/
│   ├── run.py          # 业务主流程
│   ├── core.py         # 该题的核心算法
│   ├── common.py       # 通用契约与工具
│   ├── pdfmini.py      # 零依赖 PDF 解析（文本与版面）
│   └── selftest.py     # 自测
├── references/
│   ├── official_statement.md   # 题面要点摘录
│   └── output_contract.md      # 输入输出字段契约
├── examples/minimal_example.md # 最小调用示例（示意输出，非正式案例结果）
├── SELF_CHECK.md       # 交付前自查清单
└── GITHUB_URL.txt      # 本仓库位置说明
```

---

## 统一调用方式

```bash
python src/reproduce.py --input /input --work /app/work --output /app/output
```

- 读 `/input/case.json` 取 `case_id` 与 `output_contract`
- 中间产物写 `--work`，交付物写 `--output`
- 任何异常都会落 `result.json`（`status=failed` + `uncertainty` + `traceback.txt`），不静默失败
- stdout 最后一行恒为合法 JSON

---

## 设计原则

1. **产物可核验**：每个结论都能回溯到输入材料的具体位置（页码 / 段号 / 图表编号）。
2. **不伪造**：材料里没有的内容不写；无法判断就标 `uncertainty`，不猜。
3. **只在给定约束内排版**：沿用模板的版式、字号层级与配色，不覆盖母版。
4. **诚实报告状态**：`success` / `partial` / `failed` 三态，缺什么写什么。

---

## 资源约束（赛题技术约定）

- 只含 UTF-8 文本文件，无 PDF / 图片 / 二进制资源
- 每题 13–15 个文件，单文件 < 500 KB，单题总量 < 2 MB
- 无符号链接、无 BOM

---

## 许可

本仓库内容为参赛作品，供评审与非商业学习参考。
