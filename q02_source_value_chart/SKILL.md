---
name: zzu-p2-q02
description: "ZZU P2 question 2: 科研数据图表生成与编辑。源表行列到图元追踪、负值零基线、缺失值、SD/SEM/CI 误差语义、多单位分图、源 SVG 编辑及真实 SVG/PDF/PNG。"
---

# 科研数据图表生成与编辑（第 2 题）

适用于工作单 `source_value_chart`。读取 `/input` 的真实 CSV/TSV、可读表格和已有 SVG；统计方法选择与显著性计算不在范围内。没有源数据时不生成虚构柱形或数值。

## 调用

```bash
python src/reproduce.py
python scripts/run.py
python -B scripts/selftest.py
```

`PG_INPUT_DIR`/`PG_OUTPUT_DIR`/`PG_WORK_DIR` 用于本地覆盖正式 `/input`、`/app/output`、`/app/work`；`ZZU_SELFTEST_TMP` 可指定测试临时目录。测试使用明确合成数据并自动清理。

## 核心逻辑

1. **源表读取与契约保障**：读取真实分隔表；若环境已有 `openpyxl`，另支持 XLSX 工作表（`data_only`，不重算公式）。缺库时诚实报告，不安装、不猜内容。构建前先写部分 `result.json`。
2. **数值列与缺失状态**：数值列允许空白、`NA/N/A/null/NaN/缺失` 等缺失标记；不会因一个空位把整列误判为文本。缺失/非法单元格只画 `NA` 标记和来源定位，**不画零高度柱、不 coercion 为零、不计入应有数值图元数**。NaN/inf 不进入坐标范围。
3. **有符号坐标**：坐标域始终包含 0，并纳入实际误差上下界。正值从零基线向上，负值从零基线向下；零值是位于零基线的零高度线，绝不强制为 1 像素柱。刻度含负值、零与实际范围。
4. **误差列不是值系列**：表头使用 token 边界识别 SD/SEM/SE/error，避免把 `dose`、`response` 中的 `se` 误抽为标准误。
   - SD/SEM/一般误差：按 `value ± magnitude` 画上下界和端帽，负误差值不绘制并报告。
   - 非对称 lower/upper error：分别作为向下/向上距离。
   - `CI lower/upper`：作为**绝对上下界**，不当作误差幅度；缺一侧、上下界颠倒均不绘制。中心值在 CI 外时保留源界并报告。
   - 仅当去除单位/误差词后的表头基数唯一匹配，或表中只有一个值系列时关联；有歧义就不把同一误差列随意套给多根柱。
5. **单位与图例**：不同单位的值列拆成不同坐标图，绝不共用误导性纵轴。图例仅包含真实值系列，不包含 SD/SEM/CI 列；误差含义写在图面与映射中。
6. **逐图元追踪**：每个值、缺失标记和误差线保存源文件、工作表、源行、源列、原始值和解析值。另写 `source_mapping_N.json`；`chart_check_N.json` 记录实际/应有图元、缺失数、正负零数量、误差线数、零基线和布局检查。
7. **可编辑与导出**：输出分层 SVG、可编辑文字、源数据属性以及真实 PDF/PNG。CairoSVG 不可用时仅以已有 PIL 近似降级并如实标记；不会把栅格 PDF 称为矢量。
8. **源 SVG 编辑**：支持 case 结构化替换规则和任务中明确引号替换命令；另存编辑副本，保持输入不变，未命中目标进入不确定性。详细规则与第 1 题共用 `common.requested_replacements()`。
9. **动态输出**：`result.json` 保留 `case_id` 和原 `output_contract` 全字段；额外检查与映射位于 `outputs`，缺值留空并解释。

## 主要产物

- `source_value_chart_N.svg/.pdf/.png`
- `chart_check_N.json`、`source_mapping_N.json`
- 可选 `source_*_edited.svg`、`source_edit_manifest.json`
- `result.json`

## 异常与限制

- 缺表、缺列、非法数值、误差关联歧义、单位不一致、缺失单元格和导出降级均为可读诊断；能交付的部分仍保留。
- 不根据列名臆选统计方法，不将误差线含义升级为显著性结论。模糊变量角色、复杂表格 merged cells、图片内图表需人工/视觉确认。
- 最多处理每表前 200 行、每单位前 12 个值系列；超出会明确报告，不静默省略。余下数据按系列数自动分页，避免把大量柱形挤压重叠，源行号保持不变。
- 几何审计不能替代期刊字体、色彩和视觉复核；XLSX 支持取决于现有可选 `openpyxl`。

资源与运行限制同官方题面：不联网安装，900 秒预算，资源文件数和大小受限。示例见 `examples/minimal_example.md`，自检及假设见 `SELF_CHECK.md`。
