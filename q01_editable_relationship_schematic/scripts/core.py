"""Editable relationship schematics with typed, source-linked graph semantics.

Directed causal/temporal relations, containment and undirected association use
different glyphs.  Negated statements are rejected; relation evidence points to
its complete source sentence rather than to the source entity's first mention.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import common as C

RELATIONS = [
    ("inhibition", ("抑制", "阻断", "下调", "inhibit", "block", "downregulat"), "#dc2626"),
    ("activation", ("激活", "促进", "诱导", "上调", "activate", "promote", "induce", "upregulat"), "#2563eb"),
    ("regulation", ("调控", "导致", "引起", "regulat", "cause"), "#059669"),
    ("direction", ("上游", "下游", "随后", "然后", "先于", "转化为", " precedes"), "#2563eb"),
    ("containment", ("包含", "属于", "位于", "组成", "包括", "part of", "contains"), "#059669"),
    ("association", ("结合", "相互作用", "并列", "共同", "associated with", "interact"), "#7c3aed"),
    ("temporal", ("阶段", "步骤", "时间点", "小时后", "分钟后", "stage", "phase"), "#d97706"),
]
COLORS = {k: c for k, _, c in RELATIONS}
ENTITY_PAT = re.compile(
    r"[「『\"“]([^」』\"”]{2,32})[」』\"”]|"
    r"((?:蛋白|基因|因子|受体|激酶|细胞|通路|复合物|酶|装置|组件|材料|样本)\s*[A-Za-z0-9][A-Za-z0-9\-]{0,15})|"
    r"\b([A-Z][A-Za-z0-9\-]{1,20})\b|"
    r"([\u4e00-\u9fa5A-Za-z0-9\-]{2,20}?(?:蛋白|基因|因子|受体|激酶|细胞|通路|复合物|酶|装置|组件|材料|样本))(?!\s*[A-Za-z0-9])")
STOP_ENTITIES = {"the", "and", "for", "with", "from", "this", "that", "then", "stage", "phase"}
LEADING_NOISE = re.compile(r"^(?:结果|研究|实验|数据)?(?:显示|表明|证明|发现|其中|然后|随后|通过|采用|使用|在|由|的|和|与|及|了)+")


def _text_materials(ctx):
    out = [m for m in ctx["materials"] if m.get("status") == "ok" and m.get("text", "").strip()
           and Path(m["path"]).suffix.lower() != ".svg"]
    if not out:
        ctx["result"]["uncertainty"].append("no readable text material: entity/relation extraction was not performed")
    return out


def _clean(label):
    label = LEADING_NOISE.sub("", label.strip())
    for cue in ("抑制", "激活", "促进", "诱导", "调控", "显示", "表明", "结合"):
        if cue in label[:-2]:
            label = label.rsplit(cue, 1)[-1]
    return label.strip(" ，,：:的")


def _entities(text):
    found = []
    for match in ENTITY_PAT.finditer(text):
        value = _clean(next((g for g in match.groups() if g), match.group(0)))
        if len(value) < 2 or value.lower() in STOP_ENTITIES:
            continue
        found.append({"label": value, "start": match.start(), "end": match.end(),
                      "quote": C.make_quote(text, match.start(), max(1, match.end() - match.start()))})
    return list({e["label"]: e for e in found}.values())


def _sentences(text):
    return C.sentence_spans(text)


def _negated(sent, start):
    prefix = sent[max(0, start - 28):start]
    return bool(re.search(r"(?:不|未|无|没有|并未|未能)\s*$|(?i:\b(?:not|no|never|without)\s+)$", prefix))


def _relations(text, entity_labels):
    occurrences = [{"label": label, "start": m.start(), "end": m.end()}
                   for label in dict.fromkeys(entity_labels) for m in re.finditer(re.escape(label), text)]
    records, rejected = [], []
    for offset, sent in _sentences(text):
        spans = [{"label": e["label"], "start": e["start"] - offset, "end": e["end"] - offset}
                 for e in occurrences if offset <= e["start"] < offset + len(sent)]
        spans.sort(key=lambda e: e["start"])
        for kind, words, color in RELATIONS:
            for word in words:
                for hit in re.finditer(re.escape(word), sent, re.I):
                    if _negated(sent, hit.start()):
                        rejected.append({"trigger": word, "reason": "negated", "quote": sent,
                                         "start": offset + hit.start()})
                        continue
                    left = [e for e in spans if e["end"] <= hit.start()]
                    right = [e for e in spans if e["start"] >= hit.end()]
                    src = dst = None
                    passive = list(re.finditer("被", sent[:hit.start()]))
                    if passive:
                        p = passive[-1].start()
                        targets = [e for e in left if e["end"] <= p]
                        sources = [e for e in left if e["start"] >= p + 1]
                        if targets and sources:
                            src, dst = sources[-1], targets[-1]
                    by = re.search(r"(?i)\bby\b", sent[hit.end():])
                    if src is None and by and left and right:
                        src, dst = right[0], left[-1]
                    if src is None and left and right:
                        src, dst = left[-1], right[0]
                    if src is None and kind in {"association", "containment"} and len(left) >= 2:
                        src, dst = left[-2], left[-1]
                    if src is None or dst is None or src["label"] == dst["label"]:
                        continue
                    # “B 属于 A” has child -> parent wording; normalize to
                    # parent -> child so containment always has one meaning.
                    if kind == "containment" and word in {"属于", "位于", "part of"}:
                        src, dst = dst, src
                    records.append({"kind": kind, "trigger": sent[hit.start():hit.end()],
                                    "source": src["label"], "target": dst["label"],
                                    "direction": "undirected" if kind == "association" else "forward",
                                    "start": offset, "quote": sent})
    records = list({(r["source"], r["target"], r["kind"], r["start"]): r for r in records}.values())
    return records, rejected


def _layout(entities, relations):
    labels = [e["label"] for e in entities]
    ranks = {label: 0 for label in labels}
    directed = [r for r in relations if r["kind"] != "association"]
    cyclic = False
    for _ in range(max(1, len(labels))):
        changed = False
        for r in directed:
            a, b = r["source"], r["target"]
            if a in ranks and b in ranks and ranks[b] < ranks[a] + 1:
                if ranks[a] + 1 >= len(labels):
                    cyclic = True
                    continue
                ranks[b] = ranks[a] + 1
                changed = True
        if not changed:
            break
    grouped = {}
    for label in labels:
        grouped.setdefault(ranks[label], []).append(label)
    pos, bands = {}, []
    y = 155
    for rank in sorted(grouped):
        names = grouped[rank]
        rows = (len(names) + 3) // 4
        h = rows * 105 + 45
        bands.append((rank, y, h))
        for i, label in enumerate(names):
            pos[label] = (65 + (i % 4) * 285, y + 38 + (i // 4) * 105)
        y += h + 18
    return pos, bands, max(800, y + 35), cyclic


def _border(a, b, w=225, h=66):
    ac, bc = (a[0] + w / 2, a[1] + h / 2), (b[0] + w / 2, b[1] + h / 2)
    dx, dy = bc[0] - ac[0], bc[1] - ac[1]
    if not dx and not dy:
        return ac + bc
    sa = 1 / max(abs(dx) / (w / 2), abs(dy) / (h / 2))
    sb = 1 / max(abs(dx) / (w / 2), abs(dy) / (h / 2))
    return ac[0] + dx * sa, ac[1] + dy * sa, bc[0] - dx * sb, bc[1] - dy * sb


def _relation_glyph(kind, a, b, color, legend=False):
    if legend:
        x1, y1, x2, y2 = a
    else:
        x1, y1, x2, y2 = _border(a, b)
    if kind == "inhibition":
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        px, py = -dy / length * 10, dx / length * 10
        return (C.svg_line(x1, y1, x2, y2, stroke=color) +
                '<line x1="%.2f" y1="%.2f" x2="%.2f" y2="%.2f" stroke="%s" stroke-width="3" data-role="inhibition-tbar"/>\n' %
                (x2 - px, y2 - py, x2 + px, y2 + py, color))
    if kind == "association":
        return C.svg_line(x1, y1, x2, y2, stroke=color, extra='data-role="undirected-association"')
    if kind == "containment":
        # Containment is hierarchical (parent -> child in the manifest), not a
        # causal arrow.  A source-end diamond distinguishes it from association.
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        ux, uy = dx / length, dy / length
        px, py = -uy * 6, ux * 6
        cx, cy = x1 + ux * 8, y1 + uy * 8
        points = [(x1, y1), (cx + px, cy + py), (x1 + ux * 16, y1 + uy * 16), (cx - px, cy - py)]
        return (C.svg_line(x1, y1, x2, y2, stroke=color, dash="5 3") +
                '<polygon points="%s" fill="%s" data-role="containment-diamond"/>\n' %
                (" ".join("%.2f,%.2f" % p for p in points), color))
    return C.svg_line(x1, y1, x2, y2, arrow=True, stroke=color,
                      dash="3 3" if kind == "regulation" else "")


def build(ctx, result):
    out_dir = Path(ctx["out_dir"])
    materials = _text_materials(ctx)
    all_entities, all_relations, source_index, rejected = [], [], {}, []
    for m in materials:
        text = m["text"]
        digest = C.sha256_file(Path(m["path"]))
        ents = _entities(text)
        rels, negated = _relations(text, [e["label"] for e in ents])
        for e in ents:
            source_index.setdefault(e["label"], C.evidence(m["path"], "char:%d" % e["start"], e["quote"], digest))
        for r in rels:
            r["file"] = m["path"]
            r["evidence"] = C.evidence(m["path"], "char:%d" % r["start"], r["quote"], digest)
        rejected.extend(dict(x, file=m["path"]) for x in negated)
        all_entities.extend(ents)
        all_relations.extend(rels)
    entities = list({e["label"]: e for e in all_entities}.values())
    relations = list({(r["source"], r["target"], r["kind"], r["start"]): r for r in all_relations}.values())
    pos, bands, height, cyclic = _layout(entities, relations)
    svg = [C.svg_root(1240, height, "Editable relationship schematic",
                      "Each entity and relation carries source evidence; containment and association are not causal arrows.")]
    legend = []
    for i, (kind, _, color) in enumerate(RELATIONS):
        x, y = 45 + (i % 4) * 295, 52 + (i // 4) * 50
        legend.append(_relation_glyph(kind, (x, y, x + 42, y), None, color, legend=True) +
                      C.svg_text(x + 52, y + 5, kind, 12, "start"))
    svg.append(C.svg_layer("legend", "图例_关系语法", "".join(legend)))
    band_svg = []
    for rank, y, h in bands:
        band_svg.append(C.svg_rect(30, y, 1180, h, "#f8fafc", "#e2e8f0", 6) +
                        C.svg_text(45, y + 23, "Hierarchy %d" % rank, 11, "start", "#64748b"))
    svg.append(C.svg_layer("hierarchy", "拓扑层级", "".join(band_svg)))
    for i, r in enumerate(relations):
        a, b = pos.get(r["source"]), pos.get(r["target"])
        if not a or not b:
            continue
        color = COLORS[r["kind"]]
        body = _relation_glyph(r["kind"], a, b, color)
        body += C.svg_text((a[0] + b[0]) / 2 + 112, (a[1] + b[1]) / 2 + 20, r["trigger"], 11, fill=color)
        svg.append(C.svg_layer("edge_%d" % i, "关系_" + r["kind"], body, r["file"],
                               'data-source-entity="%s" data-target-entity="%s" data-relation="%s"' %
                               (C.esc(r["source"]), C.esc(r["target"]), r["kind"])))
    for i, e in enumerate(entities):
        x, y = pos[e["label"]]
        lines = C.wrap_visual(e["label"], 26)
        omitted = sum(len(line) for line in lines[2:])
        visible = lines[:2]
        if omitted:
            visible[-1] += "…"
            result["uncertainty"].append("entity label abbreviated on canvas; full label retained in manifest: %s" % e["label"])
        body = C.svg_rect(x, y, 225, 66, "#ffffff", "#334155")
        body += C.svg_multiline(x + 112.5, y + (39 if len(visible) == 1 else 28), visible, 14, 20, "middle")
        svg.append(C.svg_layer("entity_%d" % i, "科学实体", body, source_index[e["label"]]["source"],
                               'data-entity="%s"' % C.esc(e["label"])))
    svg.append("</svg>\n")
    svg_text = "".join(svg)
    preview = C.save_svg(svg_text, out_dir, "relationship_schematic")
    manifest = {"entities": [{"label": e["label"], "evidence": source_index.get(e["label"])} for e in entities],
                "relations": [{k: r[k] for k in ("source", "target", "kind", "trigger", "direction", "evidence")} for r in relations],
                "rejected_negated_statements": rejected,
                "relation_counts": {k: sum(1 for r in relations if r["kind"] == k) for k, _, _ in RELATIONS},
                "layout_audit": preview["layout_audit"]}
    C.write_json(out_dir / "element_manifest.json", manifest)
    result["sources"].extend(list(source_index.values())[:35])
    result["sources"].extend(r["evidence"] for r in relations[:20])
    result["changes"].append("typed relation glyphs, passive endpoints, hierarchy layout and sentence-level provenance applied")
    if not entities:
        result["uncertainty"].append("entity list empty: no scientific relationship was asserted")
    if cyclic:
        result["uncertainty"].append("cyclic/long-range relations detected; hierarchy ranks are approximate, edge semantics remain explicit")
    if rejected:
        result["uncertainty"].append("%d negated relation statement(s) excluded; see element_manifest.json" % len(rejected))
    if preview["preview_quality"] != "vector-accurate PDF + rendered PNG":
        result["uncertainty"].append(preview["preview_quality"])
    source_edit = C.preserve_svg_sources(ctx, result)
    result["self_check"] = {
        "entities": len(entities), "relations": len(relations),
        "entities_with_evidence": sum(1 for e in entities if e["label"] in source_index),
        "relations_with_sentence_evidence": sum(1 for r in relations if r.get("evidence", {}).get("quote")),
        "svg_layers": svg_text.count("<g id="), "negated_statements_rejected": len(rejected),
        "layout_ok": preview["layout_audit"]["ok"],
        "association_not_arrow": all(r["direction"] == "undirected" for r in relations if r["kind"] == "association"),
    }
    result["self_check"]["ok"] = bool(entities and relations) and result["self_check"]["layout_ok"] and \
        result["self_check"]["entities_with_evidence"] == len(entities) and \
        result["self_check"]["relations_with_sentence_evidence"] == len(relations)
    return {"editable_source": preview["svg"], "exported_previews": preview["previews"] + source_edit.get("exported_previews", []),
            "element_manifest": str(out_dir / "element_manifest.json"), "evidence_map": manifest,
            "source_edit": source_edit,
            "output_format": "layered editable SVG with editable text, typed relation glyphs and source attributes; PDF/PNG previews"}
