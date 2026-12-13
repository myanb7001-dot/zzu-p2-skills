"""Source-value charts with signed bars, explicit missing cells and real errors.

Only source values are encoded.  Numeric columns may contain blanks/NA; missing
cells never become zero.  SD/SEM/error columns are uncertainties (not series),
while CI lower/upper columns are absolute bounds.  Ambiguous associations are
left undrawn and reported.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import common as C

UNIT_PAT = re.compile(r"\(([^()]*)\)|\[([^\[\]]*)\]|（([^（）]*)）")
PALETTE = ["#2563eb", "#dc2626", "#059669", "#d97706", "#7c3aed"]


def _tables(ctx):
    tables = []
    for m in ctx["materials"]:
        if m.get("status") != "ok":
            continue
        sha = C.sha256_file(Path(m["path"]))
        if m.get("tables"):
            for tab in m["tables"]:
                rows = tab.get("rows", [])
                width = max((len(r) for r in rows), default=0)
                if len(rows) >= 2 and width >= 2:
                    tables.append({"file": m["path"], "sheet": tab.get("sheet", ""),
                                   "rows": [list(r) + [""] * (width - len(r)) for r in rows], "sha": sha})
            continue
        if not m.get("text", "").strip():
            continue
        rows = C.parse_delimited(m["text"])
        if len(rows) < 2:
            continue
        width = max(len(r) for r in rows)
        if width >= 2:
            tables.append({"file": m["path"], "sheet": "",
                           "rows": [r + [""] * (width - len(r)) for r in rows], "sha": sha})
    if not tables:
        ctx["result"]["uncertainty"].append(
            "no delimited source table or readable XLSX sheet found; no chart values asserted")
    return tables


def _unit(header: str) -> str:
    for m in UNIT_PAT.finditer(header or ""):
        text = next(g for g in m.groups() if g)
        if re.search(r"\d|[a-zA-Zµμ°%]", text):
            return text.strip()
    return ""


def _number(raw):
    text = str(raw if raw is not None else "").strip()
    if text.lower() in C.MISSING_TOKENS:
        return None, "missing"
    try:
        value = float(text.replace(",", ""))
        if not math.isfinite(value):
            return None, "nonfinite"
        return value, "ok"
    except (ValueError, TypeError):
        return None, "nonnumeric"


def _header_without_unit(header):
    return UNIT_PAT.sub("", str(header or "")).strip()


def _error_kind(header):
    """Header semantics use token boundaries: 'dose' and 'response' are not SE."""
    h = _header_without_unit(header).strip().lower()
    compact = re.sub(r"[\s_\-]+", "", h)
    ci = bool(re.search(r"(?:\bci\b|confidence\s*interval|置信区间)", h)) or "ci" in compact
    side = ""
    if re.search(r"(?:^|[\s_\-])(lower|low|lo)(?:$|[\s_\-])|下限", h):
        side = "lower"
    elif re.search(r"(?:^|[\s_\-])(upper|up|hi|high)(?:$|[\s_\-])|上限", h):
        side = "upper"
    if ci and side:
        return "ci_" + side
    if re.search(r"(?:^|[\s_\-])(sd|std)(?:$|[\s_\-])|标准差|standard\s+deviation", h):
        return "sd_lower" if side == "lower" else ("sd_upper" if side == "upper" else "sd")
    if re.search(r"(?:^|[\s_\-])(sem|se)(?:$|[\s_\-])|标准误|standard\s+error", h):
        return "sem_lower" if side == "lower" else ("sem_upper" if side == "upper" else "sem")
    if re.search(r"(?:^|[\s_\-])(err|error)(?:$|[\s_\-])|误差", h):
        return "error_lower" if side == "lower" else ("error_upper" if side == "upper" else "error")
    return ""


def _base_header(header):
    h = _header_without_unit(header).lower()
    h = re.sub(r"standard\s+(?:deviation|error)|confidence\s*interval|标准差|标准误|置信区间|误差|平均值|均值", " ", h)
    h = re.sub(r"(?:^|[\s_\-])(sd|std|sem|se|err|error|mean|avg|average|value|ci|lower|upper|low|high|lo|hi|\d+%?)(?=$|[\s_\-])", " ", h)
    return re.sub(r"[\s_\-]+", "", h)


def _parse_rows(table, result=None):
    rows = table["rows"]
    header = [str(x).strip() for x in rows[0]]
    numeric_cols = []
    for ci in range(len(header)):
        states = [_number(r[ci] if ci < len(r) else "")[1] for r in rows[1:]]
        if any(s == "ok" for s in states):
            numeric_cols.append(ci)
            bad = sum(s in {"nonnumeric", "nonfinite"} for s in states)
            if bad and result is not None:
                result["uncertainty"].append("%s column %s: %d invalid numeric cell(s) left undrawn" %
                                             (table["file"], header[ci] or ci + 1, bad))
    text_cols = [ci for ci in range(len(header)) if ci not in numeric_cols and
                 any((r[ci] if ci < len(r) else "").strip() for r in rows[1:])]
    series = []
    for ci in numeric_cols:
        kind = _error_kind(header[ci])
        series.append({"col": ci, "label": header[ci] or "column_%d" % (ci + 1),
                       "unit": _unit(header[ci]), "is_error": bool(kind),
                       "error_kind": kind, "base": _base_header(header[ci]), "errors": []})
    data = []
    for ri, row in enumerate(rows[1:], start=2):
        label = row[text_cols[0]] if text_cols else "row_%d" % ri
        rec = {"row": ri, "label": str(label), "values": {}, "raw": {}, "states": {}}
        for s in series:
            raw = row[s["col"]] if s["col"] < len(row) else ""
            value, state = _number(raw)
            rec["raw"][s["col"]] = str(raw)
            rec["states"][s["col"]] = state
            if value is not None:
                rec["values"][s["col"]] = value
        data.append(rec)
    return header, series, data, text_cols


def _associate_errors(series, table, result):
    values = [s for s in series if not s["is_error"]]
    errors = [s for s in series if s["is_error"]]
    for error in errors:
        candidates = [v for v in values if v["base"] == error["base"] and v["base"]]
        if not candidates and len(values) == 1:
            candidates = values
        if not candidates:
            # Adjacent mean/error pairs are common, but only exact base matches
            # or a sole value series are safe enough to associate automatically.
            result["uncertainty"].append("%s: error column %r has no unambiguous value column; no error bar drawn" %
                                         (table["file"], error["label"]))
            continue
        if len(candidates) > 1:
            result["uncertainty"].append("%s: error column %r matches multiple value columns; no error bar drawn" %
                                         (table["file"], error["label"]))
            continue
        value = candidates[0]
        if error["unit"] and value["unit"] and error["unit"] != value["unit"]:
            result["uncertainty"].append("%s: error/value unit mismatch (%s vs %s); error left undrawn" %
                                         (table["file"], error["unit"], value["unit"]))
            continue
        value["errors"].append(error)
        error["associated_value"] = value["label"]


def _error_interval(rec, value, error, table, result):
    """Return (absolute lower, absolute upper, description) or None."""
    kind = error["error_kind"]
    raw = rec["values"].get(error["col"])
    if kind.startswith("ci_"):
        return None  # a CI needs both absolute bounds; handled as a pair below
    if rec["states"].get(error["col"]) == "missing":
        return None
    if raw is None:
        return None
    v = rec["values"].get(value["col"])
    if v is None:
        return None
    if kind.endswith("_lower") or kind.endswith("_upper"):
        if raw < 0:
            result["uncertainty"].append("%s row %d: negative asymmetric error in %s left undrawn" %
                                         (table["file"], rec["row"], error["label"]))
            return None
        return None  # paired below
    if raw < 0:
        result["uncertainty"].append("%s row %d: negative error magnitude in %s left undrawn" %
                                     (table["file"], rec["row"], error["label"]))
        return None
    return v - raw, v + raw, error["error_kind"]


def _paired_interval(rec, value, errors, table, result):
    """CI bounds are absolute; asymmetric errors are distances from the value."""
    v = rec["values"].get(value["col"])
    if v is None:
        return None
    for prefix in ("ci", "sd", "sem", "error"):
        lo = next((e for e in errors if e["error_kind"] == prefix + "_lower"), None)
        hi = next((e for e in errors if e["error_kind"] == prefix + "_upper"), None)
        if not lo and not hi:
            continue
        if not lo or not hi:
            result["uncertainty"].append("%s row %d: incomplete %s lower/upper pair left undrawn" %
                                         (table["file"], rec["row"], prefix))
            continue
        a, b = rec["values"].get(lo["col"]), rec["values"].get(hi["col"])
        if a is None or b is None:
            continue
        if prefix == "ci":
            lower, upper = a, b
        else:
            if a < 0 or b < 0:
                result["uncertainty"].append("%s row %d: negative asymmetric error left undrawn" %
                                             (table["file"], rec["row"]))
                continue
            lower, upper = v - a, v + b
        if lower > upper:
            result["uncertainty"].append("%s row %d: lower bound exceeds upper bound; left undrawn" %
                                         (table["file"], rec["row"]))
            continue
        if prefix == "ci" and not lower <= v <= upper:
            result["uncertainty"].append("%s row %d: value lies outside supplied CI; original bounds retained" %
                                         (table["file"], rec["row"]))
        return lower, upper, prefix + ("_ci_absolute" if prefix == "ci" else "_asymmetric")
    return None


def _intervals(rec, value, table, result):
    intervals = []
    for error in value["errors"]:
        if error["error_kind"].endswith("_lower") or error["error_kind"].endswith("_upper"):
            continue
        interval = _error_interval(rec, value, error, table, result)
        if interval:
            intervals.append((interval, [error]))
    paired = _paired_interval(rec, value, value["errors"], table, result)
    if paired:
        related = [e for e in value["errors"] if e["error_kind"].startswith(paired[2].split("_")[0])]
        intervals.append((paired, related))
    return intervals


def _fmt(v):
    return ("%.6g" % v)


def _render_chart(table, values, data, ti, unit, out_dir, result):
    n = len(data)
    width = max(1050, min(1800, 260 + n * 95))
    height = 820
    left, right, top, bottom = 105, width - 275, 125, 650
    plot_w, plot_h = right - left, bottom - top
    group_w = plot_w / max(n, 1)
    bar_w = max(3.0, min(48.0, (group_w - 14) / max(len(values), 1)))
    all_intervals = {}
    domain = [0.0]
    for rec in data:
        for value in values:
            v = rec["values"].get(value["col"])
            if v is not None:
                domain.append(v)
            intervals = _intervals(rec, value, table, result)
            all_intervals[(rec["row"], value["col"])] = intervals
            for (lo, hi, _), _ in intervals:
                domain.extend([lo, hi])
    lo, hi = min(domain), max(domain)
    if lo == hi:
        lo, hi = lo - 1.0, hi + 1.0
    elif hi - lo < 1e-12:
        lo, hi = lo - 0.5, hi + 0.5
    def sy(v):
        return bottom - (v - lo) / (hi - lo) * plot_h
    baseline = sy(0.0)
    svg = [C.svg_root(width, height, "Editable source-bound data chart",
                      "Signed values share a zero baseline; blanks are NA; errors retain their source semantics.")]
    ticks = sorted(set([lo, hi, 0.0] + [lo + (hi - lo) * i / 5 for i in range(6)]))
    axes = [C.svg_line(left, baseline, right, baseline, stroke="#334155",
                       extra='data-role="zero-baseline" data-value="0"'),
            C.svg_line(left, top, left, bottom)]
    for tick in ticks:
        y = sy(tick)
        axes += [C.svg_line(left - 6, y, left, y),
                 C.svg_text(left - 10, y + 4, _fmt(tick), 11, "end")]
    svg.append(C.svg_layer("axes", "坐标轴_零基线", "".join(axes)))
    marks, labels, legend, mappings = [], [], [], []
    present_expected = 0
    missing_count = negative_count = zero_count = error_count = 0
    for si, value in enumerate(values):
        color = PALETTE[si % len(PALETTE)]
        legend_lines = C.wrap_visual(value["label"], 30)
        legend_omitted = sum(len(line) for line in legend_lines[2:])
        visible_legend = legend_lines[:2]
        if legend_omitted:
            visible_legend[-1] += "…"
            result["uncertainty"].append("legend label abbreviated on canvas; full label retained in mapping: %s" % value["label"])
        legend.append(C.svg_rect(right + 35, 125 + si * 54, 18, 14, color, color, 2) +
                      C.svg_multiline(right + 62, 134 + si * 54, visible_legend, 12, 16, "start"))
        for ri, rec in enumerate(data):
            x = left + ri * group_w + (group_w - len(values) * bar_w) / 2 + si * bar_w
            center = x + bar_w / 2
            locator = "sheet:%s row:%d col:%d (%s)" % (table.get("sheet") or "-", rec["row"], value["col"] + 1, value["label"])
            v = rec["values"].get(value["col"])
            if v is None:
                missing_count += 1
                marks.append(C.svg_text(center, baseline - 8, "NA", 11,
                                        extra='data-role="missing" data-source="%s" data-locator="%s"' %
                                              (C.esc(table["file"]), C.esc(locator))))
                mappings.append({"role": "missing", "source": table["file"], "locator": locator,
                                 "raw": rec["raw"].get(value["col"]), "state": rec["states"].get(value["col"])})
                continue
            present_expected += 1
            negative_count += int(v < 0)
            zero_count += int(v == 0)
            attrs = ('data-role="value" data-value="%s" data-source="%s" data-locator="%s"' %
                     (_fmt(v), C.esc(table["file"]), C.esc(locator)))
            if v == 0:
                marks.append(C.svg_line(x, baseline, x + bar_w, baseline, stroke=color, extra=attrs + ' data-zero="true"'))
            else:
                y_value = sy(v)
                y = min(y_value, baseline)
                h = abs(y_value - baseline)
                marks.append(C.svg_rect(x, y, bar_w, h, color, color, 0, attrs))
            mappings.append({"role": "value", "source": table["file"], "locator": locator,
                             "raw": rec["raw"].get(value["col"]), "value": v,
                             "column": value["label"], "unit": value["unit"]})
            for (lower, upper, semantics), error_series in all_intervals.get((rec["row"], value["col"]), []):
                yl, yu = sy(lower), sy(upper)
                cap = max(3.0, bar_w * 0.35)
                err_attrs = ('data-role="error" data-error-kind="%s" data-lower="%s" data-upper="%s" data-source="%s" data-locator="%s"' %
                             (semantics, _fmt(lower), _fmt(upper), C.esc(table["file"]), C.esc(locator)))
                marks.append(C.svg_line(center, yl, center, yu, stroke="#0f172a", extra=err_attrs) +
                             C.svg_line(center - cap, yu, center + cap, yu, stroke="#0f172a") +
                             C.svg_line(center - cap, yl, center + cap, yl, stroke="#0f172a"))
                error_count += 1
                mappings.append({"role": "error", "source": table["file"], "locator": locator,
                                 "semantics": semantics, "lower": lower, "upper": upper,
                                 "error_columns": [e["label"] for e in error_series]})
    for ri, rec in enumerate(data):
        x = left + (ri + 0.5) * group_w
        lines = C.wrap_visual(rec["label"], max(8, group_w / 7.0))
        omitted = sum(len(x) for x in lines[2:])
        visible = lines[:2]
        if omitted:
            visible[-1] = visible[-1] + "…"
        labels.append(C.svg_multiline(x, 680, visible, 12, 17, "middle",
                                      extra='data-source="%s" data-locator="row:%d"' %
                                            (C.esc(table["file"]), rec["row"])))
        mappings.append({"role": "category", "source": table["file"], "row": rec["row"],
                         "label": rec["label"], "omitted_display_characters": omitted})
    svg.append(C.svg_layer("marks", "数据图元_带符号与误差", "".join(marks)))
    svg.append(C.svg_layer("labels", "分类标签", "".join(labels)))
    svg.append(C.svg_layer("legend", "图例_仅值系列", "".join(legend)))
    svg.append(C.svg_layer("title", "标题与单位",
                           C.svg_text(width / 2, 45, "Source-bound chart %d" % ti, 20) +
                           C.svg_text(left, 85, "Value" + (" (%s)" % unit if unit else " (unit not stated)"), 13, "start") +
                           C.svg_text(right, 85, "Errors: supplied SD/SEM/error magnitude or absolute CI bounds", 11, "end")))
    svg.append("</svg>\n")
    svg_text = "".join(svg)
    preview = C.save_svg(svg_text, out_dir, "source_value_chart_%d" % ti)
    actual = svg_text.count('data-role="value"')
    check = {"table": table["file"], "sheet": table.get("sheet", ""), "rows": n,
             "series": len(values), "expected_present_value_marks": present_expected,
             "actual_value_marks": actual, "missing_value_cells": missing_count,
             "negative_values": negative_count, "zero_values": zero_count,
             "zero_baseline_y": baseline, "error_bars": error_count,
             "legend_entries": len(values), "source_digest": table["sha"], "unit": unit,
             "layout_audit": preview["layout_audit"], "preview_quality": preview["preview_quality"]}
    C.write_json(out_dir / ("chart_check_%d.json" % ti), check)
    C.write_json(out_dir / ("source_mapping_%d.json" % ti), mappings)
    result["sources"].append(C.evidence(table["file"], "sheet:%s header + data rows" % (table.get("sheet") or "-"),
                                        " | ".join(str(x) for x in table["rows"][0]), table["sha"]))
    if actual != present_expected:
        result["uncertainty"].append("%s: rendered value marks %d != present source values %d" %
                                     (table["file"], actual, present_expected))
    if missing_count:
        result["uncertainty"].append("%s: %d missing/invalid value cell(s) shown as NA, never coerced to zero" %
                                     (table["file"], missing_count))
    if preview["preview_quality"] != "vector-accurate PDF + rendered PNG":
        result["uncertainty"].append(preview["preview_quality"])
    return {"svg": preview["svg"], "previews": preview["previews"], "check": check,
            "mapping": mappings, "svg_text": svg_text}


def build(ctx, result):
    out_dir = Path(ctx["out_dir"])
    tables = _tables(ctx)
    charts = []
    ti = 0
    for table in tables:
        header, series, data, text_cols = _parse_rows(table, result)
        if len(data) > 200:
            result["uncertainty"].append("%s: only first 200 rows rendered; remainder retained in source, not silently charted" % table["file"])
            data = data[:200]
        _associate_errors(series, table, result)
        values = [s for s in series if not s["is_error"]]
        if not values or not data:
            result["uncertainty"].append("%s: no numeric value series, chart skipped" % table["file"])
            continue
        # Never place incompatible units on one numeric axis.
        groups = {}
        for value in values:
            groups.setdefault(value["unit"], []).append(value)
        if len(groups) > 1:
            result["changes"].append("%s: split value columns into separate charts by unit" % table["file"])
        for unit, unit_values in groups.items():
            if len(unit_values) > 12:
                result["uncertainty"].append("%s unit %s: only first 12 value series rendered" % (table["file"], unit or "unspecified"))
                unit_values = unit_values[:12]
            # Paginate instead of squeezing hundreds of overlapping bars into
            # one fixed canvas. Source row numbers remain unchanged in mappings.
            per_chart = max(5, min(40, int(1250 / max(60, len(unit_values) * 9))))
            for start in range(0, len(data), per_chart):
                ti += 1
                charts.append(_render_chart(table, unit_values, data[start:start + per_chart], ti, unit, out_dir, result))
            if len(data) > per_chart:
                result["changes"].append("%s unit %s: paginated %d rows into readable charts without changing source rows" %
                                         (table["file"], unit or "unspecified", len(data)))
        result["changes"].append("%s: row/column/raw-value mapping recorded; error columns excluded from value legend" % table["file"])
    if not charts:
        result["uncertainty"].append("no chart was generated; deliverable is a partial diagnostic only")
    source_edit = C.preserve_svg_sources(ctx, result)
    result["self_check"] = {
        "tables": len(tables), "charts": len(charts),
        "all_present_values_rendered": all(c["check"]["actual_value_marks"] == c["check"]["expected_present_value_marks"] for c in charts),
        "all_marks_have_locator": all(c["svg_text"].count('data-role="value"') == c["svg_text"].count('data-role="value" data-value=') for c in charts),
        "signed_baseline_present": all('data-role="zero-baseline"' in c["svg_text"] for c in charts),
        "layout_ok": all(c["check"]["layout_audit"]["ok"] for c in charts),
        "source_edit_files": len(source_edit.get("files", [])),
    }
    result["self_check"]["ok"] = bool(charts) and all(result["self_check"][k] for k in
        ("all_present_values_rendered", "all_marks_have_locator", "signed_baseline_present", "layout_ok"))
    previews = [p for c in charts for p in c["previews"]] + source_edit.get("exported_previews", [])
    return {"editable_source": charts[0]["svg"] if charts else (source_edit.get("files", [{}])[0].get("editable_source", "") if source_edit.get("files") else ""),
            "exported_previews": previews,
            "chart_checks": [c["check"] for c in charts],
            "source_column_mapping": [{"chart": i + 1, "marks": c["mapping"]} for i, c in enumerate(charts)],
            "source_edit": source_edit,
            "evidence_map": [str(out_dir / ("source_mapping_%d.json" % (i + 1))) for i in range(len(charts))],
            "output_format": "layered editable SVG; signed bars, NA missing cells, semantic error bars; real PDF/PNG when exporters available"}
