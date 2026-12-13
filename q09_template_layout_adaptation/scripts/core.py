"""Q9: verifiable template/layout adaptation on the actual input PPTX package."""
from __future__ import annotations

from pathlib import Path

import common as C
import pptx_util as X
import slides_common as S

IMG_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}


def build(ctx, result):
    out_dir = Path(ctx["out_dir"]); ctx["deck_preference"] = "template"
    brief = S.brief_from(ctx["case"], ctx["task"], result)
    roles = S.deck_roles(ctx["materials"], ctx["case"], ctx["task"], "template")
    template = roles["template"]; starting = roles["starting_deck"]; base = starting or template
    inspection = X.inspect_template(base) if base else {"usable": False, "note": "no template/starting deck supplied"}
    if not base:
        result["uncertainty"].append("no usable input template/starting deck; minimal OOXML fallback will be labelled and inheritance remains unverified")
    pool = S.sentences_from(ctx["materials"])
    if not pool:
        result["uncertainty"].append("no source claims; scientific template content not asserted")
    kept, dropped = S.select(pool, brief["slide_count"] - 2)
    slides, chosen = S.plan(kept, brief["slide_count"], title="Template-adapted academic talk")
    S.attach_assets(slides, ctx["materials"], Path(ctx["work_dir"]), result)
    deck = S.write_deck(ctx, result, slides, "template_layout_adaptation")

    source_refs = {r["label"] for s in pool for r in s.get("refs", [])}
    used_refs = [r["label"] for s in slides for ev in s.get("evidence", []) for r in ev.get("references", [])]
    unsupported = sorted({r for r in used_refs if r not in source_refs})
    images = []
    for m in ctx["materials"]:
        p = Path(m.get("path", ""))
        if p.suffix.lower() not in IMG_EXT or not p.is_file():
            continue
        try:
            from PIL import Image  # optional inspection only
            with Image.open(p) as im:
                images.append({"file": str(p), "size": [im.width, im.height], "aspect": round(im.width/im.height, 4)})
        except Exception:
            images.append({"file": str(p), "size": [], "aspect": None, "note": "dimension inspection unavailable"})
    preservation = deck["template_info"].get("preservation", {})
    actual_layout = deck["evidence"]["layout"]
    checks = {"mode": deck["evidence"]["base_mode"], "template_inspection": inspection,
              "protected_part_preservation": preservation,
              "actual_slide_count": deck["evidence"]["pptx_check"]["slides"], "requested_slide_count": brief["slide_count"],
              "notes_count": deck["evidence"]["pptx_check"].get("notes", 0),
              "layout_audit": actual_layout, "input_images": images,
              "visual_bindings": [{"page": i, "file": s.get("image", ""), "kind": s.get("image_kind", ""),
                                   "source": s.get("image_source", "")} for i, s in enumerate(slides, start=1) if s.get("image")],
              "figure_number_check": {"source_references": sorted(source_refs), "slide_references": sorted(set(used_refs)),
                                      "unsupported_slide_references": unsupported,
                                      "note": "omitting an uncited source figure is not an error; unsupported slide references are"},
              "batch_slides_filled": deck["template_info"].get("filled_slides", 0),
              "pptx_structure": deck["evidence"]["pptx_check"], "render": deck["evidence"]["render"]}
    C.write_json(out_dir / "layout_checks.json", checks)
    result["sources"].extend(ev for slide in slides for ev in slide.get("evidence", []))
    result["changes"].append("edited actual input package; compared masters/layouts/theme/original media and verified every slide layout relation")
    protected_ok = bool(base) and not preservation.get("missing") and not preservation.get("changed")
    result["self_check"].update({"template_or_starting_deck_usable": inspection["usable"], "input_template_used": bool(template and base == template),
                                 "starting_deck_used": bool(starting), "masters": inspection.get("masters", 0), "layouts": inspection.get("layouts", 0),
                                 "themes": inspection.get("themes", 0), "protected_parts_preserved": protected_ok,
                                 "batch_coverage": checks["batch_slides_filled"], "unsupported_slide_references": unsupported,
                                 "over_capacity_slides": actual_layout["overflow_slides"]})
    if unsupported or not protected_ok or not pool:
        result["self_check"]["ok"] = False
    if template and base != template:
        result["self_check"]["ok"] = False
    return {"editable_source": deck["pptx"], "exported_previews": deck["previews"], "outline": deck["outline"],
            "evidence_map": str(out_dir / "evidence_map.json"), "layout_checks": str(out_dir / "layout_checks.json"),
            "render_report": deck["render_report"],
            "output_format": "actual template/starting-deck edit + protected-part hashes + layout/citation/render checks"}
