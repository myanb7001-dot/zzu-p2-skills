# 第 6 题自检说明

- 官方 ID：`ppt-c7b80f0d`；实现入口 `src/reproduce.py` → `scripts/run.py`。
- 核心：`core.py` 建主张链；`slides_common.py` 负责 brief、原文/图表证据、真实 deck 与渲染；`pptx_util.py` 负责包级编辑、备注、关系与容量检查；`common.py` 负责真实材料读取和动态 output contract。

## 可执行基础自检
```bash
python -m compileall -q scripts
python scripts/selftest.py
# 若公共工具可用，只运行、不修改：
python ../tools/preflight.py .
python ../tools/isolated_test.py q06_paper_to_slides
python ../tools/check_decoupling.py .
```
Windows 沙箱若禁止 Python 使用系统临时目录，可在本题内预建 `.selftest_runtime/input|output|work`，设置 `PG_SELFTEST_ROOT` 后运行，并在结束后删除整个临时目录。默认 `selftest.py` 使用系统临时目录，不在 Skill 中保存运行产物。

## 合成测试实际覆盖
`selftest.py` 明确创建非官方合成材料、2 页模板和 `figure_1.png`，请求 7 页：
- 问题/方法/结果/限制/结论五类链均来自原文，quote 可回查，数值不被改写；
- 图 1 按文件名建立真实媒体关系，模板原媒体保留；
- 实际 7 页、7 个 linked notes，备注未混入可见正文；
- 输入模板 SHA 不变，动态额外契约字段存在；
- 有真实渲染时核验页数，否则必须 `partial` 且记录 preview 缺失。

本机运行通过上述断言；因 LibreOffice 不存在且 PowerPoint COM 返回 `80080005`，本地结果为 `partial`、PDF/PNG 数为 0。该失败保留在 `render_report.json`，不宣称视觉渲染通过。

## 人工/平台复核清单
1. 用 `claim_chain.json` 对照原论文，检查主结论是否来自本文而非他人工作，限制是否被夸大或弱化。
2. 用 `evidence_map.json` 逐页检查 source/locator/quote、图表编号、单位和必要条件；独立图文件按图号匹配是否可靠。
3. 对 `full PDF page evidence` 必须按整页证据理解，不能当作精确图 crop。
4. 检查 `pptx_check`、实际页数、linked notes、layout 关系和 `preservation`；检查 `layout_checks.json` 的 overflow/outside 页。
5. 打开真实 PDF/PNG 逐页检查字体替换、裁切、图像比例和备注对应关系；无预览时不得判视觉通过。
6. 检查 `result.json` 的原始 output_contract 字段、状态、来源、不确定性和修改记录。

## 缺失项（未编造）
固定论文、冻结模板/起始 deck、正式听众/时长/页数、实际 output_contract 字段、目标软件版本、金标准/白板和官方成绩均待平台输入。

## 显式假设与限制
缺 brief 时使用 8 页/12 分钟/听众中性并标注。关键词分类和容量检查是启发式；无法保证所有论文结构和科学语义正确。OCR、精确 PDF 图 crop、复杂 SmartArt 与跨 deck 深度合并不自动完成。无输入 PPTX 才最小 OOXML 降级。公开评分维度不代表本实现取得任何分数。
