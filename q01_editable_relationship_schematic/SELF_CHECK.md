# 第 1 题 · 自检说明

官方 ID：`challenge-98e5a474`；工作单：`editable_relationship_schematic`。实现完全位于本目录，入口 `src/reproduce.py` → `scripts/run.py`，核心为 `scripts/core.py`，共享 I/O/编辑/导出为 `scripts/common.py`。

## 基础自检（可执行）

```bash
cd q01_editable_relationship_schematic
python -B scripts/selftest.py
python -B -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), filename=str(p)) for p in pathlib.Path('scripts').glob('*.py')]; print('syntax OK')"
python ../tools/preflight.py .
python ../tools/isolated_test.py q01_editable_relationship_schematic
python ../tools/check_decoupling.py .
```

Windows 沙箱若不允许系统临时目录，可在第一条命令前设置 `ZZU_SELFTEST_TMP` 为可写临时位置。`selftest.py` 使用 UUID 临时目录并 `finally` 清理，不在 `examples/` 或 Skill 资源中保存输出。

### 合成回归覆盖

- 明确合成的激活、抑制、结合、包含和一条否定句；验证四类关系、否定不生成正向边。
- 额外验证“蛋白 A 抑制蛋白 B”中的空格编号实体可形成正确端点；零关系时 `self_check.ok` 不得为真。
- 检查抑制 T-bar、包含菱形和结合无方向语义；XML 可解析且几何审计通过。
- 每条边完整 `quote` 必须是合成源文的真实子串。
- 输入 SVG 执行 `将“旧标签”改为“新标签”`，验证编辑副本更新而输入字节不变。
- 动态 `output_contract` 中额外必需字段存在且留空，状态为 `partial`。
- 通过正式 `src/reproduce.py` 子进程运行；所有声明的 PNG/PDF 分别检查 `%PNG`/`%PDF` 文件签名。

2026-12-13 本地合成结果：`Q01 PASS`，4 条关系，源编辑和布局检查通过，4 个预览（生成图及源编辑图各 PDF/PNG）。这只是合成回归，不是官方成绩。

## 仍需人工/正式案例复核

- 对照 `element_manifest.json` 逐条确认实体、parent→child、作用方向和否定排除。
- 在 Inkscape/Illustrator 等工具中编辑一个 `<text>` 并重导出；检查实际字体、跨区连线交叉和小尺寸可读性。
- 核对 CairoSVG 与降级预览差异；PIL 栅格 PDF 不得作为矢量交付。
- 检查 `source_edit_manifest.json` 的每条规则是否命中，未命中项不得宣称编辑完成。

## 页面信息缺失项（未编造）

- 3 个固定案例的实际材料、任务中的具体编辑操作和 `output_contract` 字段。
- 目标期刊的页面尺寸、DPI、字体嵌入、色彩空间和线宽要求。
- 金标准/白板、实际模型轨迹和测评结果。

## 假设与边界

- 可编辑源格式优先使用 SVG；输入原件只读，输出另存。
- 关系词典是通用句法线索，不是权威知识库；共指、跨句关系和复杂否定仍需科学判断。
- “属于/位于/part of”规范为 child→parent 后反转成 parent→child；空间“位于”是否等同包含需人工确认。
- SVG 替换限于单个文本节点；跨 `tspan`、Office/PDF 原位编辑未声称支持。
- 几何审计是保守启发式，不等于视觉或期刊合规认证。

题面仅公开评分维度；本自检不声称任何固定分数或官方排名。
