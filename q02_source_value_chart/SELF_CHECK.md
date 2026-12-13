# 第 2 题 · 自检说明

官方 ID：`challenge-1bd90d8a`；工作单：`source_value_chart`。入口 `src/reproduce.py`，核心 `scripts/core.py`，共享模块 `scripts/common.py`，无跨目录运行依赖。

## 基础自检（可执行）

```bash
cd q02_source_value_chart
python -B scripts/selftest.py
python -B -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), filename=str(p)) for p in pathlib.Path('scripts').glob('*.py')]; print('syntax OK')"
python ../tools/preflight.py .
python ../tools/isolated_test.py q02_source_value_chart
python ../tools/check_decoupling.py .
```

需要时以 `ZZU_SELFTEST_TMP` 指定可写临时位置。测试自动清理，不向 Skill 资源提交图稿。

### 关键错误回归（明确合成数据）

- 表含 `-2`、`0`、`3` 和 `NA`：负柱必须从基线向下，正柱向上，零值是零高度基线线，NA 不画数值柱。
- 应有数值图元为 3，缺失单元格为 1；不得把 `NA` coercion 为 0，也不得把应有图元错算为行数×系列数。
- `SD (mV)` 关联唯一 `Response (mV)`，两条有源 SD 画成 `value±SD`；缺 SD 不画误差线，SD 不进入图例。
- `dose`、`response` 不得因子串 `se` 被识别为标准误；独立 `SE` 才识别为 SEM。
- `95% CI lower/upper` 对中心值 2、界 1/3 的回归必须为绝对区间 `[1,3]`，不能算成 `2±1/3`。
- XML 解析、零基线坐标、动态契约缺字段、实际 `evidence_map` 文件、PDF/PNG 文件签名均自动检查。

2026-12-13 本地结果：`Q02 PASS`，负值/零/NA、2 条 SD 误差线、绝对 CI 单元回归、布局和 2 个真实预览均通过。不是正式案例结果或评分。

## 人工复核清单

- 从每根柱/点回查 `source_mapping_N.json` 的 sheet、行、列、raw value；确认单位未被改写。
- 核对误差关联是源表含义而非仅凭表头；显著性、样本量和统计方法不由本 Skill 推断。
- 多单位是否拆图、图例是否只含值系列、非法值和负误差是否明确未绘制。
- 在矢量编辑器中修改标签/数值映射；检查最终字体、色彩、刻度密度与期刊规范。

## 页面信息缺失项（未编造）

- 固定案例源表、实际变量角色、目标图型、样本量与显著性标记定义。
- `output_contract` 具体字段、期刊样式、金标准/白板与官方运行结果。

## 假设与边界

- 支持真实 CSV/TSV；XLSX 仅使用已有 `openpyxl` 的 `data_only` 值，不重算公式，缺库即报告。
- SD/SEM/一般误差为幅度；CI lower/upper 为绝对界；lower/upper error 为相对中心值的距离。关联歧义时宁可不画。
- 数值列允许缺失；非有限值和其他非法文本不进入坐标域。
- 不选择统计方法、不把误差线当显著性、不从图片猜数值。
- 每表最多 200 行、每单位最多 12 个值系列，超出明示；复杂 merged cells 和多层表头需人工建模。

本自检只证明合成回归和交付完整性，不声称固定分数。
