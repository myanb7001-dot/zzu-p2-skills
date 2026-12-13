# 第 5 题 · 自检说明

官方 ID：`graphical-abstract-7030fff2`；工作单：`graphical_abstract`。入口 `src/reproduce.py`，核心 `scripts/core.py`，共享模块 `scripts/common.py`，无跨目录运行依赖。

## 基础自检（可执行）

```bash
cd q05_graphical_abstract
python -B scripts/selftest.py
python -B -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), filename=str(p)) for p in pathlib.Path('scripts').glob('*.py')]; print('syntax OK')"
python ../tools/preflight.py .
python ../tools/isolated_test.py q05_graphical_abstract
python ../tools/check_decoupling.py .
```

如系统临时目录不可写，设置 `ZZU_SELFTEST_TMP`；测试自动清理，不在 Skill 中保留图稿。

### 合成回归覆盖

- `resulting values...` 不得因包含子串 `result` 被误抽为结果。
- 明确合成问题、方法、结果（12%）和结论，四块必须有来源项；“结论：该方法”不能因“方法”误归方法块。
- 超长结果调用布局函数后最多 8 行，未显示字符数大于 0 且有可见 manifest 提示。
- 阅读边必须严格为 question→method→result→conclusion，不能方法直达结论。
- 每块 `quote` 必须是合成源文子串；动态契约、XML、布局和 PDF/PNG 签名自动检查。

2026-12-13 本地结果：`Q05 PASS`，四块、Q-M-R-C、8 行上限、省略提示、布局和 2 个真实预览通过。不是官方结果或评分。

## 人工复核清单

- 四块是否准确表达研究主线，是否漏掉无关键词的核心结果；缺失块不得由模型自动杜撰。
- `block_manifest.json` 中完整原句、数字、来源位置及省略计数与图面逐项核对。
- 检查视觉焦点、实际字体、行距、灰度/色觉可读性和最终期刊尺寸；几何通过不等于视觉通过。
- 在 SVG 编辑器中修改文字并重导出；近似栅格 PDF 不得作为矢量件。

## 页面信息缺失项（未编造）

- 固定案例论文、研究主线、必须上图的数值/比例尺和具体编辑要求。
- `output_contract` 字段、目标期刊规格、主观参考范围、金标准/白板与官方测评。

## 假设与边界

- 四块由保守关键词候选生成；英文用词边界，弱结果词需数值支持，同分按最早强线索归类。
- 每块最多两条来源句和八行显示；其余完整保留 manifest，图面明确未显示字符数。
- 数字只摘录不重算，不推断显著性或新增数据编码。
- 无关键词结果、复杂共指、图片内数据、Office 原位编辑和跨 `tspan` 替换需额外步骤。
- 不声称字体嵌入、期刊色彩认证或任何固定分数。
