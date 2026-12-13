---
name: zzu-p2-q05
description: "ZZU P2 question 5: 可编辑 Graphical Abstract。问题—方法—结果—结论的来源映射、关键词边界、有界文字、正确阅读顺序、源 SVG 编辑及 SVG/PDF/PNG。"
---

# Graphical Abstract（第 5 题）

适用于 `graphical_abstract`。只压缩 `/input` 中实际可读的论文/实验材料，不补写研究问题、结果或结论，不负责统计分析和论文正文。

## 调用

```bash
python src/reproduce.py
python scripts/run.py
python -B scripts/selftest.py
```

`PG_INPUT_DIR`/`PG_OUTPUT_DIR`/`PG_WORK_DIR` 可覆盖正式路径；`ZZU_SELFTEST_TMP` 可指定合成测试临时目录。测试自动清理，不提交运行图稿。

## 核心逻辑

1. **四块来源映射**：逐句提取 question/method/result/conclusion，保存完整原句、字符位置、文件 SHA-256、命中线索和数字原文。英文关键词使用词边界，`resulting` 不会被当成 `result`。
2. **降低关键词误抽**：强线索优先；bare increase/decrease 等弱结果词必须有数值观察支持。多个强类别同分时按最早明确线索决定，因此“旨在……采用……”仍属问题，“结论：该方法……”仍属结论。缺块显示 `Not stated in readable source` 并报告，不自动编写。
3. **正确叙事顺序**：采用蛇形阅读：左上问题 → 右上方法 ↓ 右下结果 → 左下结论。三条连接分别带 `question-to-method`、`method-to-result`、`result-to-conclusion`，不再把方法直接连到结论。
4. **有界文字而非假自检**：按中英文视觉宽度无损换行，每块最多两条来源句、八条显示行。超出时最后一行是明确的未显示字符数说明，完整原句、省略句数和字符数进入 `block_manifest.json`；不会先固定切到 160 字再声称没有溢出。
5. **可编辑单页**：每个面板是命名 SVG 图层，保留真实 `<text>`、`data-block`、`data-full-text` 和来源属性。`layout_audit` 对矩形、连线和保守文字宽度做几何检查。
6. **真实导出与源编辑**：CairoSVG 可用时输出矢量 PDF 与 PNG；仅用已有 PIL 时明确标记近似预览/栅格 PDF。输入 SVG 的结构化或明确引号文本替换另存副本，原文件不改，未命中即报告。
7. **动态结果契约**：构建前保存早期部分结果；`result.json` 始终含 `case_id`、状态、来源、不确定性、变化、自检和原 `output_contract` 全字段。附加 manifest 和路径位于 `outputs`，未提供字段留空并解释。

## 主要产物

`graphical_abstract.svg/.pdf/.png`、`block_manifest.json`、可选源 SVG 编辑副本与 `source_edit_manifest.json`、`result.json`。

## 异常与限制

- 材料缺失、任一块缺失、长文本未完全显示、导出降级均保留 `partial` 诊断和已生成文件；构建异常为 `failed`。
- 四块规则是保守候选，不替代 Harness 对研究主线的判断；复杂多句共指、无关键词结果、图像中的数据需要人工/视觉步骤。
- 面板数字仅捕获源文，不重新计算或推断显著性；视觉通道若源材料未定义则不擅自新增数值编码。
- 几何检查不保证所有字体无重叠，也不认证期刊尺寸、色彩空间或字体嵌入。
- 不联网安装依赖，遵守官方 900 秒和资源限制。

示例见 `examples/minimal_example.md`；基础自检、缺失项与假设见 `SELF_CHECK.md`。
