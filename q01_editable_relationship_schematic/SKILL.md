---
name: zzu-p2-q01
description: "ZZU P2 question 1: 科研示意图生成与编辑。类型化实体—关系抽取、层级布局、来源句定位、源 SVG 保留编辑，以及真实 SVG/PDF/PNG 和动态 result.json 契约。"
---

# 科研示意图生成与编辑（第 1 题）

适用于工作单 `editable_relationship_schematic`。只从运行时 `/input/case.json`、`/input/task.md` 和实际材料提取内容；不内置正式案例、金标准、数值或评分。统计方法选择、论文写作和艺术插画不在范围内。

## 调用与路径

```bash
python src/reproduce.py       # 平台入口，读取 meta.json
python scripts/run.py         # 直接调试
python -B scripts/selftest.py # 明确合成数据的本地回归/冒烟测试
```

本地测试可用 `PG_INPUT_DIR`、`PG_OUTPUT_DIR`、`PG_WORK_DIR` 覆盖 `/input`、`/app/output`、`/app/work`。临时目录默认由系统提供；Windows 沙箱如需指定，可设置 `ZZU_SELFTEST_TMP`。测试结束自动清理，不向 Skill 资源写入运行产物。

## 核心逻辑

1. **真实输入与早期部分交付**：读取所有实际材料；不可读、需视觉理解或格式不支持的文件进入 `uncertainty`。构建前先落盘一份契约完整的部分结果，后续失败仍可诊断。
2. **逐句来源建模**：实体保留首个出现位置、原文切片和源文件 SHA-256；每条边引用包含该关系的完整来源句，而不是错误复用实体首次出现的证据。同一实体在后文出现时仍参与关系解析。
3. **关系语义而非统一直线**：
   - 激活/方向/时序：目标端箭头；调控：虚线箭头。
   - 抑制：目标端且与连线垂直的 T 型端点，不是箭头。
   - 结合/并列等 association：无箭头线。
   - 包含/属于/位于：统一规范为 parent→child，以源端菱形和虚线表示层级，不冒充因果箭头。
   - 中文“被”和英文被动 `by` 校正实际作用方向；紧邻触发词的否定句不生成正向关系，列入 `rejected_negated_statements`。
4. **有界层级布局**：有向/包含关系用于拓扑分层，结合关系不错误增加层级。节点文字无损换行；确需省略时图面有省略号、完整标签保留在 manifest。`layout_audit` 检查矩形、连线和保守文字宽度估计是否越界。
5. **源文件保留编辑**：发现输入 SVG 时，原文件不改动，另存 `source_*_edited.svg` 或 `source_*_preserved.svg`。仅执行 `case.json` 中明确的 `edits`/`replacements`/`text_replacements`/`modifications`，或任务中 `将“旧”改为“新”`、`replace "old" with "new"` 规则。只替换 SVG 文本节点；找不到目标即记不确定性，不模糊猜改。
6. **真实导出**：生成带命名图层、可编辑 `<text>`、`data-source` 和关系属性的 XML SVG。CairoSVG 存在时分别导出矢量 PDF 与渲染 PNG；缺库或部分失败时仅用已有 PIL 生成**近似**栅格预览/栅格 PDF，并明确标注，绝不称为精确矢量。
7. **动态结果契约**：`result.json` 始终含 `case_id` 和原始 `output_contract` 全部字段。额外产物置于 `outputs`；无值字段留空并解释。只有核心检查通过、无不确定性且预览存在时才标记 `success`。

## 主要产物

- `relationship_schematic.svg` 及真实可用的 `.pdf`/`.png`
- `element_manifest.json`：实体、关系、方向、证据、否定排除与布局检查
- `source_edit_manifest.json` 和保留编辑后的 SVG（有源 SVG 时）
- `result.json`：状态、来源、变化、不确定性、动态契约字段与导出路径

## 异常与限制

- 无实体、无可读文本、关系方向不明、循环层级、导出降级或契约字段无值：保留已有文件并标记 `partial`；构建异常标记 `failed`。
- 规则抽取是辅助中间表示，不替代 Harness 的科学判断。跨句共指、复杂否定、嵌套 SVG `tspan` 的跨节点替换、Office 源文件原位编辑仍需人工或模型确认。
- 字体实际嵌入、期刊色彩空间与最终视觉重叠需在目标软件复核；几何审计不等于期刊认证。
- 运行遵守 900 秒等官方预算；Skill 资源不超过 50 个 UTF-8 文本文件、单文件 500 KB、总量 2 MB，无软链接，不联网安装依赖。

最小接口示例见 `examples/minimal_example.md`，基础自检、缺失项与假设见 `SELF_CHECK.md`。
