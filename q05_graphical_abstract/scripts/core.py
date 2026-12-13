"""Single-page graphical abstracts with bounded, source-verbatim text panels.

Question -> method -> result -> conclusion follows a serpentine reading order.
English cues use token boundaries, ambiguous result verbs require corroboration,
and text that cannot fit is visibly accounted for in the manifest rather than
silently clipped.  Missing blocks are shown as missing, never auto-written.
"""
from __future__ import annotations

import re
from pathlib import Path

import common as C

BLOCKS = [
    ("question", ("问题", "背景", "目的", "挑战", "旨在", "aim", "background", "problem", "question")),
    ("method", ("方法", "方案", "采用", "构建", "策略", "制备", "测量", "method", "approach", "we use")),
    ("result", ("结果", "发现", "表明", "显示", "提高", "降低", "result", "finding", "we show", "increase", "decrease")),
    ("conclusion", ("结论", "意义", "展望", "应用", "综上", "conclusion", "significance", "outlook")),
]
NUM_UNIT = re.compile(r"[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\s*(?:%|℃|°C|nm|μm|um|mM|μM|nM|mg|mL|h|min|s|keV|eV|MPa|倍|个|-fold)?")
STRONG = {"问题", "背景", "目的", "挑战", "旨在", "aim", "background", "problem", "question",
          "方法", "方案", "采用", "method", "approach", "we use", "结果", "发现", "表明", "显示",
          "result", "finding", "we show", "结论", "意义", "展望", "综上", "conclusion", "significance", "outlook"}


def _has_cue(sentence, cue):
    if re.fullmatch(r"[A-Za-z ]+", cue):
        return bool(re.search(r"(?<![A-Za-z])" + re.escape(cue) + r"(?![A-Za-z])", sentence, re.I))
    return cue in sentence


def _blocks(text):
    sentences = C.sentence_spans(text)
    found = {name: [] for name, _ in BLOCKS}
    for pos, raw in sentences:
        sent = raw.strip()
        if len(sent) < 8 or sent.startswith("[[PAGE"):
            continue
        scores = {name: 0 for name, _ in BLOCKS}
        for name, words in BLOCKS:
            for word in words:
                if _has_cue(sent, word):
                    scores[name] = max(scores[name], 3 if word in STRONG else 1)
        numbers = NUM_UNIT.findall(sent)
        # Bare increase/decrease/application terms are weak.  A result needs a
        # strong result cue or an actual numeric/comparative observation.
        if scores["result"] == 1 and not any(n.strip() for n in numbers):
            scores["result"] = 0
        best = max(scores.values())
        if best == 0:
            continue
        winners = [name for name, score in scores.items() if score == best]
        if len(winners) > 1:
            # Resolve ties by the first explicit cue: an aim that mentions its
            # method remains an aim; a conclusion saying “该方法” remains a conclusion.
            def first_cue(name):
                positions = []
                for word in dict(BLOCKS)[name]:
                    match = re.search(r"(?<![A-Za-z])" + re.escape(word) + r"(?![A-Za-z])", sent, re.I) \
                        if re.fullmatch(r"[A-Za-z ]+", word) else (re.search(re.escape(word), sent) if word in sent else None)
                    if match:
                        positions.append(match.start())
                return min(positions, default=10 ** 9)
            name = min(winners, key=first_cue)
        else:
            name = winners[0]
        found[name].append({"text": sent, "start": pos, "quote": raw,
                            "numbers": [n for n in numbers if n.strip()],
                            "matched_cues": [w for w in dict(BLOCKS)[name] if _has_cue(sent, w)]})
    return found


def _block_lines(items, max_lines=8):
    lines, source_counts = [], []
    for item in items:
        wrapped = C.wrap_visual(item["text"], 62)
        lines.append("• " + wrapped[0])
        source_counts.append(len(wrapped[0]))
        for segment in wrapped[1:]:
            lines.append(segment)
            source_counts.append(len(segment))
    source_total = sum(len(item["text"]) for item in items)
    if len(lines) <= max_lines:
        return lines, 0
    visible = lines[:max_lines - 1]
    omitted = max(0, source_total - sum(source_counts[:max_lines - 1]))
    notice = "… %d source characters not displayed; see block_manifest.json" % omitted
    return visible + [notice], omitted


def build(ctx, result):
    out_dir = Path(ctx["out_dir"])
    merged = {name: [] for name, _ in BLOCKS}
    for m in ctx["materials"]:
        if m.get("status") != "ok" or not m.get("text", "").strip() or Path(m["path"]).suffix.lower() == ".svg":
            continue
        digest = C.sha256_file(Path(m["path"]))
        for name, items in _blocks(m["text"]).items():
            for item in items:
                item["file"] = m["path"]
                item["sha"] = digest
                merged[name].append(item)
    coverage = {name: len(items) for name, items in merged.items()}
    for name, count in coverage.items():
        if not count:
            result["uncertainty"].append("%s block not stated in readable source; no replacement prose was invented" % name)

    cell_w, cell_h = 530, 280
    anchors = {"question": (60, 100), "method": (650, 100),
               "result": (650, 450), "conclusion": (60, 450)}
    svg = [C.svg_root(1240, 820, "Editable graphical abstract",
                      "Serpentine order: question, method, result, conclusion. Full source text remains in manifest.")]
    svg.append(C.svg_text(620, 48, "GRAPHICAL ABSTRACT", 24, "middle", "#0f172a", "bold"))
    blocks_manifest, total_omitted = {}, 0
    headings = {"question": "1  QUESTION / 研究问题", "method": "2  METHOD / 方法",
                "result": "3  RESULT / 核心结果", "conclusion": "4  CONCLUSION / 结论"}
    for i, (name, words) in enumerate(BLOCKS):
        x, y = anchors[name]
        # At most two source statements per panel; additional statements are
        # explicitly counted rather than disappearing without a record.
        items = merged[name][:2]
        omitted_items = max(0, len(merged[name]) - len(items))
        lines, omitted_chars = _block_lines(items)
        omitted_chars += sum(len(it["text"]) for it in merged[name][2:])
        total_omitted += omitted_chars
        color = ["#2563eb", "#059669", "#dc2626", "#7c3aed"][i]
        body = C.svg_rect(x, y, cell_w, cell_h, "#f8fafc", color, 10) + \
               C.svg_text(x + 18, y + 34, headings[name], 16, "start", color, "bold")
        if not items:
            body += C.svg_text(x + 18, y + 78, "Not stated in readable source", 14, "start", "#64748b")
        else:
            for j, line in enumerate(lines):
                is_notice = line.startswith("… ") and "block_manifest" in line
                body += C.svg_text(x + 18, y + 68 + j * 24, line, 11 if is_notice else 13,
                                   "start", "#64748b" if is_notice else "#0f172a")
        source = items[0]["file"] if items else ""
        full_text = "\n".join(it["text"] for it in items)
        svg.append(C.svg_layer("block_" + name, "图形摘要_" + name, body, source,
                               'data-block="%s" data-full-text="%s"' % (name, C.esc(full_text))))
        blocks_manifest[name] = {
            "items": [{"text": it["text"], "source": it["file"], "sha256": it["sha"],
                       "locator": "char:%d" % it["start"], "quote": it["quote"],
                       "matched_cues": it["matched_cues"], "numbers": it["numbers"]} for it in items],
            "available_source_items": len(merged[name]), "omitted_source_items": omitted_items,
            "omitted_display_characters": omitted_chars, "displayed_lines": len(lines),
        }
    # Serpentine narrative: Q -> M (right), M -> R (down), R -> C (left).
    links = (C.svg_line(590, 240, 650, 240, arrow=True, stroke="#334155", extra='data-reading-edge="question-to-method"') +
             C.svg_line(915, 380, 915, 450, arrow=True, stroke="#334155", extra='data-reading-edge="method-to-result"') +
             C.svg_line(650, 590, 590, 590, arrow=True, stroke="#334155", extra='data-reading-edge="result-to-conclusion"'))
    svg.append(C.svg_layer("narrative_links", "叙事顺序_问题方法结果结论", links))
    svg.append(C.svg_text(620, 785, "Full quotations, source locations and display omissions: block_manifest.json", 11, "middle", "#64748b"))
    svg.append("</svg>\n")
    svg_text = "".join(svg)
    preview = C.save_svg(svg_text, out_dir, "graphical_abstract")
    blocks_manifest["layout_audit"] = preview["layout_audit"]
    blocks_manifest["reading_order"] = [name for name, _ in BLOCKS]
    C.write_json(out_dir / "block_manifest.json", blocks_manifest)
    for name, items in merged.items():
        for item in items[:2]:
            result["sources"].append(C.evidence(item["file"], "char:%d" % item["start"], item["quote"], item["sha"]))
    result["changes"].append("bounded four-block mapping, token-bounded cues and corrected serpentine narrative links applied")
    if total_omitted:
        result["uncertainty"].append("%d source characters not displayed on canvas; visible notice and full manifest preserve them" % total_omitted)
    if preview["preview_quality"] != "vector-accurate PDF + rendered PNG":
        result["uncertainty"].append(preview["preview_quality"])
    source_edit = C.preserve_svg_sources(ctx, result)
    result["self_check"] = {"block_coverage": coverage, "blocks_nonempty": sum(1 for v in coverage.values() if v),
                            "numbers_captured_verbatim": sum(len(it["numbers"]) for items in merged.values() for it in items),
                            "omitted_display_characters": total_omitted,
                            "max_displayed_lines": max((v["displayed_lines"] for v in blocks_manifest.values() if isinstance(v, dict) and "displayed_lines" in v), default=0),
                            "reading_order_correct": all('data-reading-edge="%s"' % edge in svg_text for edge in
                                ("question-to-method", "method-to-result", "result-to-conclusion")),
                            "layout_ok": preview["layout_audit"]["ok"]}
    result["self_check"]["ok"] = result["self_check"]["blocks_nonempty"] > 0 and \
        result["self_check"]["max_displayed_lines"] <= 8 and result["self_check"]["reading_order_correct"] and \
        result["self_check"]["layout_ok"]
    return {"editable_source": preview["svg"], "exported_previews": preview["previews"] + source_edit.get("exported_previews", []),
            "block_manifest": str(out_dir / "block_manifest.json"), "evidence_map": blocks_manifest,
            "source_edit": source_edit,
            "output_format": "single-page editable SVG with four bounded source-linked blocks and real PDF/PNG previews"}
