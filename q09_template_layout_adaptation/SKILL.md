---
name: zzu-p2-q09
description: "ZZU P2 question 9: 学术 PPT 模板与格式适配。真实编辑输入模板/起始 deck，保留 masters/layouts/theme/media 关系并比对哈希，检查占位符、页数、图号、图片比例、文本溢出和真实 PDF/PNG。"
---

# 学术 PPT 模板与格式适配（第 9 题）

## 用途与完成标准
把真实论文材料写入指定模板或起始 deck，而不是只检查模板后丢弃。完成标准包括：输出以实际输入 PPTX 为基底；每页仍有真实 layout 关系；原 masters/layouts/theme/media 未缺失或被改写；页数满足 brief；文本、图号与来源一致；可编辑并附真实渲染或诚实失败记录。

## 调用与输入输出
```bash
python src/reproduce.py
python scripts/selftest.py
```
读取 `/input/case.json`、`/input/task.md` 和材料，工作目录 `/app/work`，输出 `/app/output`。可用 `PG_INPUT_DIR/PG_OUTPUT_DIR/PG_WORK_DIR` 覆盖；受限/并行会话可设 `PG_DISABLE_POWERPOINT=1` 禁止 COM 并诚实降级。`result.json` 动态补齐原始 `output_contract` 所有字段，不预填固定案例内容。

## 核心流程
1. **角色识别**：从显式 case 路径、文件名和任务语义区分 template 与 starting deck。存在起始 deck 时优先真实编辑；独立模板与起始 deck 同时存在时不宣称已做复杂跨包主题合并。
2. **包级适配**：读取 presentation 顺序和 rels；填写 title/body 占位符，缺槽位才生成可编辑文本框并记录。页不足时复制真实页面/layout 并去掉旧页内样例图片/图表；零页模板也可从真实 layout 新建页面。页数超出时从 presentation 列表和关系中移除尾页。
3. **继承保留**：仅改 presentation/slides/notes/必要媒体与 content types；对输入 masters/layouts/theme/原媒体逐项做 SHA/字节比较，记录 missing/changed。不得用新建默认 deck 冒充模板适配。
4. **正文与备注分离**：正文放原文主张及 source_label；真实 notesSlide 放讲述任务、过渡与复核定位。验证 linked notes 数等于页数。
5. **图表适配**：只绑定真实输入图或可渲染 PDF 来源页；后者明确不是 figure crop。图片按容器等比 contain，设置 `noChangeAspect=1`，新增 media relationship，不拉伸。页内引用必须能在源材料中找到；未把所有源图都搬进 PPT 不算错误。
6. **批量与容量检查**：核对实际/请求/填充页数、每页 layout、内部关系、文本框越界和溢出风险。长文本不会靠压到不可读字号来硬塞；风险写入 `layout_checks.json`。
7. **真实渲染**：LibreOffice 或 Windows PowerPoint 只读导出 PDF，再由 PyMuPDF/Poppler 生成逐页 PNG，检查文件签名和页数。失败不伪造预览，状态为 `partial`。
8. **降级**：只有没有可用输入 PPTX 时才生成最小 OOXML，明确 `minimal_ooxml_fallback` 和“无输入继承可验证”。

## 输出
- `template_layout_adaptation.pptx`；
- `layout_checks.json`：模板角色、受保护部件、页数、layout、溢出、图片比例、图号与渲染检查；
- `evidence_map.json`、大纲、`render_report.json`；
- 渲染成功时 PDF/PNG；
- 含 `case_id/status/sources/uncertainty/changes/self_check` 和动态契约字段的 `result.json`。

## 依赖与限制
核心标准库，可选已有 Pillow/PyMuPDF/LibreOffice/PowerPoint/Poppler；不联网、不安装。复杂 SmartArt/动画/嵌入对象的目标 Office 兼容性仍需真实打开验证；容量估算不等于视觉通过。遵守 900 秒、50 个 UTF-8 文本文件、总 2MB、无软链接限制。

合成回归覆盖模板继承、媒体保留、零页模板与溢出捕获，详见 `SELF_CHECK.md`。
