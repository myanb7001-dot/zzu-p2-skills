"""Q6: paper -> claim-first slides with page-level text and visual evidence."""
from __future__ import annotations

from pathlib import Path

import common as C
import slides_common as S


def build(ctx, result):
    out_dir = Path(ctx["out_dir"])
    brief = S.brief_from(ctx["case"], ctx["task"], result)
    pool = S.sentences_from(ctx["materials"])
    if not pool:
        result["uncertainty"].append("no readable paper statements; no scientific claim chain asserted")
    picked, dropped = S.select(pool, brief["slide_count"] - 2)
    title = ctx["case"].get("title") or ctx["case"].get("title_zh") or "Paper evidence presentation"
    slides, chosen = S.plan(picked, brief["slide_count"], title=str(title))
    slides[0]["notes"] += " 听众=%s；总时长=%d min；页数=%d。" % (brief["audience"], brief["minutes"], brief["slide_count"])
    S.attach_assets(slides, ctx["materials"], Path(ctx["work_dir"]), result)
    deck = S.write_deck(ctx, result, slides, "paper_to_slides")

    chain = []
    for page, slide in enumerate(slides, start=1):
        if not slide.get("evidence"):
            continue
        chain.append({"page": page, "role": slide.get("role"), "claim": slide.get("claim", slide["title"]),
                      "evidence": slide["evidence"], "visual_evidence": {"file": slide.get("image", ""),
                      "kind": slide.get("image_kind", ""), "source": slide.get("image_source", "")},
                      "transition": "next role is identified in speaker notes"})
    roles = ["question", "method", "result", "limitation", "conclusion"]
    present = {s["kind"] for s in chosen}
    missing = [r for r in roles if r not in present]
    if missing:
        result["uncertainty"].append("source-grounded claim chain lacks roles: %s; not fabricated" % ", ".join(missing))
    text_by_path = {str(m.get("path")): m.get("text", "") for m in ctx["materials"]}
    quote_failures = []
    for slide in slides:
        for ev in slide.get("evidence", []):
            if ev["quote"] not in text_by_path.get(ev["source"], ""):
                quote_failures.append({"source": ev["source"], "locator": ev["locator"]})
    C.write_json(out_dir / "claim_chain.json", {"chain": chain, "missing_roles": missing, "dropped_count": len(dropped)})
    result["sources"].extend(ev for slide in slides for ev in slide.get("evidence", []))
    result["changes"].append("selected one claim per body page with role coverage before ranking; %d candidates omitted" % len(dropped))
    result["self_check"].update({"brief": brief, "claim_chain_groups": {r: sum(1 for s in chosen if s["kind"] == r) for r in roles},
                                 "pages_with_text_evidence": sum(bool(s.get("evidence")) for s in slides),
                                 "pages_with_visual_evidence": sum(bool(s.get("image")) for s in slides),
                                 "evidence_quote_failures": quote_failures})
    if quote_failures or not pool:
        result["self_check"]["ok"] = False
    return {"editable_source": deck["pptx"], "exported_previews": deck["previews"], "outline": deck["outline"],
            "evidence_map": str(out_dir / "evidence_map.json"), "claim_chain": str(out_dir / "claim_chain.json"),
            "layout_checks": deck["layout_checks"], "render_report": deck["render_report"],
            "output_format": "editable pptx + verbatim page evidence + real visual bindings + render report"}
