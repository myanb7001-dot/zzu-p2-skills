# 第 9 题自检说明

- 官方 ID：`ppt-710fbc72`；入口 `src/reproduce.py` → `scripts/run.py`。
- 核心：真实输入模板/起始 deck 编辑、masters/layouts/theme/media 保留、占位符/页数/图号/图片比例/溢出/渲染核验。

## 可执行自检
```bash
python -m compileall -q scripts
python scripts/selftest.py
python ../tools/preflight.py .
python ../tools/isolated_test.py q09_template_layout_adaptation
python ../tools/check_decoupling.py .
```
公共 tools 不修改。Windows 沙箱可设置预建的 `PG_SELFTEST_ROOT`；结束后删除 `.selftest_runtime`，测试产物不进入 Skill 资源。

## 合成回归覆盖
测试创建 2 页冻结模板、受保护原媒体、合成正文和图 1，请求 5 页：
- 输出以指定模板为基底，实际/请求/填充页数均为 5，linked notes 为 5；
- 输入模板不变，masters/layouts/theme/原媒体逐项哈希一致；每页 layout 和内部关系可解析；
- 图 1 有真实 visual binding，页内引用无 unsupported 编号，图片等比插入；
- 额外用零页模板生成 2 页并验证真实 layout；
- 额外用 2000 字合成文本确认 overflow 审计能报警；
- 无真实渲染时必须 `partial`，不能用 XML 检查代替视觉通过。

本地测试通过。当前机器无 LibreOffice，PowerPoint COM 返回 `80080005`，故 PDF/PNG 预览为 0、`status=partial`，错误已记录。

## 复核清单
1. 检查 `base_mode`、模板路径和 `protected_part_preservation`；任何 missing/changed 都不能宣称模板继承通过。
2. 检查实际/请求/填充页数、每页 layout、linked notes、rels 目标，以及是否存在旧样例图/表残留。
3. 对照 `evidence_map.json` 复核文字、数值、图号、单位；未引用某张源图不是错误，页内无来源引用才是错误。
4. 检查 visual binding 是独立图匹配还是整页 PDF 证据；后者不能冒充精确 figure crop。
5. 检查 overflow/outside 和最小字号风险；真实 PDF/PNG 逐页检查字体、对比度、图片比例、裁切与页脚。
6. 核对动态 output_contract、状态、不确定性和修改记录。

## 缺失项
组织方冻结模板/起始 deck、真实材料、页数/听众/时长、目标 Office 版本、动态 output_contract、白板与成绩未提供。

## 假设与限制
无可用输入 PPTX 才最小 OOXML 降级，且不宣称输入继承。同时有独立起始 deck 与模板时编辑起始 deck并记录未做跨包主题合并。复杂 SmartArt、动画、嵌入对象和字体替换须目标软件实测；容量估算不保证视觉无溢出。本测试不代表官方评分。
