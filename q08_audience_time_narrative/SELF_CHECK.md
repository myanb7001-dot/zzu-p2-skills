# 第 8 题自检说明

- 官方 ID：`challenge-20870c35`；入口 `src/reproduce.py` → `scripts/run.py`。
- 核心：听众画像驱动候选权重和页级时间，精确计时、讲述/过渡备注、来源化问答、证据映射和真实 deck/渲染检查。

## 可执行自检
```bash
python -m compileall -q scripts
python scripts/selftest.py
python ../tools/preflight.py .
python ../tools/isolated_test.py q08_audience_time_narrative
python ../tools/check_decoupling.py .
```
不修改公共 tools。必要时用预建的 `PG_SELFTEST_ROOT` 运行；结束后删除 `.selftest_runtime`，不提交测试产物。

## 合成回归覆盖
测试使用“项目评审专家”、6 页、7 分钟和明确合成文本：
- 识别 `reviewer` 画像，内容权重和页面角色写入 `timing_plan.json`；
- 6 页分配均为正数，逐页之和精确为 7.00 分钟；另直接调用分配函数捕捉舍入回归；
- 真实 notes 含听众和页级时间；Q&A 有原文 quote/source/locator；
- PPTX 实际 6 页、结构/关系有效；
- 额外创建无模板最小 OOXML 双页 deck，捕捉关系 ID 冲突并验证 2 页/2 notes；
- 渲染不可用必须 `partial`，不能将大纲视为 PDF/PNG。

本地测试通过。此机 LibreOffice 不存在，PowerPoint COM 报 `80080005`，故真实预览为 0，状态 `partial`。

## 复核清单
1. 将 task/case 的听众、时长、页数与 `timing_plan.json` 对照，确认不是误读数字。
2. 检查受众画像和内容 bonus 是否符合本次目标；画像只是组织启发式，不是固定科学结论。
3. 逐页检查主张、证据、时间和备注过渡；确认备注不是正文复读。
4. 对 `qa_prep.json` 逐条回到原文，源文未回答的问题保持待核验。
5. 检查实际页数、linked notes、layout 关系、overflow/outside 和真实渲染页数。
6. 检查动态 output_contract、status、sources、uncertainty 和 changes。

## 缺失项
正式听众及先验知识、报告目标、冻结时长/页数、模板/起始 deck、目标软件版本、动态 output_contract、白板和成绩未提供。

## 假设与限制
缺 brief 使用 8 页/12 分钟/听众中性并记录。画像分类不能替代听众访谈；极短时间或信息密度过高仍需删减并由人复核。自动问答不补造答案。文本容量为启发式，视觉质量以真实 PDF/PNG 为准。不声称任何官方分数。
