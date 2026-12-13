"""Source-grounded slide planning, real deck selection and render verification."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import common as C
import pptx_util as X

CITE_RE = re.compile(r"(?P<label>(?:图|表|Fig(?:ure)?\.?|Table|Section|Sec\.?)\s*(?P<number>\d+(?:[.\-]\d+)*))", re.I)
KEYWORDS = {
    "question": ("问题", "背景", "目的", "挑战", "aim", "problem", "background", "motivation", "objective"),
    "method": ("方法", "方案", "采用", "构建", "策略", "method", "approach", "pipeline", "we propose"),
    "result": ("结果", "发现", "表明", "显示", "提高", "降低", "result", "we show", "achieve", "demonstrate"),
    "limitation": ("限制", "局限", "不足", "未来", "仍", "limitation", "future", "however", "caveat"),
    "conclusion": ("结论", "意义", "展望", "应用", "综上", "conclusion", "outlook", "significance", "in summary"),
}
ROLE_ORDER = ("question", "method", "result", "other", "limitation", "conclusion")


def _nested_value(obj, names):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in names and v not in (None, ""):
                return v
        for v in obj.values():
            found = _nested_value(v, names)
            if found not in (None, ""):
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _nested_value(v, names)
            if found not in (None, ""):
                return found
    return None


def brief_from(case: dict, task: str, result: dict) -> dict:
    """Read frozen brief fields; any fallback is explicitly marked as assumed."""
    raw_n = _nested_value(case, {"slide_count", "num_slides", "page_count", "slides"})
    try:
        slide_count = int(raw_n) if not isinstance(raw_n, (dict, list)) else None
    except (TypeError, ValueError):
        slide_count = None
    if slide_count is None:
        m = re.search(r"(?:共|不超过|至多|exactly|maximum|max)?\s*(\d{1,2})\s*(?:页|slides?)", task, re.I)
        slide_count = int(m.group(1)) if m else None
    if slide_count is None or not 2 <= slide_count <= 50:
        if slide_count is not None:
            result["uncertainty"].append("invalid/unsupported slide count %s; fallback used" % slide_count)
        slide_count = 8
        result["uncertainty"].append("slide_count_assumed=8 because no valid frozen value was found")
    raw_m = _nested_value(case, {"duration_min", "duration_minutes", "minutes", "presentation_minutes"})
    try:
        minutes = int(raw_m) if not isinstance(raw_m, (dict, list)) else None
    except (TypeError, ValueError):
        minutes = None
    if minutes is None:
        mm = re.search(r"(\d{1,3})\s*(?:分钟|min(?:utes)?\b)", task, re.I)
        minutes = int(mm.group(1)) if mm else None
    if minutes is None or minutes <= 0:
        minutes = 12
        result["uncertainty"].append("duration_min_assumed=12 because no valid frozen value was found")
    audience = _nested_value(case, {"audience", "target_audience", "listeners"})
    if not isinstance(audience, str) or not audience.strip():
        am = re.search(r"(?:听众|受众|audience)\s*[:：为]?\s*([^\n。；]{2,50})", task, re.I)
        audience = am.group(1).strip() if am else "unspecified"
    if audience == "unspecified":
        result["uncertainty"].append("audience not supplied; audience-neutral organization used")
    return {"slide_count": slide_count, "minutes": minutes, "audience": str(audience).strip()}


def _refs(text: str) -> list[dict]:
    return [{"label": m.group("label"), "number": m.group("number"),
             "kind": "table" if m.group("label").lower().startswith(("表", "table")) else
                     "section" if m.group("label").lower().startswith(("sec", "section")) else "figure"}
            for m in CITE_RE.finditer(text)]


def _kind(text: str) -> str:
    low = text.lower()
    return next((k for k, words in KEYWORDS.items() if any(w.lower() in low for w in words)), "other")


def sentences_from(materials: list[dict], exclude: set[str] | None = None) -> list[dict]:
    """Extract verbatim statements with page + character locators; PPT templates are excluded."""
    exclude = exclude or set(); out = []
    for m in materials:
        path = str(m.get("path", ""))
        if path in exclude or Path(path).suffix.lower() in {".pptx", ".ppt"}:
            continue
        if m.get("status") != "ok" or not m.get("text", "").strip():
            continue
        text = m["text"]; page = None; sha = C.sha256_file(Path(path))
        for lm in re.finditer(r"[^\n]*(?:\n|$)", text):
            raw = lm.group(0); line = raw.strip()
            pm = re.fullmatch(r"\[\[PAGE\s+(\d+)\]\]", line)
            if pm:
                page = int(pm.group(1)); continue
            if not line:
                continue
            # Keep decimals and abbreviations intact; split only unambiguous terminators.
            pieces = list(re.finditer(r".+?(?:[。！？!?]+|(?<!\d)(?<!\bFig)(?<!\bSec)(?<!\bEq)(?<!\bNo)(?<!\bet al)\.(?=\s|$)|$)", raw.strip(), re.S))
            cursor = 0
            for sm in pieces:
                sent = sm.group(0).strip()
                local = raw.find(sm.group(0), cursor)
                cursor = max(cursor, local + len(sm.group(0)))
                start = lm.start() + max(0, local) + (len(sm.group(0)) - len(sm.group(0).lstrip()))
                if len(sent) < 10 or sent.startswith("[["):
                    continue
                refs = _refs(sent)
                out.append({"text": sent, "source": path, "start": start, "page": page,
                            "locator": ("page:%s;" % page if page else "") + "char:%d" % start,
                            "quote": text[start:start + len(sent)], "refs": refs,
                            "citation": "; ".join(r["label"] for r in refs), "kind": _kind(sent), "sha": sha})
    return out


def score(sent: dict) -> float:
    base = {"result": 3.0, "conclusion": 2.4, "method": 2.0, "question": 1.8,
            "limitation": 1.6, "other": .4}[sent["kind"]]
    if re.search(r"\d+(?:\.\d+)?\s*(?:%|℃|nm|μm|mM|μM|倍|倍率)?", sent["text"]):
        base += .8
    base += min(1.2, .5 * len(sent.get("refs", [])))
    if len(sent["text"]) > 360:
        base -= .5
    base += float(sent.get("audience_bonus", 0))
    return round(base, 2)


def select(sentences: list[dict], budget: int, per_slide: int = 1) -> tuple[list[dict], list[dict]]:
    """Select one claim per body page and guarantee role coverage before extra results."""
    budget = max(0, budget); ranked = sorted(sentences, key=lambda s: (-score(s), s["source"], s["start"]))
    picked = []; seen = set()
    def take(s):
        key = re.sub(r"\s+", " ", s["text"])[:100]
        if key not in seen and len(picked) < budget:
            seen.add(key); picked.append(s); return True
        return False
    for role in ("question", "result", "conclusion", "method", "limitation"):
        candidate = next((s for s in ranked if s["kind"] == role), None)
        if candidate:
            take(candidate)
    for role in ("result", "method", "question", "other", "limitation", "conclusion"):
        for s in ranked:
            if len(picked) >= budget:
                break
            if s["kind"] == role:
                take(s)
    picked_set = {id(s) for s in picked}
    return picked, [s for s in sentences if id(s) not in picked_set]


def _chunks(text: str, width: int = 64, limit: int = 300) -> list[str]:
    shown = text if len(text) <= limit else text[:limit] + "…（完整原文见 evidence_map.json）"
    return [shown[i:i+width] for i in range(0, len(shown), width)][:5] or [""]


def plan(sentences: list[dict], n_slides: int, title: str = "Academic talk") -> tuple[list[dict], list[dict]]:
    groups = {k: [s for s in sentences if s["kind"] == k] for k in ROLE_ORDER}
    ordered = []
    for role in ROLE_ORDER:
        ordered.extend(groups[role])
    chosen = ordered[:max(0, n_slides-2)]
    slides = [{"title": title[:90], "bullets": ["依据输入材料组织；逐页证据见 evidence_map.json"],
               "role": "title", "evidence": [], "notes": "开场：交代报告目标、听众与时长；不要在封面复述正文。"}]
    next_roles = [s["kind"] for s in chosen[1:]] + ["conclusion"]
    for i, sent in enumerate(chosen):
        claim = sent["text"] if len(sent["text"]) <= 72 else sent["text"][:72] + "…"
        ev = {"source": sent["source"], "locator": sent["locator"], "quote": sent["quote"],
              "sha256": sent["sha"], "references": sent.get("refs", [])}
        notes = ("讲述任务：先指向本页证据，再解释它为何支持“%s”环节；不扩展原文未报告的因果或数值。"
                 "过渡：下一环节为 %s。复核：%s | %s") % (sent["kind"], next_roles[i], Path(sent["source"]).name, sent["locator"])
        slides.append({"title": claim, "bullets": _chunks(sent["text"]), "role": sent["kind"],
                       "claim": sent["text"], "citation": sent["citation"], "evidence": [ev], "notes": notes,
                       "source_label": Path(sent["source"]).name + " | " + sent["locator"] +
                                       ((" | " + sent["citation"]) if sent["citation"] else "")})
    while len(slides) < n_slides-1:
        slides.append({"title": "材料边界与待核验项", "bullets": ["输入中可定位的主张不足；本页不补造科研内容。"],
                       "role": "boundary", "evidence": [], "notes": "说明材料缺口与后续复核需求；不要把待核验项讲成结论。"})
    slides.append({"title": "证据、限制与结论边界", "bullets": ["结论强度以页级原文与图表证据为准。", "未提取或无法核验的内容已在 result.json 标注。"],
                   "role": "close", "evidence": [], "notes": "收束：回扣主问题并主动说明证据边界；随后进入问答。"})
    return slides[:n_slides], chosen


def outline(slides: list[dict]) -> str:
    lines = ["# Source-grounded deck outline", ""]
    for i, s in enumerate(slides, start=1):
        lines.append("## Page %d — %s" % (i, s["title"]))
        lines.append("- Role: " + s.get("role", ""))
        lines.extend("- " + b for b in s.get("bullets", []))
        if s.get("source_label"):
            lines.append("- Source: " + s["source_label"])
        if s.get("image_kind"):
            lines.append("- Visual evidence: %s (%s)" % (s.get("image"), s["image_kind"]))
        if s.get("allocated_min") is not None:
            lines.append("- Time: %.2f min" % s["allocated_min"])
        lines.append("- Speaker notes: " + s.get("notes", ""))
        for ev in s.get("evidence", []):
            lines.append("- Evidence: %s | %s | %s" % (ev["source"], ev["locator"], ev["quote"]))
        lines.append("")
    return "\n".join(lines)


def _walk_strings(obj, prefix=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_strings(v, str(k).lower())
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_strings(v, prefix)
    elif isinstance(obj, str):
        yield prefix, obj


def deck_roles(materials: list[dict], case: dict, task: str, prefer: str = "template") -> dict:
    decks = [Path(m["path"]) for m in materials if Path(m["path"]).suffix.lower() == ".pptx" and Path(m["path"]).is_file()]
    by_resolved = {str(p.resolve()).lower(): p for p in decks}
    explicit_template = None; explicit_start = None
    for key, value in _walk_strings(case):
        candidate = Path(value)
        matches = []
        if str(candidate.resolve()).lower() in by_resolved:
            matches = [by_resolved[str(candidate.resolve()).lower()]]
        else:
            matches = [p for p in decks if p.name.lower() == candidate.name.lower()]
        if not matches:
            continue
        if any(w in key for w in ("template", "模板", "theme", "master")):
            explicit_template = matches[0]
        if any(w in key for w in ("start", "starting", "source_deck", "input_deck", "original_deck", "draft_deck", "起始", "原稿")):
            explicit_start = matches[0]
    def hint(p, words):
        low = p.name.lower(); return any(w in low for w in words)
    template = explicit_template or next((p for p in decks if hint(p, ("template", "模板", "theme", "master"))), None)
    starting = explicit_start or next((p for p in decks if p != template and hint(p, ("start", "starting", "draft", "original", "deck", "起始", "原稿", "待编辑"))), None)
    remaining = [p for p in decks if p not in {template, starting}]
    if starting is None and remaining and (prefer == "start" or re.search(r"编辑|修改|起始|edit|revise|starting deck", task, re.I)):
        starting = remaining.pop(0)
    if template is None and remaining:
        template = remaining.pop(0)
    if template is None and starting is None and len(decks) == 1:
        if prefer == "start":
            starting = decks[0]
        else:
            template = decks[0]
    return {"template": template, "starting_deck": starting, "all": decks}


def find_template(materials: list[dict]) -> Path | None:
    return deck_roles(materials, {}, "")["template"]


def _render_pdf_page(pdf: Path, page: int, target: Path) -> tuple[Path | None, str]:
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        import fitz  # type: ignore
        with fitz.open(str(pdf)) as doc:
            if 1 <= page <= len(doc):
                pix = doc[page-1].get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False)
                pix.save(str(target)); return target, "PyMuPDF full source page"
    except Exception:
        pass
    exe = shutil.which("pdftoppm")
    if exe:
        try:
            proc = subprocess.run([exe, "-f", str(page), "-l", str(page), "-singlefile", "-png", "-r", "120", str(pdf), str(target.with_suffix(""))],
                                  capture_output=True, timeout=45)
            if proc.returncode == 0 and target.is_file():
                return target, "pdftoppm full source page"
        except Exception:
            pass
    return None, "no PDF page renderer available"


def attach_assets(slides: list[dict], materials: list[dict], work_dir: Path, result: dict) -> None:
    """Bind only real images; unmatched figure references get a labelled full PDF page."""
    images = {}
    for m in materials:
        p = Path(m.get("path", ""))
        if p.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"} or not p.is_file():
            continue
        match = re.search(r"(?:fig(?:ure)?[_ .-]*|图[_ .-]*)(\d+(?:[.\-]\d+)*)", p.stem, re.I)
        if match:
            images.setdefault(match.group(1), p)
    for i, slide in enumerate(slides, start=1):
        refs = [r for ev in slide.get("evidence", []) for r in ev.get("references", [])]
        figure = next((r for r in refs if r["kind"] == "figure"), None)
        if figure and figure["number"] in images:
            slide["image"] = str(images[figure["number"]]); slide["image_kind"] = "input image matched by figure filename"
            slide["image_source"] = str(images[figure["number"]]); continue
        ev = next((e for e in slide.get("evidence", []) if e.get("source", "").lower().endswith(".pdf") and e.get("locator", "").startswith("page:")), None)
        if ev:
            page = int(re.search(r"page:(\d+)", ev["locator"]).group(1)); source = Path(ev["source"])
            target = Path(work_dir) / "assets" / (hashlib.sha1(str(source).encode()).hexdigest()[:10] + "_p%d.png" % page)
            rendered, method = _render_pdf_page(source, page, target)
            if rendered:
                slide["image"] = str(rendered); slide["image_kind"] = "full PDF page evidence, not a figure crop"
                slide["image_source"] = str(source) + "#page=" + str(page)
            else:
                result["uncertainty"].append("slide %d has no visual asset: %s" % (i, method))
        elif figure:
            result["uncertainty"].append("slide %d cites %s but no matching input image/PDF page could be rendered" % (i, figure["label"]))


def write_deck(ctx, result, slides: list[dict], stem: str, use_template: bool = True) -> dict:
    out_dir = Path(ctx["out_dir"]); out_dir.mkdir(parents=True, exist_ok=True)
    prefer = ctx.get("deck_preference", "template")
    roles = deck_roles(ctx["materials"], ctx["case"], ctx["task"], prefer) if use_template else {"template": None, "starting_deck": None, "all": []}
    base = roles["starting_deck"] or roles["template"]
    if roles["starting_deck"] and roles["template"] and roles["starting_deck"] != roles["template"]:
        result["uncertainty"].append("both starting deck and separate template supplied; edited starting deck, did not claim a cross-deck theme merge")
    target = out_dir / (stem + ".pptx")
    if base:
        info = X.adapt_template(base, slides, target)
        result["changes"].append("edited real input %s; output sha256 differs and protected template parts were compared" % base.name)
        if info["warning"]:
            result["uncertainty"].append(info["warning"])
        mode = "starting_deck_edit" if roles["starting_deck"] else "template_adaptation"
    else:
        X.generate_minimal(slides, target)
        info = {"filled_slides": len(slides), "requested": len(slides), "warning": "no usable input deck/template"}
        mode = "minimal_ooxml_fallback"
        result["uncertainty"].append("no usable input pptx template/starting deck; used explicitly labelled minimal OOXML fallback; no input inheritance claimed")
    check = X.validate(target, len(slides)); layout = X.audit_layout(target, len(slides))
    for msg in check["errors"][:6]:
        result["uncertainty"].append("pptx structural check: " + msg)
    if layout["overflow_slides"] or layout["outside_slides"]:
        result["uncertainty"].append("layout risk: overflow=%s outside=%s; see layout_checks.json" % (layout["overflow_slides"], layout["outside_slides"]))
    outline_path = out_dir / (stem + "_outline.md"); outline_path.write_text(outline(slides), encoding="utf-8")
    previews, render = _render_preview(target, out_dir, stem)
    if not previews:
        result["uncertainty"].append("no real PDF/PNG preview produced; renderer unavailable or failed. Markdown is not a rendered preview")
    evidence = {"slides": slides, "deck_roles": {k: str(v) if isinstance(v, Path) else [str(x) for x in v] if isinstance(v, list) else v for k, v in roles.items()},
                "base_mode": mode, "template_inspection": X.inspect_template(base) if base else None,
                "adaptation": info, "pptx_check": check, "layout": layout, "render": render, "previews": previews}
    C.write_json(out_dir / "evidence_map.json", evidence); C.write_json(out_dir / "layout_checks.json", layout)
    C.write_json(out_dir / "render_report.json", render)
    preservation_ok = True if not base else not info.get("preservation", {}).get("missing") and not info.get("preservation", {}).get("changed")
    rendered_pages = render.get("pdf_pages", 0) or render.get("png_pages", 0)
    render_count_ok = rendered_pages == len(slides)
    ok = bool(check["ok"] and layout["ok"] and previews and render_count_ok and preservation_ok and len(slides) == check["slides"])
    result["self_check"].update({"pptx_exists": target.is_file(), "pptx_check_ok": check["ok"], "slides": check["slides"],
                                 "notes": check.get("notes", 0), "preview_count": len(previews), "rendered_pdf_pages": render.get("pdf_pages", 0),
                                 "rendered_png_pages": render.get("png_pages", 0), "render_page_count_ok": render_count_ok,
                                 "overflow_slides": layout["overflow_slides"],
                                 "base_mode": mode, "base_deck": str(base) if base else "", "template_preservation_ok": preservation_ok, "ok": ok})
    return {"pptx": str(target), "outline": str(outline_path), "previews": previews, "evidence": evidence, "template_info": info,
            "layout_checks": str(out_dir / "layout_checks.json"), "render_report": str(out_dir / "render_report.json")}


def _pdf_pages(pdf: Path) -> int:
    try:
        import fitz  # type: ignore
        with fitz.open(str(pdf)) as doc:
            return len(doc)
    except Exception:
        pass
    exe = shutil.which("pdfinfo")
    if exe:
        try:
            proc = subprocess.run([exe, str(pdf)], capture_output=True, timeout=20)
            m = re.search(rb"Pages:\s+(\d+)", proc.stdout)
            if proc.returncode == 0 and m:
                return int(m.group(1))
        except Exception:
            pass
    return 0


def _powerpoint_pdf(pptx: Path, pdf: Path, report: dict) -> bool:
    """Optional real Microsoft PowerPoint rendering on Windows; no new dependency."""
    candidates = [r"C:\Program Files\Microsoft Office\root\Office16\POWERPNT.EXE",
                  r"C:\Program Files (x86)\Microsoft Office\root\Office16\POWERPNT.EXE"]
    if os.environ.get("PG_DISABLE_POWERPOINT") == "1":
        return False
    shell = shutil.which("powershell") or shutil.which("pwsh")
    if not shell or not any(Path(p).is_file() for p in candidates):
        return False
    script = ("$ErrorActionPreference='Stop'; $app=$null; $deck=$null; try { "
              "$app=New-Object -ComObject PowerPoint.Application; "
              "$deck=$app.Presentations.Open($env:PG_RENDER_PPTX,$true,$false,$false); "
              "$deck.SaveAs($env:PG_RENDER_PDF,24); Write-Output 'POWERPOINT_PDF_OK' } "
              "finally { if ($deck -ne $null) { $deck.Close() }; if ($app -ne $null) { $app.Quit() } }")
    env = dict(os.environ, PG_RENDER_PPTX=str(pptx), PG_RENDER_PDF=str(pdf))
    try:
        proc = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", script], env=env,
                              capture_output=True, timeout=180)
        report["commands"].append({"command": ["PowerPoint.COM", "Open(ReadOnly)", "SaveAs(PDF)"],
                                   "returncode": proc.returncode, "stdout": proc.stdout.decode("utf-8", "replace")[-500:],
                                   "stderr": proc.stderr.decode("utf-8", "replace")[-1000:]})
        if proc.returncode == 0 and pdf.is_file() and pdf.stat().st_size > 100 and pdf.read_bytes()[:5] == b"%PDF-":
            report["renderer"] = "Microsoft PowerPoint COM (read-only source)"
            return True
    except Exception as exc:
        report["errors"].append("PowerPoint " + type(exc).__name__ + ": " + str(exc))
    return False


def _render_preview(pptx: Path, out_dir: Path, stem: str) -> tuple[list[str], dict]:
    """Use a real Office renderer, then rasterize that PDF; never synthesize previews."""
    report = {"renderer": "", "commands": [], "errors": [], "pdf_valid": False, "pdf_pages": 0, "png_pages": 0, "png_valid": False}
    executables = [shutil.which(x) for x in ("soffice", "libreoffice")]
    for candidate in ("/usr/bin/soffice", "/usr/bin/libreoffice", "/opt/libreoffice/program/soffice"):
        if Path(candidate).is_file():
            executables.append(candidate)
    pdf = out_dir / (stem + ".pdf")
    for exe in dict.fromkeys(x for x in executables if x):
        cmd = [exe, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(pptx)]
        try:
            proc = subprocess.run(cmd, capture_output=True, timeout=180)
            report["commands"].append({"command": cmd, "returncode": proc.returncode, "stderr": proc.stderr.decode("utf-8", "replace")[-1000:]})
            if proc.returncode == 0 and pdf.is_file() and pdf.stat().st_size > 100 and pdf.read_bytes()[:5] == b"%PDF-":
                report["renderer"] = exe; report["pdf_valid"] = True; report["pdf_pages"] = _pdf_pages(pdf); break
        except Exception as exc:
            report["errors"].append(type(exc).__name__ + ": " + str(exc))
    previews = []
    if not report["pdf_valid"] and _powerpoint_pdf(pptx, pdf, report):
        report["pdf_valid"] = True
        report["pdf_pages"] = _pdf_pages(pdf)
    if report["pdf_valid"]:
        previews.append(str(pdf)); preview_dir = out_dir / "previews"; preview_dir.mkdir(exist_ok=True)
        try:
            import fitz  # type: ignore
            with fitz.open(str(pdf)) as doc:
                for i, page in enumerate(doc, start=1):
                    target = preview_dir / (stem + "_%02d.png" % i)
                    page.get_pixmap(matrix=fitz.Matrix(1.2, 1.2), alpha=False).save(str(target))
        except Exception:
            exe = shutil.which("pdftoppm")
            if exe:
                try:
                    proc = subprocess.run([exe, "-png", "-r", "110", str(pdf), str(preview_dir / stem)], capture_output=True, timeout=180)
                    report["commands"].append({"command": [exe, "-png", "..."], "returncode": proc.returncode})
                except Exception as exc:
                    report["errors"].append(type(exc).__name__ + ": " + str(exc))
        pngs = sorted(preview_dir.glob(stem + "*.png"))
        valid = [p for p in pngs if p.stat().st_size > 100 and p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"]
        report["png_pages"] = len(valid); report["png_valid"] = bool(valid)
        previews.extend(str(p) for p in valid)
        if report["pdf_pages"] and report["pdf_pages"] != len(valid):
            report["errors"].append("PNG page count differs from PDF page count")
    return previews, report
