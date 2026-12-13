"""Q8: audience-conditioned selection, exact time budget, notes and sourced Q&A."""
from __future__ import annotations

import re
from pathlib import Path

import common as C
import slides_common as S

QA_WORDS = ("限制", "局限", "不足", "未来", "仍", "难点", "假设", "limitation", "future", "assumption", "challenge", "however")


def audience_profile(audience: str) -> tuple[str, dict]:
    if re.search(r"评审|评委|基金|reviewer|panel|grant", audience, re.I):
        return "reviewer", {"question": .1, "method": .1, "result": .9, "limitation": .8, "conclusion": .8, "other": -.3}
    if re.search(r"公众|学生|跨学科|非专业|general|student|public|cross.disciplinary", audience, re.I):
        return "general", {"question": .9, "method": -.1, "result": .5, "limitation": .3, "conclusion": .5, "other": -.2}
    if re.search(r"导师|组会|合作|advisor|group meeting|collaborator", audience, re.I):
        return "research_group", {"question": .2, "method": .8, "result": .5, "limitation": .8, "conclusion": .2, "other": 0}
    return "expert", {"question": -.1, "method": .6, "result": .8, "limitation": .5, "conclusion": .3, "other": -.2}


def allocate(slides: list[dict], minutes: int, profile: str) -> list[float]:
    """Integer-cent allocation: sum(returned values) == minutes, including rounding."""
    weights = []
    for slide in slides:
        role = slide.get("role", "other")
        w = {"title": .45, "close": .65, "question": .85, "method": 1.1, "result": 1.25,
             "limitation": 1.0, "conclusion": 1.15, "other": .8, "boundary": .55}.get(role, .8)
        if profile == "general" and role == "question":
            w *= 1.35
        if profile == "reviewer" and role in {"result", "limitation", "conclusion"}:
            w *= 1.25
        if profile == "research_group" and role in {"method", "limitation"}:
            w *= 1.25
        weights.append(w)
    units = int(round(minutes * 100)); total_weight = sum(weights) or 1
    raw = [units*w/total_weight for w in weights]; cents = [max(1, int(v)) for v in raw]
    while sum(cents) > units:
        i = max(range(len(cents)), key=lambda j: cents[j])
        if cents[i] <= 1:
            break
        cents[i] -= 1
    remainder = units - sum(cents)
    order = sorted(range(len(cents)), key=lambda j: raw[j]-int(raw[j]), reverse=True)
    for i in range(remainder):
        cents[order[i % len(order)]] += 1
    return [v/100 for v in cents]


def build(ctx, result):
    out_dir = Path(ctx["out_dir"]); brief = S.brief_from(ctx["case"], ctx["task"], result)
    profile, bonuses = audience_profile(brief["audience"]); pool = S.sentences_from(ctx["materials"])
    for s in pool:
        s["audience_bonus"] = bonuses.get(s["kind"], 0)
        if brief["minutes"] / brief["slide_count"] < .75:
            s["audience_bonus"] += .35 if s["kind"] in {"result", "conclusion", "limitation"} else -.2
    if not pool:
        result["uncertainty"].append("no source claims found; narrative and Q&A not asserted")
    kept, dropped = S.select(pool, brief["slide_count"] - 2)
    slides, chosen = S.plan(kept, brief["slide_count"], title="Evidence-based academic talk")
    times = allocate(slides, brief["minutes"], profile)
    for slide, allocated in zip(slides, times):
        slide["allocated_min"] = allocated
        slide["notes"] += " 听众=%s（%s）；本页 %.2f min；到时即按过渡提示前进，不复述页面文字。" % (brief["audience"], profile, allocated)
    qa = [s for s in pool if s["kind"] == "limitation" or any(w in s["text"].lower() for w in QA_WORDS)][:6]
    qa_items = [{"question": "该主张的适用边界、对照或替代解释是什么？",
                 "source_claim": s["text"], "answer_points_verbatim": [s["quote"]],
                 "answer_source": s["source"], "locator": s["locator"],
                 "scope": "仅提供原文口径；源文未回答的问题标为待核验，不补造答案"} for s in qa]
    timing = [{"page": i, "role": s.get("role"), "claim": s.get("claim", s["title"]),
               "minutes": s["allocated_min"], "evidence": s.get("evidence", [])} for i, s in enumerate(slides, start=1)]
    C.write_json(out_dir / "timing_plan.json", {"audience": brief["audience"], "profile": profile,
                 "selection_bonuses": bonuses, "requested_minutes": brief["minutes"], "allocated_minutes": sum(times),
                 "pages": timing, "dropped_for_budget": [{"text": s["text"], "role": s["kind"]} for s in dropped]})
    C.write_json(out_dir / "qa_prep.json", qa_items)
    S.attach_assets(slides, ctx["materials"], Path(ctx["work_dir"]), result)
    deck = S.write_deck(ctx, result, slides, "audience_time_narrative")
    result["sources"].extend(ev for slide in slides for ev in slide.get("evidence", []))
    result["changes"].append("audience-weighted selection and narrative; exact per-page time allocation with distinct presenter prompts")
    time_sum = round(sum(times), 2)
    result["self_check"].update({"brief": brief, "audience_profile": profile, "time_sum": time_sum,
                                 "time_exact": abs(time_sum-brief["minutes"]) < .001, "qa_items": len(qa_items),
                                 "pages_with_timed_notes": sum("min" in s["notes"] for s in slides),
                                 "pages_with_text_evidence": sum(bool(s.get("evidence")) for s in slides)})
    if abs(time_sum-brief["minutes"]) >= .001 or not pool:
        result["self_check"]["ok"] = False
    return {"editable_source": deck["pptx"], "exported_previews": deck["previews"], "outline": deck["outline"],
            "evidence_map": str(out_dir / "evidence_map.json"), "timing_plan": str(out_dir / "timing_plan.json"),
            "qa_preparation": str(out_dir / "qa_prep.json"), "layout_checks": deck["layout_checks"], "render_report": deck["render_report"],
            "output_format": "editable pptx + exact timing + audience selection record + sourced Q&A"}
