# 第 7 题自检说明

- 官方 ID：`ppt-6ad93034`；入口 `src/reproduce.py` → `scripts/run.py`。
- 核心：真实 starting deck/template 角色识别、包级局部编辑、候选取舍、真实备注、逐页 diff、证据和渲染核验。

## 可执行自检
```bash
python -m compileall -q scripts
python scripts/selftest.py
python ../tools/preflight.py .
python ../tools/isolated_test.py q07_academic_slides_editing
python ../tools/check_decoupling.py .
```
公共 tools 只运行不修改。Windows 沙箱可用预建的 `PG_SELFTEST_ROOT`；测试结束后删除 `.selftest_runtime`，运行产物不作为 Skill 资源。

## 合成回归覆盖
测试创建 `starting_deck.pptx`、原媒体和合成研究文本，请求 4 页：
- case 显式识别起始 deck，`base_mode=starting_deck_edit`，不是新默认 deck；
- 输入 SHA 不变、输出 SHA 改变；4 页和 4 个 linked notes；
- `edit_log.json` 有 4 页 before/after diff、版本 SHA、保留/舍弃原因；
- 原媒体字节保留，旧正文被编辑，短页数下结果主张不会被方法挤掉；
- 动态 output contract、真实预览状态与 uncertainty 一致。

本地合成测试通过。当前 Windows 会话无 LibreOffice，PowerPoint COM 导出报 `80080005`，所以实际 `partial`、无 PDF/PNG；未将此结果包装为视觉成功。

## 进一步核验
1. 对照 `edit_log.json` 检查每轮改了哪页、为什么改、输入是否可回退；正式多轮编辑应保留每轮输出。
2. 检查页内数字、图号、quote 与源材料；启发式取舍分数不得解释为科学质量。
3. 检查模板/起始 deck 的 masters/layouts/theme/media 保留报告、内部关系和每页 layout。
4. 打开真实 PDF/PNG 检查字体、裁切、溢出、图片比例；无渲染时仅能做结构检查。
5. 缺起始 deck 时必须显示 generation/template 模式；独立起始 deck 与模板同时存在时不得虚称跨 deck 合并完成。

## 缺失项
正式起始 deck、模板、编辑指令、固定页数/听众/时长、目标 Office 版本、动态 output_contract、白板与成绩未提供。

## 假设与限制
无起始 deck 才允许模板生成；无输入 PPTX 才最小 OOXML。复杂 SmartArt、动画、嵌入对象、任意自然语言局部改写及跨 deck 主题深度合并未自动保证。容量检查为启发式，科学内容仍需逐页复核。本自检不代表官方得分。
