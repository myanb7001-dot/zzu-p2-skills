---
name: zzu-p2-q06
description: "ZZU P2 question 6: 论文转学术 PPT。按问题—方法—结果—限制—结论组织主张链，保留逐页原文/页码/图表证据，编辑真实模板或起始 deck，并输出可编辑 PPTX、备注、版式检查与真实渲染记录。"
---

# 论文转学术 PPT（第 6 题）

## 用途与边界
读取 `/input/case.json`、`/input/task.md` 和真实论文/研究材料，把连续原文重组为页级主张，而不是按段落顺序搬运。适用于官方冻结的 `concrete editable presentation task`。不负责补造论文结论、实验数据、科研绘图或写作润色；固定案例、白板与分数不在 Skill 内。

## 调用
```bash
python src/reproduce.py
# 或直接调试
python scripts/run.py
# 明确合成的本地回归（临时产物不随 Skill 提交）
python scripts/selftest.py
```
本地可用 `PG_INPUT_DIR`、`PG_OUTPUT_DIR`、`PG_WORK_DIR` 覆盖 `/input`、`/app/output`、`/app/work`。受限/并行会话可设 `PG_DISABLE_POWERPOINT=1` 禁止 COM 自动化；此时必须诚实记录无渲染。Windows 沙箱若限制系统临时目录，可预建测试目录并设置 `PG_SELFTEST_ROOT`；正常运行不需要该变量。

## 核心逻辑
1. **事实抽取**：PDF 优先 PyMuPDF，其后 `pdftotext`，最后自带 `pdfmini`；保留 `[[PAGE n]]`。文本按真实句号/换行切分，避免拆断小数；模板和起始 PPT 不冒充论文正文。
2. **主张链**：候选句分为 question/method/result/limitation/conclusion/other。先覆盖关键角色，再按证据引用、数字保留和信息密度选择；页数紧张时优先问题、结果、结论。缺角色显式记录，不补造。
3. **一页一主张**：正文页只承载一条原文主张；长原文在页面标为节选，完整原文、来源文件 SHA256、页码和字符位置保存在 `evidence_map.json` 与 `claim_chain.json`。
4. **图表证据**：独立图片仅按明确图号文件名绑定；PDF 可渲染时插入真实来源页，标注“full PDF page evidence, not a figure crop”，不把整页伪装成图 crop。没有匹配资产就记录缺失，不生成曲线或占位数据图。
5. **真实 deck**：有起始 deck 时编辑其实际包；有模板时复制并填写真实模板。按 presentation 顺序增删/复制页，保留 masters/layouts/theme/原媒体及其关系；复制页移除旧的页内图片/图表，避免把样例数据带到新页。无可用输入 PPTX 才使用最小 OOXML，并明确无输入继承关系。
6. **备注**：写入真实 notesSlide，包含讲述任务、过渡、来源复核和受众/时长，不混入页面正文，也不只重复页面文字。
7. **核验**：检查实际页数、每页 layout 关系、notes 数、内部关系目标、模板受保护部件哈希、文本框越界和溢出风险。容量检查是保守启发式，不替代视觉复核。
8. **真实预览**：优先 LibreOffice；Windows 可尝试只读 PowerPoint COM 导出 PDF，再用 PyMuPDF 或 Poppler 生成逐页 PNG。验证 PDF/PNG 魔数及渲染页数。失败时 `status=partial`、`preview_count=0`，Markdown 大纲绝不算预览。

## 输出
均写入 `/app/output`：
- `paper_to_slides.pptx`：可编辑页面与逐页备注；
- `evidence_map.json`：每页主张、原文 quote、source/locator、图表引用、视觉证据及 deck/渲染检查；
- `claim_chain.json`：按页序排列的主张链和缺失角色；
- `paper_to_slides_outline.md`、`layout_checks.json`、`render_report.json`；
- 渲染成功时的 PDF 与 `previews/*.png`；
- `result.json`：保留 `case_id`，动态补齐原始 `output_contract` 全部字段，并含 `status/sources/uncertainty/changes/self_check`。

仅当结构、页数、版式风险、真实渲染页数和模板保留检查通过时标记 `success`；否则诚实交付 `partial` 或 `failed`。

## 依赖与限制
核心仅需 Python 标准库。可选使用已有 PyMuPDF、Pillow、LibreOffice、PowerPoint、Poppler；不联网、不安装新依赖。位图 OCR、科学因果判断、任意自然语言局部改写、跨 deck 深度合并不自动完成。同时存在独立起始 deck 与模板时，以编辑起始 deck 为准，并明确未宣称跨 deck 主题合并。目标 Office 的实际兼容性仍以导出结果为准。

## 资源与示例
遵守 900 秒、64 次模型请求、50 个 UTF-8 文本资源、单文件 500KB、总量 2MB、无符号链接限制。`examples/minimal_example.md` 仅为接口示例；`scripts/selftest.py` 使用明确合成数据，不是官方案例或预生成答案。详见 `SELF_CHECK.md`。
