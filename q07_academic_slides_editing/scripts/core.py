"""Q7: edit a real starting deck when supplied; keep an auditable page diff."""
from __future__ import annotations

from pathlib import Path

import common as C
import pptx_util as X
import slides_common as S


def _deck_pool(path: Path) -> list[dict]:
    read = C.read_material(path); pool = []; slide = 0; sha = C.sha256_file(path)
    for line_no, raw in enumerate(read.get("text", "").splitlines(), start=1):
        line = raw.strip()
        if line.startswith("[[SLIDE "):
            try:
                slide = int(line.split()[1].rstrip("]"))
            except Exception:
                pass
            continue
        if len(line) < 10:
            continue
        pool.append({"text": line, "source": str(path), "start": line_no, "page": None,
                     "locator": "slide:%d;line:%d" % (slide, line_no), "quote": line[:400],
                     "refs": S._refs(line), "citation": "; ".join(r["label"] for r in S._refs(line)),
                     "kind": S._kind(line), "sha": sha})
    return pool


def build(ctx, result):
    out_dir = Path(ctx["out_dir"]); ctx["deck_preference"] = "start"
    brief = S.brief_from(ctx["case"], ctx["task"], result)
    roles = S.deck_roles(ctx["materials"], ctx["case"], ctx["task"], "start")
    starting = roles["starting_deck"]
    before = X.slide_texts(starting) if starting else []
    pool = S.sentences_from(ctx["materials"])
    if starting:
        pool.extend(_deck_pool(starting))
        result["changes"].append("loaded actual starting deck %s (%d original slides) as edit base" % (starting.name, len(before)))
    else:
        result["uncertainty"].append("no starting deck identified; this run is generation/template adaptation, not an edit of an existing deck")
    if not pool:
        result["uncertainty"].append("empty source/deck candidate pool; no scientific content asserted")
    kept, dropped = S.select(pool, brief["slide_count"] - 2)
    title = ctx["case"].get("title") or "Academic presentation"
    slides, chosen = S.plan(kept, brief["slide_count"], title=str(title))
    for slide in slides:
        slide["notes"] += " 编辑说明：取舍仅按叙事角色、证据引用与信息密度；未把启发式分数当作科研质量评分。"
    S.attach_assets(slides, ctx["materials"], Path(ctx["work_dir"]), result)
    deck = S.write_deck(ctx, result, slides, "academic_slides_editing")
    after = X.slide_texts(Path(deck["pptx"]))
    diffs = [{"page": i, "before": before[i-1] if i <= len(before) else [], "after": after[i-1],
              "change": "edited existing page" if i <= len(before) else "added from real base slide layout"}
             for i in range(1, len(after)+1)]
    edit_log = {"brief": brief, "starting_deck": str(starting) if starting else "",
                "starting_sha256": C.sha256_file(starting) if starting else "",
                "output_sha256": C.sha256_file(Path(deck["pptx"])), "page_diff": diffs,
                "kept": [{"text": s["text"], "role": s["kind"], "heuristic_score": S.score(s),
                          "source": s["source"], "locator": s["locator"]} for s in kept],
                "dropped": [{"text": s["text"][:160], "role": s["kind"],
                             "reason": "page budget, role coverage or exact-text duplicate"} for s in dropped]}
    C.write_json(out_dir / "edit_log.json", edit_log)
    result["sources"].extend(ev for slide in slides for ev in slide.get("evidence", []))
    modified = bool(starting and edit_log["starting_sha256"] != edit_log["output_sha256"] and deck["evidence"]["base_mode"] == "starting_deck_edit")
    result["self_check"].update({"candidate_pool": len(pool), "kept": len(kept), "dropped": len(dropped),
                                 "starting_deck_used": bool(starting), "starting_deck_modified": modified,
                                 "page_diff_count": len(diffs), "slides": len(after)})
    if starting and not modified:
        result["self_check"]["ok"] = False
        result["uncertainty"].append("starting deck was identified but no verified edited output was produced")
    if not pool:
        result["self_check"]["ok"] = False
    return {"editable_source": deck["pptx"], "exported_previews": deck["previews"], "outline": deck["outline"],
            "evidence_map": str(out_dir / "evidence_map.json"), "edit_log": str(out_dir / "edit_log.json"),
            "layout_checks": deck["layout_checks"], "render_report": deck["render_report"],
            "output_format": "real starting-deck edit when supplied + page diff + source evidence + render report"}
