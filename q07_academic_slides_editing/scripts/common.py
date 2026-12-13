"""Shared stdlib-first helpers for the ZZU P2 skill drafts.

Design constraints (from the official runtime contract):
- Never invent source content. Text is only read from files under /input.
- result.json must carry case_id and every field of the original output_contract.
- Honest status / sources / uncertainty / change records are mandatory.
- Budget: 900 s, 64 model requests; resources <= 50 UTF-8 text files, 2 MB total.
Optional libraries (fitz, cairosvg, python-pptx, PIL) are used when present;
absence is reported as uncertainty, never silently faked.
"""
from __future__ import annotations

import csv
import hashlib
import html
import json
import os
import re
import subprocess
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

INPUT_DIR = Path(os.environ.get("PG_INPUT_DIR", "/input"))
OUTPUT_DIR = Path(os.environ.get("PG_OUTPUT_DIR", "/app/output"))
WORK_DIR = Path(os.environ.get("PG_WORK_DIR", "/app/work"))
STARTED = time.time()
BUDGET_S = 900

TEXT_EXT = {".txt", ".md", ".markdown", ".json", ".csv", ".tsv", ".yaml", ".yml", ".jsonl"}


def log(msg: str) -> None:
    print("[skill] " + str(msg), flush=True)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def elapsed() -> float:
    return time.time() - STARTED


def budget_left() -> float:
    return max(0.0, BUDGET_S - elapsed())


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        log("read failed: %s (%s)" % (path, exc))
        return ""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


def load_case(input_dir: Path = INPUT_DIR) -> tuple[dict, str, list]:
    """Read the official harness inputs. Missing pieces become explicit issues."""
    issues: list[str] = []
    case_path = Path(input_dir) / "case.json"
    task_path = Path(input_dir) / "task.md"
    case: dict = {}
    if case_path.is_file():
        try:
            loaded = json.loads(read_text(case_path))
            if isinstance(loaded, dict):
                case = loaded
            else:
                issues.append("case.json is not a JSON object")
        except json.JSONDecodeError as exc:
            issues.append("case.json invalid JSON: %s" % exc)
    else:
        issues.append("case.json not found at %s" % case_path)
    task = read_text(task_path) if task_path.is_file() else ""
    if not task:
        issues.append("task.md missing or empty; task intent must be read from case.json if present")
    return case, task, issues


def discover_materials(input_dir: Path = INPUT_DIR) -> list[Path]:
    """List candidate source files, excluding harness control files."""
    root = Path(input_dir)
    if not root.is_dir():
        return []
    skip = {"case.json", "task.md"}
    out = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name not in skip and not p.name.startswith("."):
            out.append(p)
    return out


def read_material(path: Path) -> dict:
    """Return {'text','status','note'}. Never guess content for binary files."""
    path = Path(path)
    ext = path.suffix.lower()
    result = None
    if ext in TEXT_EXT:
        txt = read_text(path)
        result = {"text": txt, "status": "ok" if txt.strip() else "empty",
                  "note": "plain text read verbatim"}
    elif ext == ".pdf":
        result = _read_pdf(path)
    if result is not None:
        if result.get("status") == "ok-partial":
            result["status"] = "ok"
            result["partial_note"] = result["note"]
        return result
    if ext == ".docx":
        return _read_docx(path)
    if ext in {".pptx", ".ppt"}:
        return _read_pptx_text(path)
    if ext in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}:
        return {"text": "", "status": "needs-vision",
                "note": "image file; OCR not asserted. Use a vision-capable step, do not invent labels."}
    return {"text": "", "status": "unsupported",
            "note": "extension %s not handled by draft; content NOT assumed" % ext}


def _read_pdf(path: Path) -> dict:
    try:
        import fitz  # type: ignore
        with fitz.open(str(path)) as doc:
            parts = []
            for i, page in enumerate(doc, start=1):
                parts.append("[[PAGE %d]]\n%s" % (i, page.get_text("text")))
        return {"text": "\n".join(parts), "status": "ok", "note": "PyMuPDF page text"}
    except Exception:
        pass
    try:
        proc = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                              capture_output=True, timeout=60)
        if proc.returncode == 0 and proc.stdout.strip():
            text = proc.stdout.decode("utf-8", "replace")
            pages = text.split("\f")
            marked = "\n".join("[[PAGE %d]]\n%s" % (i, page) for i, page in enumerate(pages, start=1) if page.strip())
            return {"text": marked, "status": "ok", "note": "pdftotext -layout with page breaks"}
    except Exception:
        pass
    try:
        import pdfmini  # local stdlib-only fallback, copied with each skill
        result = pdfmini.extract(path)
        if result.get("text"):
            return result
        if result.get("note"):
            return {"text": "", "status": "unavailable", "note": result["note"]}
    except Exception:
        pass
    return {"text": "", "status": "unavailable",
            "note": "PDF text extraction unavailable (no fitz/pdftotext/pdfmini); source NOT hallucinated"}


def _read_docx(path: Path) -> dict:
    try:
        import docx  # type: ignore
        d = docx.Document(str(path))
        paras = [p.text for p in d.paragraphs]
        for table in d.tables:
            for row in table.rows:
                paras.append(" | ".join(c.text for c in row.cells))
        return {"text": "\n".join(paras), "status": "ok", "note": "python-docx text+tables"}
    except Exception:
        return {"text": "", "status": "unavailable",
                "note": "python-docx unavailable; docx content NOT assumed"}


def _read_pptx_text(path: Path) -> dict:
    """Read actual slide XML even when python-pptx is not installed."""
    try:
        import pptx_util as X
        rows = X.slide_texts(path)
        lines = []
        for idx, texts in enumerate(rows, start=1):
            lines.append("[[SLIDE %d]]" % idx)
            lines.extend(texts)
        return {"text": "\n".join(lines), "status": "ok", "note": "stdlib OOXML presentation-ordered shape text"}
    except Exception as exc:
        return {"text": "", "status": "unavailable",
                "note": "PPTX OOXML text extraction failed (%s); deck content NOT assumed" % exc}


def evidence(source: str, locator: str, quote: str = "", digest: str = "") -> dict:
    """One traceable evidence record. quote must be a verbatim slice of source."""
    return {"source": str(source), "locator": str(locator),
            "quote": quote[:400], "sha256": digest}


def make_quote(text: str, start: int, length: int = 120) -> str:
    s = max(0, min(start, len(text)))
    # Keep the quote a verbatim substring so it can be checked against extracted text.
    return text[s:s + length].strip()


def contract_fields(case: dict) -> list[str]:
    """All original output_contract field names, in their original order."""
    oc = case.get("output_contract")
    if isinstance(oc, dict):
        return [str(k) for k in oc.keys()]
    if isinstance(oc, list):
        return [str(k) if not isinstance(k, dict) else str(k.get("name", k)) for k in oc]
    return []


def new_result(case: dict, task: str, skill_id: str) -> dict:
    cid = case.get("case_id", case.get("id", case.get("caseId", None)))
    return {
        "case_id": cid,
        "skill_id": skill_id,
        "status": "partial",
        "generated_at": now_iso(),
        "task_excerpt": task[:600],
        "sources": [],
        "uncertainty": [],
        "changes": [],
        "outputs": {},
        "self_check": {},
    }


def finalize_result(result: dict, case: dict, payload: dict, output_dir: Path = OUTPUT_DIR) -> Path:
    """Inject every output_contract field, then write result.json atomically."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    fields = contract_fields(case)
    for key in fields:
        if key in payload:
            result[key] = payload[key]
        elif key not in result:
            # Field is required by the contract but the draft has no value; keep it
            # present and let uncertainty explain why. Never invent a value.
            result[key] = ""
            result.setdefault("uncertainty", []).append(
                "output_contract field '%s' has no value in this draft" % key)
    for key, value in payload.items():
        if key not in fields:
            result.setdefault("outputs", {})[key] = value
    result["elapsed_s"] = round(elapsed(), 2)
    if budget_left() < 120:
        result["uncertainty"].append("runtime budget nearly exhausted; deliverable may be partial")
    if not result["sources"]:
        result["uncertainty"].append("no verifiable source quotes were captured from input materials")
    path = out / "result.json"
    tmp = out / "result.json.tmp"
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return path


# ---------------- SVG primitives (editable text + named layers) ----------------

def esc(value) -> str:
    return html.escape(str(value), quote=True)


def svg_root(width: int = 1200, height: int = 800, title: str = "", desc: str = "") -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'viewBox="0 0 %d %d" width="%d" height="%d" role="img">\n'
        '<title>%s</title>\n<desc>%s</desc>\n'
        '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#334155"/></marker></defs>\n'
        % (width, height, width, height, esc(title), esc(desc))
    )


def svg_layer(layer_id: str, label: str, body: str, source: str = "") -> str:
    src = ' data-source="%s"' % esc(source) if source else ""
    return '<g id="%s" data-layer="%s"%s>%s</g>\n' % (esc(layer_id), esc(label), src, body)


def svg_rect(x, y, w, h, fill="#ffffff", stroke="#334155", rx=8, extra="") -> str:
    return ('<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s" stroke="%s" '
            'stroke-width="1.6" %s/>\n' % (x, y, w, h, rx, fill, stroke, extra))


def svg_text(x, y, value, size=16, anchor="middle", fill="#0f172a", weight="normal", extra="") -> str:
    return ('<text x="%s" y="%s" font-family="DejaVu Sans, sans-serif" font-size="%s" '
            'text-anchor="%s" fill="%s" font-weight="%s" %s>%s</text>\n'
            % (x, y, size, anchor, fill, weight, extra, esc(value)))


def svg_line(x1, y1, x2, y2, arrow=False, stroke="#334155", dash="") -> str:
    marker = ' marker-end="url(#arrow)"' if arrow else ""
    d = ' stroke-dasharray="%s"' % dash if dash else ""
    return ('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="1.8"'
            '%s%s/>\n' % (x1, y1, x2, y2, stroke, marker, d))


def wrap_label(text: str, width: int = 18) -> list[str]:
    """Greedy wrap by characters, used only for layout; text itself is not altered."""
    text = str(text)
    return [text[i:i + width] for i in range(0, len(text), width)] or [""]


def save_svg(svg: str, out_dir: Path, stem: str) -> dict:
    """Write editable SVG + best-effort preview. Preview quality is reported honestly."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    svg_path = out / (stem + ".svg")
    svg_path.write_text(svg, encoding="utf-8")
    info = {"svg": str(svg_path), "preview_quality": "none", "previews": []}
    try:
        import cairosvg  # type: ignore
        for ext in ("png", "pdf"):
            target = out / ("%s.%s" % (stem, ext))
            if ext == "png":
                cairosvg.svg2png(bytestring=svg.encode("utf-8"), write_to=str(target), scale=2)
            else:
                cairosvg.svg2pdf(bytestring=svg.encode("utf-8"), write_to=str(target))
            info["previews"].append(str(target))
        info["preview_quality"] = "vector-accurate"
        return info
    except Exception:
        pass
    approx = _approx_preview(svg, out / (stem + ".png"))
    if approx:
        info["previews"].append(str(approx))
        info["preview_quality"] = "approximate (PIL fallback; check glyphs and line routing manually)"
    return info


def _approx_preview(svg: str, target: Path) -> Path | None:
    """Tiny SVG rasterizer for inspection only: rect / line / text. No claim of fidelity."""
    try:
        from PIL import Image, ImageDraw, ImageFont  # type: ignore
    except Exception:
        return None
    m = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg)
    w, h = (int(m.group(1)), int(m.group(2))) if m else (1200, 800)
    img = Image.new("RGB", (w, h), "white")
    draw = ImageDraw.Draw(img)
    font = None
    for candidate in ("C:/Windows/Fonts/msyh.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.exists(candidate):
            try:
                font = ImageFont.truetype(candidate, 16)
                break
            except Exception:
                pass
    for attrs in re.findall(r"<rect\s([^>]*)/>", svg):
        def a(name, default=0):
            mm = re.search(r'%s="([^"]+)"' % name, attrs)
            return float(mm.group(1)) if mm else default
        box = [a("x"), a("y"), a("x") + a("width"), a("y") + a("height")]
        draw.rectangle(box, outline="#334155", width=2, fill="#f8fafc")
    for attrs in re.findall(r"<line\s([^>]*)/>", svg):
        def b(name):
            mm = re.search(r'%s="([^"]+)"' % name, attrs)
            return float(mm.group(1)) if mm else 0.0
        draw.line([b("x1"), b("y1"), b("x2"), b("y2")], fill="#334155", width=2)
    for attrs, value in re.findall(r"<text\s([^>]*)>(.*?)</text>", svg, re.S):
        xm = re.search(r'x="([^"]+)"', attrs)
        ym = re.search(r'y="([^"]+)"', attrs)
        if not (xm and ym):
            continue
        txt = html.unescape(re.sub(r"<[^>]+>", "", value))
        draw.text((float(xm.group(1)), float(ym.group(1)) - 14), txt, fill="#0f172a", font=font)
    try:
        img.save(target)
        img.save(target.with_suffix(".pdf"))
        info_previews = [target, target.with_suffix(".pdf")]
        for p in info_previews:
            if p.exists():
                return target
    except Exception:
        pass
    return None


def write_json(path: Path, obj) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def parse_delimited(text: str) -> list[list[str]]:
    """Parse first delimited block found in text (csv/tsv). No guessing of semantics."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []
    delim = "\t" if "\t" in lines[0] else ("," if "," in lines[0] else None)
    if not delim:
        return []
    return [row for row in csv.reader(lines, delimiter=delim)]
