---
name: zzu-p2-q07
description: "ZZU P2 question 7: 学术 PPT 生成与编辑。识别并修改真实起始 deck，保留母版/版式/主题/媒体，记录逐页前后 diff、证据映射、取舍日志、真实备注及 PDF/PNG 渲染结果。"
---

# 学术 PPT 生成与编辑（第 7 题）

## 用途与边界
处理 `/input` 中真实研究材料、起始演示稿和模板。起始 deck 存在时，输出必须是该包的编辑版本，而不是另起默认 deck。支持按页数重排、压缩候选内容、保留来源、写备注和记录版本差异；不编造论文内容、图表、编辑指令已完成状态或评分。

## 调用与契约
```bash
python src/reproduce.py
python scripts/selftest.py
```
默认读取 `/input/case.json`、`/input/task.md`，在 `/app/work` 处理，最终写入 `/app/output`。可用 `PG_INPUT_DIR/PG_OUTPUT_DIR/PG_WORK_DIR` 做本地覆盖；受限/并行会话可用 `PG_DISABLE_POWERPOINT=1` 禁止 COM，并如实降级。`result.json` 始终保留 `case_id`，按运行时原始 `output_contract` 动态补齐所有字段；未知字段留空并说明，不写死字段清单。

## 核心流程
1. **角色识别**：综合 case 中的显式路径、文件名和任务语义区分 `starting_deck` 与 `template`，不让 `find_template` 把二者混为一谈。旧 `.ppt` 不伪装为可编辑 `.pptx`。
2. **真实编辑**：以起始 deck ZIP 包为基底，按 presentation 顺序定位页面；修改标题/正文占位符，缺槽位时新建可编辑文本框并记录。输出精确请求页数，复制页沿用真实 layout，但清除旧页内样例图片/图表。
3. **内容取舍**：从研究材料和起始 deck 建候选池；先保证问题、结果、结论等角色，再考虑方法/限制和额外证据。启发式分数只表示角色、引用与密度，不冒充科研质量评价。
4. **版本可比对**：`edit_log.json` 保存起始/输出 SHA256、逐页 before/after 文本、增页记录、保留/舍弃条目与原因。原始输入不改写。
5. **证据与备注**：页面正文不塞演讲备注；真实 notesSlide 写讲述任务、过渡和编辑说明。每页原文证据含 source、slide/line 或 page/char locator、quote、SHA256。
6. **模板和媒体保留**：比较 masters/layouts/theme/原媒体字节，验证所有内部关系、每页 layout 和 linked notes。有独立起始 deck 与模板时编辑起始 deck，并明确未做未经验证的跨 deck 主题合并。
7. **版面与渲染**：`layout_checks.json` 记录文本溢出/越界风险。优先 LibreOffice，Windows 可尝试 PowerPoint 只读 COM 导出 PDF，再由 PyMuPDF/Poppler 生成 PNG；核验真实文件和页数。没有真实渲染就 `partial`，不把大纲当预览。

## 输出
- `academic_slides_editing.pptx`；
- `edit_log.json`（逐页 diff 与版本记录）；
- `evidence_map.json`、`academic_slides_editing_outline.md`；
- `layout_checks.json`、`render_report.json`；
- 成功渲染时的 PDF/PNG；
- 含状态、来源、不确定性、修改记录和动态契约字段的 `result.json`。

## 异常、依赖与限制
核心为标准库 OOXML；可选已有 PyMuPDF/Pillow/LibreOffice/PowerPoint/Poppler，无联网或安装步骤。缺起始 deck 时可进入模板生成并明确“不是既有 deck 编辑”；无模板时才最小 OOXML 降级。文本容量为启发式，任意指令级智能改写、图表科学重绘和复杂跨 deck 合并仍需 Agent/人工复核。资源遵守 50 文件、2MB、无软链接及 900 秒预算。

合成回归命令和已验证范围见 `SELF_CHECK.md`；示例不是官方案例答案。
