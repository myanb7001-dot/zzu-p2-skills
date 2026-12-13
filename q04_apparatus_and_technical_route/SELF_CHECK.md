# 第 4 题 · 自检说明

官方 ID：`challenge-9034312d`；工作单：`apparatus_and_technical_route`。入口 `src/reproduce.py`，核心 `scripts/core.py`，共享模块 `scripts/common.py`，运行时不依赖其他题目目录。

## 基础自检（可执行）

```bash
cd q04_apparatus_and_technical_route
python -B scripts/selftest.py
python -B -c "import ast,pathlib; [ast.parse(p.read_text(encoding='utf-8'), filename=str(p)) for p in pathlib.Path('scripts').glob('*.py')]; print('syntax OK')"
python ../tools/preflight.py .
python ../tools/isolated_test.py q04_apparatus_and_technical_route
python ../tools/check_decoupling.py .
```

`ZZU_SELFTEST_TMP` 可指定可写临时目录；测试使用 UUID 目录并自动清理。

### 合成回归覆盖

- 进料泵与反应器之间同时出现“连接”和“泵入”：前者必须是无箭头虚线连接，后者必须有方向箭头。
- 三个带 `1)/2)/3)` 的步骤保留源编号和顺序，操作词与顺序词共同约束抽取。
- 额外验证“步骤 1/2/3”与“装置 A/B”写法，避免空格编号导致步骤或部件丢失。
- 清理“从/然后/加热/连接”等前缀，不能把整句错误合并成一个部件。
- XML 中直接检查 connection 无 `marker-end`、flow 有 `marker-end`，不只是统计数量。
- 正式入口、动态 `output_contract` 缺字段、布局审计和 PDF/PNG 签名均验证。

2026-12-13 本地结果：`Q04 PASS`，3 步、连接无箭头、流向有箭头、布局通过、2 个真实预览。不是正式案例结果或评分。

## 人工复核清单

- 按 `apparatus_route_manifest.json` 对照部件数量、接口、上下游、分流/合流/回流和步骤源编号。
- 无方向连接是否被误读为物料流；文档顺序是否被误当成额外科学推断。
- 长步骤的省略字符数和完整源文；检查实际线条交叉、字体与小尺寸可读性。
- 在 SVG 工具中改一个标签并重导出；PIL 降级件不得当作精确矢量。

## 页面信息缺失项（未编造）

- 固定案例装置清单、方法正文、接口定义和实际编辑要求。
- `output_contract` 字段、目标尺寸/期刊规范、金标准/白板及测评结果。

## 假设与边界

- `连接/connect` 表示物理连接而非流向；只有明确 transfer/flow 词才画箭头。
- 仅完整编号序列按编号排序；其余保留文档顺序并标明来源顺序。
- 最多 20 个部件和 24 个步骤，超出明示；长文本省略必须带图面说明和 manifest 计数。
- 不推断工程比例、安全条件、隐藏接口、循环终止条件或实验合理性。
- 复杂并行支路、共指、Office 源编辑、跨 `tspan` 替换及期刊合规需人工/目标软件确认。

本自检只证明合成回归，不声称固定分数。
