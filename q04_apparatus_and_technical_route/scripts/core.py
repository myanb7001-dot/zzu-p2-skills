"""Apparatus and technical-route diagrams from source-bound units/steps/flows.

Physical connection is not material flow: 连接/connect produces an undirected,
dashed connector; only explicit transfer/flow verbs produce an arrow.  Explicit
step numbers are retained and checked, and long labels are wrapped with visible
omission notices rather than silently clipped.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import common as C

UNIT_PAT = re.compile(
    r"(?:装置|反应器|反应釜|色谱柱|探测器|显微镜|谱仪|真空腔|样品台|控制器|泵|阀|管路|管线)\s*[A-Za-z0-9]\b|"
    r"[\u4e00-\u9fa5A-Za-z0-9\-]{2,20}?(?:装置|反应器|反应釜|色谱柱|探测器|显微镜|谱仪|真空腔|样品台|控制器|泵|阀|管路|管线|炉|池|槽)(?!\s*[A-Za-z0-9]\b)")
STEP_CUE = re.compile(r"(?:^|[，,]\s*)(?:首先|然后|随后|接着|最后|再|之后|依次)|第[一二三四五六七八九十百\d]+步|步骤\s*\d+|(?i:\b(?:step|stage|then|finally)\b)")
ACTION_WORDS = ("加入", "转移", "流经", "进入", "排出", "泵入", "连接", "通向", "输送", "回流", "接入", "流向",
                "加热", "冷却", "混合", "搅拌", "反应", "检测", "测量", "记录", "分离", "纯化", "制备", "处理",
                "采样", "离心", "洗涤", "干燥", "表征", "分析", "孵育", "培养", "收集", "flow", "transfer", "connect",
                "heat", "mix", "measure", "detect", "collect", "wash", "dry", "incubat", "analy")
DIRECTED_FLOW = ("加入", "转移", "流经", "进入", "排出", "泵入", "通向", "输送", "回流", "流向", "flow", "transfer")
CONNECTORS = ("连接", "接入", "connect")
FLOW_WORDS = DIRECTED_FLOW + CONNECTORS


def _first(items, key):
    seen, out = set(), []
    for item in items:
        if item[key] not in seen:
            seen.add(item[key])
            out.append(item)
    return out


def _clean_unit(label):
    label = label.strip()
    for cue in ("首先", "然后", "随后", "接着", "最后", "加热", "冷却", "混合", "搅拌", "通过", "采用", "使用") + FLOW_WORDS:
        if cue in label[:-2]:
            label = label.rsplit(cue, 1)[-1]
    return re.sub(r"^(?:从|将|把|在|由|与|和|及|的)+", "", label).strip(" ，,：:的")


def _units_and_steps(text):
    units, steps, flows, rejected = [], [], [], []
    for m in UNIT_PAT.finditer(text):
        label = _clean_unit(m.group(0))
        if len(label) >= 2:
            units.append({"label": label, "start": m.start(),
                          "quote": C.make_quote(text, m.start(), max(1, m.end() - m.start()))})
    for sentence_start, sent in C.sentence_spans(text):
        stripped = sent.strip()
        number = re.match(r"^(\d+)[.)、]", stripped)
        has_step_cue = bool(number or STEP_CUE.search(sent))
        has_action = any(w.lower() in sent.lower() for w in ACTION_WORDS)
        if has_step_cue and has_action:
            steps.append({"text": stripped, "start": sentence_start, "source_number": int(number.group(1)) if number else None,
                          "quote": C.make_quote(text, sentence_start, len(sent))})
        for word in FLOW_WORDS:
            for hit in re.finditer(re.escape(word), sent, re.I):
                prefix = sent[max(0, hit.start() - 8):hit.start()]
                if re.search(r"(?:不|未|无|没有)\s*$|(?i:\b(?:not|never)\s+)$", prefix):
                    rejected.append({"trigger": word, "start": sentence_start, "quote": sent})
                    continue
                flows.append({"text": stripped, "trigger": sent[hit.start():hit.end()],
                              "trigger_start": hit.start() - (len(sent) - len(sent.lstrip())), "start": sentence_start,
                              "kind": "flow" if word in DIRECTED_FLOW else "connection",
                              "quote": C.make_quote(text, sentence_start, len(sent))})
    return _first(units, "label"), _first(steps, "text"), flows, rejected


def _flow_edges(flows, unit_labels):
    edges = []
    for f in flows:
        text = f["text"]
        spans = [{"label": u, "start": m.start(), "end": m.end()}
                 for u in unit_labels for m in re.finditer(re.escape(u), text)]
        spans.sort(key=lambda e: e["start"])
        p = f["trigger_start"]
        left = [e for e in spans if e["end"] <= p]
        right = [e for e in spans if e["start"] >= p + len(f["trigger"])]
        if f["kind"] == "connection":
            if len(left) >= 2 and not right:
                a, b = left[-2], left[-1]
            elif left and right:
                a, b = left[-1], right[0]
            elif len(right) >= 2:
                a, b = right[0], right[1]
            else:
                continue
            direction = "unspecified"
        else:
            if not left or not right:
                continue
            a, b, direction = left[-1], right[0], "forward"
        if a["label"] == b["label"]:
            continue
        edges.append({"source": a["label"], "target": b["label"], "trigger": f["trigger"],
                      "kind": f["kind"], "direction": direction, "start": f["start"],
                      "quote": f["quote"], "file": f.get("file", "")})
    return list({(e["source"], e["target"], e["trigger"], e["start"]): e for e in edges}.values())


def _border(a, b, w=230, h=60):
    ac, bc = (a[0] + w / 2, a[1] + h / 2), (b[0] + w / 2, b[1] + h / 2)
    dx, dy = bc[0] - ac[0], bc[1] - ac[1]
    if not dx and not dy:
        return ac + bc
    sa = 1 / max(abs(dx) / (w / 2), abs(dy) / (h / 2))
    sb = 1 / max(abs(dx) / (w / 2), abs(dy) / (h / 2))
    return ac[0] + dx * sa, ac[1] + dy * sa, bc[0] - dx * sb, bc[1] - dy * sb


def build(ctx, result):
    out_dir = Path(ctx["out_dir"])
    texts = [m for m in ctx["materials"] if m.get("status") == "ok" and m.get("text", "").strip()
             and Path(m["path"]).suffix.lower() != ".svg"]
    if not texts:
        result["uncertainty"].append("no readable source; apparatus/route not asserted")
    units, steps, flows, rejected = [], [], [], []
    for m in texts:
        u, s, f, negated = _units_and_steps(m["text"])
        for item in u + s + f:
            item["file"] = m["path"]
        rejected.extend(dict(x, file=m["path"]) for x in negated)
        units.extend(u)
        steps.extend(s)
        flows.extend(f)
    units = _first(units, "label")
    steps = _first(steps, "text")
    if len(units) > 20:
        result["uncertainty"].append("%d apparatus units omitted from canvas after the first 20; retained in source only" % (len(units) - 20))
        units = units[:20]
    if len(steps) > 24:
        result["uncertainty"].append("%d steps omitted from canvas after the first 24; not silently renumbered" % (len(steps) - 24))
        steps = steps[:24]
    # Sort only a fully numbered sequence.  Otherwise document order is the
    # source order and is not presented as independently inferred chronology.
    numbered = [s for s in steps if s["source_number"] is not None]
    if numbered and len(numbered) == len(steps):
        steps = sorted(steps, key=lambda s: (s["source_number"], s["start"]))
    labels = [u["label"] for u in units]
    edges = _flow_edges(flows, labels)
    digest_cache = {}
    def evidence_for(item):
        path = item["file"]
        digest_cache.setdefault(path, C.sha256_file(Path(path)))
        return C.evidence(path, "char:%d" % item["start"], item["quote"], digest_cache[path])
    unit_evidence = {u["label"]: evidence_for(u) for u in units}
    step_evidence = {id(s): evidence_for(s) for s in steps}
    for e in edges:
        e["evidence"] = evidence_for(e)

    unit_pos = {u["label"]: (55 + (i % 2) * 265, 150 + (i // 2) * 94) for i, u in enumerate(units)}
    left_height = 150 + ((len(units) + 1) // 2) * 94 + 35
    route_layout, y = [], 150
    omitted_steps = 0
    for i, step in enumerate(steps):
        lines = C.wrap_visual(step["text"], 64)
        visible = lines[:3]
        omitted = sum(len(line) for line in lines[3:])
        if omitted:
            omitted_steps += 1
            visible[-1] += " …"
        box_h = max(48, len(visible) * 18 + 24)
        route_layout.append((step, y, box_h, visible, omitted))
        y += box_h + 32
    height = max(850, left_height, y + 30)
    svg = [C.svg_root(1240, height, "Editable apparatus and technical route",
                      "Directed material flow is distinct from undirected physical connection; all steps retain evidence.")]
    svg.append(C.svg_layer("panel_labels", "分区与图例",
                           C.svg_text(310, 45, "装置连接 / 物料流向", 18) +
                           C.svg_text(925, 45, "技术路线（来源顺序）", 18) +
                           C.svg_line(60, 90, 105, 90, arrow=True, stroke="#dc2626") +
                           C.svg_text(115, 95, "explicit flow", 11, "start") +
                           C.svg_line(300, 90, 345, 90, stroke="#7c3aed", dash="6 4") +
                           C.svg_text(355, 95, "connection, direction unspecified", 11, "start")))
    for i, e in enumerate(edges):
        a, b = unit_pos.get(e["source"]), unit_pos.get(e["target"])
        if not a or not b:
            continue
        specified = e["direction"] == "forward"
        x1, y1, x2, y2 = _border(a, b)
        color = "#dc2626" if specified else "#7c3aed"
        body = C.svg_line(x1, y1, x2, y2, arrow=specified, stroke=color,
                          dash="" if specified else "6 4",
                          extra='data-flow-kind="%s" data-direction="%s"' % (e["kind"], e["direction"]))
        body += C.svg_text((x1 + x2) / 2, (y1 + y2) / 2 - 8,
                           e["trigger"] + ("" if specified else "（方向未注明）"), 11, fill=color)
        svg.append(C.svg_layer("flow_%d" % i, "物料流向" if specified else "物理连接_方向未定", body,
                               e["file"], 'data-source-entity="%s" data-target-entity="%s"' %
                               (C.esc(e["source"]), C.esc(e["target"]))))
    for i, u in enumerate(units):
        x, yy = unit_pos[u["label"]]
        lines = C.wrap_visual(u["label"], 28)[:2]
        body = C.svg_rect(x, yy, 230, 60, "#ffffff", "#334155") + \
               C.svg_multiline(x + 115, yy + (36 if len(lines) == 1 else 27), lines, 13, 19, "middle")
        svg.append(C.svg_layer("unit_%d" % i, "装置部件", body, u["file"], 'data-unit="%s"' % C.esc(u["label"])))
    route_arrows = []
    for i in range(1, len(route_layout)):
        prev_y, prev_h = route_layout[i - 1][1:3]
        route_arrows.append(C.svg_line(910, prev_y + prev_h, 910, route_layout[i][1], arrow=True, stroke="#334155"))
    svg.append(C.svg_layer("route_arrows", "步骤依赖_按来源顺序", "".join(route_arrows)))
    for i, (step, yy, box_h, lines, omitted) in enumerate(route_layout):
        number = step["source_number"] if step["source_number"] is not None else i + 1
        body = C.svg_rect(650, yy, 530, box_h, "#ffffff", "#2563eb") + \
               C.svg_text(668, yy + 23, str(number), 12, "start", "#2563eb", "bold") + \
               C.svg_multiline(700, yy + 23, lines, 12, 18, "start")
        if omitted:
            body += C.svg_text(1165, yy + box_h - 7, "+%d chars in manifest" % omitted, 9, "end", "#64748b")
        svg.append(C.svg_layer("step_%d" % i, "步骤顺序", body, step["file"], 'data-step-order="%d"' % (i + 1)))
    svg.append("</svg>\n")
    svg_text = "".join(svg)
    preview = C.save_svg(svg_text, out_dir, "apparatus_and_route")
    manifest = {"units": [{"label": u["label"], "evidence": unit_evidence[u["label"]]} for u in units],
                "steps": [{"order": i + 1, "source_number": s["source_number"], "text": s["text"],
                           "omitted_display_characters": omitted, "evidence": step_evidence[id(s)]}
                          for i, (s, yy, h, lines, omitted) in enumerate(route_layout)],
                "flow_edges": [{k: e[k] for k in ("source", "target", "trigger", "kind", "direction", "evidence")} for e in edges],
                "rejected_negated_connections": rejected, "layout_audit": preview["layout_audit"]}
    C.write_json(out_dir / "apparatus_route_manifest.json", manifest)
    result["sources"].extend(list(unit_evidence.values())[:20])
    result["sources"].extend(list(step_evidence.values())[:20])
    result["sources"].extend(e["evidence"] for e in edges[:20])
    result["changes"].append("connection/flow semantics separated; explicit step numbers and full source sentences retained")
    if not units and not steps:
        result["uncertainty"].append("no units or steps extracted; no diagram content asserted")
    if steps and len(steps) < 2:
        result["uncertainty"].append("fewer than two steps found; route order cannot be verified")
    if any(e["direction"] == "unspecified" for e in edges):
        result["uncertainty"].append("physical connections without direction drawn dashed with no arrowhead")
    if rejected:
        result["uncertainty"].append("%d negated flow/connection statement(s) excluded" % len(rejected))
    if omitted_steps:
        result["uncertainty"].append("%d step label(s) visually abbreviated; full text and omission counts are in manifest" % omitted_steps)
    if preview["preview_quality"] != "vector-accurate PDF + rendered PNG":
        result["uncertainty"].append(preview["preview_quality"])
    source_edit = C.preserve_svg_sources(ctx, result)
    source_numbers = [s["source_number"] for s in steps if s["source_number"] is not None]
    monotonic = all(a <= b for a, b in zip(source_numbers, source_numbers[1:])) if source_numbers else None
    connection_lines = re.findall(r'<line\b[^>]*data-flow-kind="connection"[^>]*/>', svg_text)
    flow_lines = re.findall(r'<line\b[^>]*data-flow-kind="flow"[^>]*/>', svg_text)
    result["self_check"] = {"units": len(units), "steps": len(steps), "flow_edges": len(edges),
                            "units_with_evidence": len(unit_evidence), "steps_with_evidence": len(step_evidence),
                            "step_order_monotonic": monotonic,
                            "connections_without_arrow": all("marker-end" not in line for line in connection_lines),
                            "flows_with_arrow": all("marker-end" in line for line in flow_lines),
                            "layout_ok": preview["layout_audit"]["ok"]}
    result["self_check"]["ok"] = bool(units or steps) and preview["layout_audit"]["ok"] and monotonic is not False
    return {"editable_source": preview["svg"], "exported_previews": preview["previews"] + source_edit.get("exported_previews", []),
            "apparatus_route_manifest": str(out_dir / "apparatus_route_manifest.json"), "evidence_map": manifest,
            "source_edit": source_edit,
            "output_format": "layered editable SVG with distinct flow/connection glyphs and numbered route; PDF/PNG previews"}
