---
name: zzu-p2-q08
description: "ZZU P2 question 8: 按听众与时长组织学术汇报。受众驱动内容权重与叙事顺序，逐页精确时间分配和非重复备注，提供来源化问答、证据映射、可编辑 PPTX 与真实渲染检查。"
---

# 按听众与时长组织学术汇报（第 8 题）

## 用途
从 `/input` 的真实材料生成面向指定听众、时长和页数的可讲述汇报。重点不是压缩论文目录，而是让内容取舍、页序、每页时间、备注与问答服务于报告目标。不补造科研结论或无来源问答。

## 调用
```bash
python src/reproduce.py
python scripts/selftest.py
```
支持 `PG_INPUT_DIR/PG_OUTPUT_DIR/PG_WORK_DIR` 本地覆盖；受限/并行会话可设 `PG_DISABLE_POWERPOINT=1` 禁止 COM 并诚实降级。输出位于 `/app/output`；`result.json` 含 `case_id`、全部动态 `output_contract` 字段及状态/来源/不确定性/修改记录。

## 核心逻辑
1. **冻结 brief**：递归读取 case 的听众、时长、页数，也从 task 解析明确约束。缺失时使用显式假设 8 页/12 分钟/听众中性，并写入 uncertainty。
2. **听众画像与内容分配**：区分 reviewer、general、research_group、expert。评审提高结果/限制/结论权重，公众提高问题背景权重，组会提高方法/限制权重，同行提高方法/结果权重。候选句增加可解释的 `audience_bonus`，短时长进一步优先结果和边界。
3. **叙事页序**：按问题→方法→结果→其他→限制→结论组织；页数紧张时优先问题、结果、结论。每页一个原文主张，完整证据进入页级映射。
4. **精确时间分配**：按页面角色和画像设置权重，以“总分钟×100”的整数份分配并处理余数，避免逐页四舍五入造成总时长偏差。每页 `allocated_min` 和总和写入 `timing_plan.json`。
5. **备注**：真实 notesSlide 包含受众画像、本页分钟数、讲述任务与下一环节过渡；不把备注写进正文，不只复读 bullets。
6. **问答**：`qa_prep.json` 从限制、假设和挑战原文生成待问方向，回答要点保留原文 quote、source 和 locator；源文未回答之处标为待核验。
7. **真实 deck 与预览**：优先编辑起始 deck，其次使用输入模板；保留 masters/layouts/theme/原媒体并检查实际页数/备注/关系/溢出。仅无输入 deck 时最小 OOXML 降级。LibreOffice 或 Windows PowerPoint 导出真实 PDF，PyMuPDF/Poppler 生成 PNG；失败如实 `partial`。

## 输出
`audience_time_narrative.pptx`、`timing_plan.json`、`qa_prep.json`、`evidence_map.json`、大纲、`layout_checks.json`、`render_report.json`、真实 PDF/PNG（成功时）及 `result.json`。

`self_check` 核验 `time_sum == requested minutes`、受众画像、带时间备注页数、证据覆盖、PPTX 页数/备注/关系、渲染页数和模板保留。技术检查不证明科学质量。

## 依赖与限制
核心仅标准库；可选已有 PyMuPDF、Pillow、LibreOffice、PowerPoint、Poppler，无网络/安装依赖。画像是通用组织启发式，不替代具体听众访谈；自动规则不能判断所有科学争议。文本溢出检查为保守估算，必须以真实渲染复核。遵守 900 秒与 50 个文本资源/2MB 限制。

合成测试、缺失项与假设见 `SELF_CHECK.md`。
