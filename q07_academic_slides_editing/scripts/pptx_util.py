"""Stdlib-first PPTX editing with real template/deck preservation.

The editor starts from the supplied PPTX package, changes only presentation/slide/
notes parts, and retains masters, layouts, themes and existing media byte-for-byte.
It is not a visual renderer. Rendering is handled separately and reported honestly.
"""
from __future__ import annotations

import hashlib
import html
import os
import posixpath
import re
import struct
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
NS = 'xmlns:a="%s" xmlns:r="%s" xmlns:p="%s"' % (A, R, P)
for prefix, uri in (("p", P), ("a", A), ("r", R), ("", PR)):
    try:
        ET.register_namespace(prefix, uri)
    except ValueError:
        pass


def _x(value) -> str:
    return html.escape(str(value), quote=False)


def _attr(value) -> str:
    return html.escape(str(value), quote=True)


def _content_types(nslides: int, notes: bool = True) -> str:
    parts = [
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Default Extension="png" ContentType="image/png"/>',
        '<Default Extension="jpeg" ContentType="image/jpeg"/>',
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
        '<Override PartName="/ppt/notesMasters/notesMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"/>',
    ]
    for i in range(1, nslides + 1):
        parts.append('<Override PartName="/ppt/slides/slide%d.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>' % i)
        if notes:
            parts.append('<Override PartName="/ppt/notesSlides/notesSlide%d.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"/>' % i)
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="%s">%s</Types>' % (CT, "".join(parts))


def _root_rels() -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="%s">'
            '<Relationship Id="rId1" Type="%s/officeDocument" Target="ppt/presentation.xml"/>'
            '<Relationship Id="rId2" Type="%s/core-properties" Target="docProps/core.xml"/>'
            '</Relationships>' % (PR, R, R))


def _presentation(nslides: int) -> str:
    ids = "".join('<p:sldId id="%d" r:id="rId%d"/>' % (255 + i, i + 10) for i in range(1, nslides + 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:presentation %s saveSubsetFonts="1">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            '<p:notesMasterIdLst><p:notesMasterId r:id="rId2"/></p:notesMasterIdLst>'
            '<p:sldIdLst>%s</p:sldIdLst>'
            '<p:sldSz cx="12192000" cy="6858000" type="screen16x9"/>'
            '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>'
            % (NS, ids))


def _presentation_rels(nslides: int) -> str:
    rels = ['<Relationship Id="rId1" Type="%s/slideMaster" Target="slideMasters/slideMaster1.xml"/>' % R]
    rels.append('<Relationship Id="rId2" Type="%s/notesMaster" Target="notesMasters/notesMaster1.xml"/>' % R)
    rels.append('<Relationship Id="rId3" Type="%s/theme" Target="theme/theme1.xml"/>' % R)
    for i in range(1, nslides + 1):
        rels.append('<Relationship Id="rId%d" Type="%s/slide" Target="slides/slide%d.xml"/>' % (i + 10, R, i))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="%s">%s</Relationships>' % (PR, "".join(rels)))


def _group() -> str:
    return ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')


def _clr_map() -> str:
    return ('<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" '
            'accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>')


def _master() -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sldMaster %s><p:cSld><p:spTree>%s</p:spTree></p:cSld>%s'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
            '<p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>' % (NS, _group(), _clr_map()))


def _master_rels() -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="%s">'
            '<Relationship Id="rId1" Type="%s/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            '<Relationship Id="rId2" Type="%s/theme" Target="../theme/theme1.xml"/>'
            '</Relationships>' % (PR, R, R))


def _layout() -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sldLayout %s type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>%s</p:spTree></p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>' % (NS, _group()))


def _layout_rels() -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="%s">'
            '<Relationship Id="rId1" Type="%s/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
            '</Relationships>' % (PR, R))


def _theme() -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<a:theme xmlns:a="%s" name="Minimal fallback"><a:themeElements>'
            '<a:clrScheme name="Minimal"><a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>'
            '<a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="1F2937"/></a:dk2>'
            '<a:lt2><a:srgbClr val="F8FAFC"/></a:lt2><a:accent1><a:srgbClr val="2563EB"/></a:accent1>'
            '<a:accent2><a:srgbClr val="DC2626"/></a:accent2><a:accent3><a:srgbClr val="059669"/></a:accent3>'
            '<a:accent4><a:srgbClr val="D97706"/></a:accent4><a:accent5><a:srgbClr val="7C3AED"/></a:accent5>'
            '<a:accent6><a:srgbClr val="0891B2"/></a:accent6><a:hlink><a:srgbClr val="0563C1"/></a:hlink>'
            '<a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme>'
            '<a:fontScheme name="Minimal"><a:majorFont><a:latin typeface="Arial"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface=""/></a:majorFont>'
            '<a:minorFont><a:latin typeface="Arial"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
            '<a:fmtScheme name="Minimal"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
            '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
            '<a:lnStyleLst><a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
            '<a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
            '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
            '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>'
            '</a:fmtScheme></a:themeElements></a:theme>' % A)


def _shape(sid: int, name: str, ph_type: str, x, y, cx, cy, lines: list[str], size: int | None = None) -> str:
    size = size or (2400 if ph_type in {"title", "ctrTitle"} else 1800)
    paras = "".join('<a:p><a:r><a:rPr lang="zh-CN" sz="%d"/><a:t>%s</a:t></a:r></a:p>' % (size, _x(line)) for line in lines)
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
            '<p:nvPr><p:ph type="%s"/></p:nvPr></p:nvSpPr><p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr wrap="square"/><a:lstStyle/>%s</p:txBody></p:sp>'
            % (sid, _attr(name), ph_type, x, y, cx, cy, paras))


def _slide(slide: dict) -> str:
    title = str(slide.get("title", ""))
    body = [str(b) for b in slide.get("bullets", [])]
    if slide.get("source_label"):
        body.append("来源: " + str(slide["source_label"]))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sld %s><p:cSld><p:spTree>%s%s%s</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'
            % (NS, _group(), _shape(2, "Title", "title", 548640, 365760, 11094720, 914400, [title]),
               _shape(3, "Content", "body", 548640, 1463040, 11094720, 4572000, body or [""])))


def _notes(slide: dict) -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:notes %s><p:cSld><p:spTree>%s%s%s</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>'
            % (NS, _group(), _shape(2, "Slide image", "sldImg", 1371600, 457200, 4114800, 2314580, []),
               _shape(3, "Notes", "body", 685800, 3200400, 5486400, 4572000, [str(slide.get("notes", ""))])))


def _notes_master() -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:notesMaster %s><p:cSld><p:spTree>%s</p:spTree></p:cSld>%s'
            '<p:notesStyle><a:lvl1pPr/></p:notesStyle></p:notesMaster>' % (NS, _group(), _clr_map()))


def _notes_master_rels() -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="%s">'
            '<Relationship Id="rId1" Type="%s/theme" Target="../theme/theme1.xml"/></Relationships>' % (PR, R))


def _core() -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Source-grounded academic deck</dc:title>'
            '<dc:creator>ZZU P2 skill</dc:creator></cp:coreProperties>')


def _write_package(parts: dict[str, bytes | str], out_path: Path) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in parts.items():
            zf.writestr(name, content.encode("utf-8") if isinstance(content, str) else content)
    os.replace(tmp, out_path)
    return out_path


def generate_minimal(slides: list[dict], out_path: Path) -> Path:
    """Fallback only when no usable input deck exists; includes real notes parts."""
    parts: dict[str, bytes | str] = {
        "[Content_Types].xml": _content_types(len(slides)), "_rels/.rels": _root_rels(),
        "ppt/presentation.xml": _presentation(len(slides)),
        "ppt/_rels/presentation.xml.rels": _presentation_rels(len(slides)),
        "ppt/slideMasters/slideMaster1.xml": _master(), "ppt/slideMasters/_rels/slideMaster1.xml.rels": _master_rels(),
        "ppt/slideLayouts/slideLayout1.xml": _layout(), "ppt/slideLayouts/_rels/slideLayout1.xml.rels": _layout_rels(),
        "ppt/theme/theme1.xml": _theme(), "ppt/notesMasters/notesMaster1.xml": _notes_master(),
        "ppt/notesMasters/_rels/notesMaster1.xml.rels": _notes_master_rels(), "docProps/core.xml": _core(),
    }
    for i, slide in enumerate(slides, start=1):
        parts["ppt/slides/slide%d.xml" % i] = _slide(slide)
        parts["ppt/slides/_rels/slide%d.xml.rels" % i] = _slide_rels(i, "slide%d.xml" % i, True)
        parts["ppt/notesSlides/notesSlide%d.xml" % i] = _notes(slide)
        parts["ppt/notesSlides/_rels/notesSlide%d.xml.rels" % i] = _notes_rels(i)
    return _write_package(parts, Path(out_path))


def _slide_rels(number: int, target_slide: str, notes: bool = False) -> str:
    items = ['<Relationship Id="rId1" Type="%s/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>' % R]
    if notes:
        items.append('<Relationship Id="rId2" Type="%s/notesSlide" Target="../notesSlides/notesSlide%d.xml"/>' % (R, number))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="%s">%s</Relationships>' % (PR, "".join(items)))


def _notes_rels(number: int, master: str = "../notesMasters/notesMaster1.xml") -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="%s">'
            '<Relationship Id="rId1" Type="%s/slide" Target="../slides/slide%d.xml"/>'
            '<Relationship Id="rId2" Type="%s/notesMaster" Target="%s"/></Relationships>' % (PR, R, number, R, master))


def _xml(data: bytes | str) -> ET.Element:
    return ET.fromstring(data.encode("utf-8") if isinstance(data, str) else data)


def _bytes(root: ET.Element) -> bytes:
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _rels_root(data: bytes | str) -> ET.Element:
    return _xml(data)


def _rel_items(root: ET.Element) -> list[ET.Element]:
    return list(root.findall("{%s}Relationship" % PR))


def _next_rid(root: ET.Element) -> str:
    used = {r.get("Id", "") for r in _rel_items(root)}
    i = 1
    while "rId%d" % i in used:
        i += 1
    return "rId%d" % i


def _add_rel(root: ET.Element, kind: str, target: str) -> str:
    rid = _next_rid(root)
    ET.SubElement(root, "{%s}Relationship" % PR, {"Id": rid, "Type": R + "/" + kind, "Target": target})
    return rid


def _resolve(source_part: str, target: str) -> str:
    return posixpath.normpath(posixpath.join(posixpath.dirname(source_part), target)).lstrip("/")


def _ordered_slides(parts: dict[str, bytes | str]) -> list[str]:
    pres = _xml(parts["ppt/presentation.xml"])
    rels = _rels_root(parts["ppt/_rels/presentation.xml.rels"])
    targets = {r.get("Id"): _resolve("ppt/presentation.xml", r.get("Target", ""))
               for r in _rel_items(rels) if r.get("Type", "").endswith("/slide")}
    return [targets[e.get("{%s}id" % R)] for e in pres.findall(".//{%s}sldId" % P)
            if e.get("{%s}id" % R) in targets]


def _set_override(ct: ET.Element, part: str, content_type: str) -> None:
    name = "/" + part
    for e in ct.findall("{%s}Override" % CT):
        if e.get("PartName") == name:
            e.set("ContentType", content_type)
            return
    ET.SubElement(ct, "{%s}Override" % CT, {"PartName": name, "ContentType": content_type})


def _remove_override(ct: ET.Element, part: str) -> None:
    for e in list(ct.findall("{%s}Override" % CT)):
        if e.get("PartName") == "/" + part:
            ct.remove(e)


def _shape_records(root: ET.Element) -> list[tuple[ET.Element, str, str]]:
    records = []
    for sp in root.findall(".//{%s}sp" % P):
        ph = sp.find("./{%s}nvSpPr/{%s}nvPr/{%s}ph" % (P, P, P))
        typ = ph.get("type", "body") if ph is not None else ""
        name_el = sp.find("./{%s}nvSpPr/{%s}cNvPr" % (P, P))
        records.append((sp, typ, name_el.get("name", "") if name_el is not None else ""))
    return records


def _replace_shape_text(sp: ET.Element, lines: list[str], default_size: int) -> None:
    tx = sp.find("{%s}txBody" % P)
    if tx is None:
        tx = ET.SubElement(sp, "{%s}txBody" % P)
        ET.SubElement(tx, "{%s}bodyPr" % A, {"wrap": "square"})
        ET.SubElement(tx, "{%s}lstStyle" % A)
    old_paras = list(tx.findall("{%s}p" % A))
    ppr = old_paras[0].find("{%s}pPr" % A) if old_paras else None
    rpr = old_paras[0].find(".//{%s}rPr" % A) if old_paras else None
    for p in old_paras:
        tx.remove(p)
    for line in lines or [""]:
        p = ET.SubElement(tx, "{%s}p" % A)
        if ppr is not None:
            p.append(ET.fromstring(ET.tostring(ppr)))
        run = ET.SubElement(p, "{%s}r" % A)
        attrs = {"lang": "zh-CN", "sz": str(default_size)}
        if rpr is not None:
            attrs.update(rpr.attrib)
            if int(attrs.get("sz", default_size)) < 1600 and default_size == 1800:
                attrs["sz"] = "1600"
        rp = ET.SubElement(run, "{%s}rPr" % A, attrs)
        ET.SubElement(run, "{%s}t" % A).text = str(line)
        ET.SubElement(p, "{%s}endParaRPr" % A, {"lang": "zh-CN", "sz": attrs.get("sz", str(default_size))})


def _set_box(sp: ET.Element, x: int, y: int, cx: int, cy: int) -> None:
    sppr = sp.find("{%s}spPr" % P)
    if sppr is None:
        sppr = ET.Element("{%s}spPr" % P)
        sp.insert(1, sppr)
    xf = sppr.find("{%s}xfrm" % A)
    if xf is None:
        xf = ET.SubElement(sppr, "{%s}xfrm" % A)
    off = xf.find("{%s}off" % A)
    if off is None:
        off = ET.SubElement(xf, "{%s}off" % A)
    ext = xf.find("{%s}ext" % A)
    if ext is None:
        ext = ET.SubElement(xf, "{%s}ext" % A)
    off.set("x", str(x)); off.set("y", str(y)); ext.set("cx", str(cx)); ext.set("cy", str(cy))


def _slide_size(parts: dict[str, bytes | str]) -> tuple[int, int]:
    root = _xml(parts["ppt/presentation.xml"])
    sz = root.find("{%s}sldSz" % P)
    return (int(sz.get("cx", "12192000")), int(sz.get("cy", "6858000"))) if sz is not None else (12192000, 6858000)


def _append_shape_xml(root: ET.Element, xml: str) -> None:
    tree = root.find(".//{%s}spTree" % P)
    if tree is None:
        raise ValueError("slide has no shape tree")
    tree.append(_xml(xml))


def _fill_slide(data: bytes | str, slide: dict, width: int, height: int) -> tuple[bytes, list[str]]:
    root = _xml(data)
    records = _shape_records(root)
    title_sp = next((sp for sp, typ, name in records if typ in {"title", "ctrTitle"} or "title" in name.lower()), None)
    body_sp = next((sp for sp, typ, name in records if sp is not title_sp and (typ in {"body", "obj", "subTitle"} or "content" in name.lower())), None)
    warnings = []
    if title_sp is None:
        _append_shape_xml(root, _shape(900, "Generated title", "title", int(width*.05), int(height*.06), int(width*.9), int(height*.13), [slide.get("title", "")]))
        warnings.append("no title placeholder; generated editable title box")
    else:
        _replace_shape_text(title_sp, [str(slide.get("title", ""))], 2400)
    lines = [str(b) for b in slide.get("bullets", [])]
    if slide.get("source_label"):
        lines.append("来源: " + str(slide["source_label"]))
    body_w = int(width * (.46 if slide.get("image") else .9))
    if body_sp is None:
        _append_shape_xml(root, _shape(901, "Generated content", "body", int(width*.05), int(height*.23), body_w, int(height*.65), lines))
        warnings.append("no body placeholder; generated editable body box")
    else:
        _replace_shape_text(body_sp, lines, 1800)
        if slide.get("image"):
            _set_box(body_sp, int(width*.05), int(height*.23), body_w, int(height*.62))
    return _bytes(root), warnings


def _image_size(path: Path) -> tuple[int, int]:
    try:
        from PIL import Image  # optional, already available in some runtimes
        with Image.open(path) as im:
            return im.width, im.height
    except Exception:
        pass
    data = path.read_bytes()[:32]
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    return 4, 3


def _add_picture(parts: dict[str, bytes | str], slide_part: str, image: Path, width: int, height: int) -> str:
    image = Path(image)
    ext = image.suffix.lower().lstrip(".") or "png"
    if ext == "jpg":
        ext = "jpeg"
    slide_no = int(re.search(r"(\d+)", slide_part.rsplit("/", 1)[-1]).group(1))
    media = "ppt/media/evidence_slide%d_%s" % (slide_no, re.sub(r"[^A-Za-z0-9_.-]", "_", image.name))
    parts[media] = image.read_bytes()
    rel_name = "ppt/slides/_rels/" + slide_part.rsplit("/", 1)[-1] + ".rels"
    rels = _rels_root(parts.get(rel_name, '<?xml version="1.0"?><Relationships xmlns="%s"/>' % PR))
    rid = _add_rel(rels, "image", "../media/" + media.rsplit("/", 1)[-1])
    parts[rel_name] = _bytes(rels)
    ct = _xml(parts["[Content_Types].xml"])
    defaults = {e.get("Extension", "").lower() for e in ct.findall("{%s}Default" % CT)}
    if ext not in defaults:
        ET.SubElement(ct, "{%s}Default" % CT, {"Extension": ext, "ContentType": "image/" + ext})
    parts["[Content_Types].xml"] = _bytes(ct)
    iw, ih = _image_size(image)
    box_x, box_y, box_w, box_h = int(width*.55), int(height*.25), int(width*.4), int(height*.57)
    scale = min(box_w / iw, box_h / ih)
    cx, cy = int(iw*scale), int(ih*scale)
    x, y = box_x + (box_w-cx)//2, box_y + (box_h-cy)//2
    pic = ('<p:pic %s><p:nvPicPr><p:cNvPr id="950" name="Evidence %s"/><p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
           '<p:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
           '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>') % (NS, _attr(image.name), rid, x, y, cx, cy)
    root = _xml(parts[slide_part])
    _append_shape_xml(root, pic)
    parts[slide_part] = _bytes(root)
    return media


def _ensure_notes_master(parts: dict[str, bytes | str], pres: ET.Element, prels: ET.Element, ct: ET.Element) -> str:
    for r in _rel_items(prels):
        if r.get("Type", "").endswith("/notesMaster"):
            return _resolve("ppt/presentation.xml", r.get("Target", ""))
    master = "ppt/notesMasters/notesMaster1.xml"
    parts[master] = _notes_master()
    parts["ppt/notesMasters/_rels/notesMaster1.xml.rels"] = _notes_master_rels()
    rid = _add_rel(prels, "notesMaster", "notesMasters/notesMaster1.xml")
    lst = pres.find("{%s}notesMasterIdLst" % P)
    if lst is None:
        lst = ET.Element("{%s}notesMasterIdLst" % P)
        pres.insert(1, lst)
    ET.SubElement(lst, "{%s}notesMasterId" % P, {"{%s}id" % R: rid})
    _set_override(ct, master, "application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml")
    return master


def _set_notes(parts: dict[str, bytes | str], slide_part: str, slide: dict, master_part: str, ct: ET.Element) -> str:
    number = int(re.search(r"(\d+)", slide_part.rsplit("/", 1)[-1]).group(1))
    note = "ppt/notesSlides/notesSlide%d.xml" % number
    rel_name = "ppt/slides/_rels/" + slide_part.rsplit("/", 1)[-1] + ".rels"
    rels = _rels_root(parts.get(rel_name, '<?xml version="1.0"?><Relationships xmlns="%s"/>' % PR))
    for r in list(_rel_items(rels)):
        if r.get("Type", "").endswith("/notesSlide"):
            rels.remove(r)
    _add_rel(rels, "notesSlide", "../notesSlides/notesSlide%d.xml" % number)
    parts[rel_name] = _bytes(rels)
    parts[note] = _notes(slide)
    master_target = posixpath.relpath(master_part, "ppt/notesSlides")
    parts["ppt/notesSlides/_rels/notesSlide%d.xml.rels" % number] = _notes_rels(number, master_target)
    _set_override(ct, note, "application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml")
    return note


def _strip_duplicate_samples(data: bytes | str) -> bytes:
    root = _xml(data)
    tree = root.find(".//{%s}spTree" % P)
    if tree is not None:
        for child in list(tree):
            if child.tag in {"{%s}pic" % P, "{%s}graphicFrame" % P}:
                tree.remove(child)
    return _bytes(root)


def adapt_template(template: Path, slides: list[dict], out_path: Path) -> dict:
    """Edit a real input deck/template and produce exactly len(slides) slides.

    Existing slides retain their layout relation. Duplicated pages reuse a real slide
    layout but have slide-local sample pictures/charts removed to avoid stale evidence.
    """
    template, out_path = Path(template), Path(out_path)
    inspection = inspect_template(template)
    if not inspection["usable"]:
        raise ValueError("input deck is not usable: " + inspection["note"])
    with zipfile.ZipFile(template) as zin:
        parts: dict[str, bytes | str] = {n: zin.read(n) for n in zin.namelist()}
    original_parts = dict(parts)
    pres = _xml(parts["ppt/presentation.xml"])
    prels = _rels_root(parts["ppt/_rels/presentation.xml.rels"])
    ct = _xml(parts["[Content_Types].xml"])
    sld_lst = pres.find("{%s}sldIdLst" % P)
    if sld_lst is None:
        sld_lst = ET.SubElement(pres, "{%s}sldIdLst" % P)
    ordered = _ordered_slides(parts)
    warnings = []
    max_part = max([int(re.search(r"(\d+)", n.rsplit("/", 1)[-1]).group(1)) for n in parts
                    if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)] or [0])
    max_sid = max([int(e.get("id", "255")) for e in sld_lst.findall("{%s}sldId" % P)] or [255])
    while len(ordered) < len(slides):
        max_part += 1; max_sid += 1
        new_part = "ppt/slides/slide%d.xml" % max_part
        if ordered:
            source = ordered[-1]
            parts[new_part] = _strip_duplicate_samples(parts[source])
            old_rel = "ppt/slides/_rels/" + source.rsplit("/", 1)[-1] + ".rels"
            new_rel = "ppt/slides/_rels/" + new_part.rsplit("/", 1)[-1] + ".rels"
            rr = _rels_root(parts.get(old_rel, '<?xml version="1.0"?><Relationships xmlns="%s"/>' % PR))
            for r in list(_rel_items(rr)):
                if r.get("Type", "").endswith("/notesSlide"):
                    rr.remove(r)
            parts[new_rel] = _bytes(rr)
        else:
            parts[new_part] = _slide({"title": "", "bullets": []})
            layout = next((n for n in parts if re.fullmatch(r"ppt/slideLayouts/slideLayout\d+\.xml", n)), None)
            if not layout:
                raise ValueError("template has no slide layout for new pages")
            target = posixpath.relpath(layout, "ppt/slides")
            parts["ppt/slides/_rels/slide%d.xml.rels" % max_part] = (
                '<?xml version="1.0"?><Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/slideLayout" Target="%s"/></Relationships>' % (PR, R, target))
        rid = _add_rel(prels, "slide", "slides/slide%d.xml" % max_part)
        ET.SubElement(sld_lst, "{%s}sldId" % P, {"id": str(max_sid), "{%s}id" % R: rid})
        _set_override(ct, new_part, "application/vnd.openxmlformats-officedocument.presentationml.slide+xml")
        ordered.append(new_part)
    while len(ordered) > len(slides):
        part = ordered[-1]
        number = int(re.search(r"(\d+)", part.rsplit("/", 1)[-1]).group(1))
        for e in list(sld_lst.findall("{%s}sldId" % P)):
            rid = e.get("{%s}id" % R)
            rel = next((r for r in _rel_items(prels) if r.get("Id") == rid), None)
            if rel is not None and _resolve("ppt/presentation.xml", rel.get("Target", "")) == part:
                sld_lst.remove(e); prels.remove(rel)
        for name in (part, "ppt/slides/_rels/slide%d.xml.rels" % number,
                     "ppt/notesSlides/notesSlide%d.xml" % number,
                     "ppt/notesSlides/_rels/notesSlide%d.xml.rels" % number):
            parts.pop(name, None); _remove_override(ct, name)
        ordered.pop()
    width, height = _slide_size(parts)
    master = _ensure_notes_master(parts, pres, prels, ct)
    details = []
    for i, (part, slide) in enumerate(zip(ordered, slides), start=1):
        data, w = _fill_slide(parts[part], slide, width, height)
        parts[part] = data; warnings.extend("slide %d: %s" % (i, x) for x in w)
        media = _add_picture(parts, part, Path(slide["image"]), width, height) if slide.get("image") else ""
        note = _set_notes(parts, part, slide, master, ct)
        details.append({"slide": part, "layout_preserved": True, "notes": note, "media": media})
    parts["ppt/presentation.xml"] = _bytes(pres)
    parts["ppt/_rels/presentation.xml.rels"] = _bytes(prels)
    parts["[Content_Types].xml"] = _bytes(ct)
    _write_package(parts, out_path)
    preserved = preservation_report(original_parts, out_path)
    if preserved["missing"] or preserved["changed"]:
        raise ValueError("template preservation failed: %s" % preserved)
    return {"filled_slides": len(ordered), "requested": len(slides), "source_slides": inspection["slides"],
            "details": details, "template": str(template), "template_sha256": _file_sha(template),
            "output_sha256": _file_sha(out_path), "preservation": preserved,
            "warning": "; ".join(sorted(set(warnings)))}


def _file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def preservation_report(original_parts: dict[str, bytes | str], output: Path) -> dict:
    protected = ("ppt/slideMasters/", "ppt/slideLayouts/", "ppt/theme/", "ppt/media/")
    with zipfile.ZipFile(output) as zf:
        current = {n: zf.read(n) for n in zf.namelist()}
    names = [n for n, data in original_parts.items() if n.startswith(protected) and not n.endswith("/")]
    return {"protected_parts": len(names), "missing": [n for n in names if n not in current],
            "changed": [n for n in names if n in current and current[n] != original_parts[n]],
            "original_media_preserved": all(n in current and current[n] == original_parts[n]
                                             for n in names if n.startswith("ppt/media/"))}


def inspect_template(path: Path | None) -> dict:
    if path is None or not Path(path).is_file() or not zipfile.is_zipfile(path):
        return {"usable": False, "note": "template/deck missing or not a zip/pptx"}
    with zipfile.ZipFile(path) as zf:
        names = zf.namelist()
        parts = {n: zf.read(n) for n in names if n in {"ppt/presentation.xml", "ppt/_rels/presentation.xml.rels"}}
    try:
        slide_count = len(_ordered_slides(parts))
    except Exception:
        slide_count = len([n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)])
    masters = [n for n in names if re.fullmatch(r"ppt/slideMasters/slideMaster\d+\.xml", n)]
    layouts = [n for n in names if re.fullmatch(r"ppt/slideLayouts/slideLayout\d+\.xml", n)]
    themes = [n for n in names if re.fullmatch(r"ppt/theme/theme\d+\.xml", n)]
    media = [n for n in names if n.startswith("ppt/media/") and not n.endswith("/")]
    return {"usable": bool(masters and layouts), "slides": slide_count, "masters": len(masters),
            "layouts": len(layouts), "themes": len(themes), "media": len(media),
            "note": "inspected from actual package parts" if masters and layouts else "master/layout missing"}


def _rels_name(part: str) -> str:
    return posixpath.join(posixpath.dirname(part), "_rels", posixpath.basename(part) + ".rels")


def validate(path: Path, expected_slides: int | None = None) -> dict:
    """Validate package XML, relationships, layout links and presentation slide count."""
    path = Path(path); errors = []
    if not path.is_file() or not zipfile.is_zipfile(path):
        return {"ok": False, "errors": ["not a zip/pptx"], "slides": 0}
    with zipfile.ZipFile(path) as zf:
        parts = {n: zf.read(n) for n in zf.namelist()}
    for required in ("[Content_Types].xml", "_rels/.rels", "ppt/presentation.xml", "ppt/_rels/presentation.xml.rels"):
        if required not in parts:
            errors.append("missing " + required)
    if errors:
        return {"ok": False, "errors": errors, "slides": 0}
    for name, data in parts.items():
        if name.endswith(".xml") or name.endswith(".rels"):
            try:
                ET.fromstring(data)
            except ET.ParseError as exc:
                errors.append("bad XML %s: %s" % (name, exc))
    try:
        ordered = _ordered_slides(parts)
    except Exception as exc:
        ordered = []; errors.append("invalid presentation slide list: %s" % exc)
    if expected_slides is not None and len(ordered) != expected_slides:
        errors.append("presentation has %d slides, expected %d" % (len(ordered), expected_slides))
    for rel_name, data in parts.items():
        if not rel_name.endswith(".rels"):
            continue
        if rel_name == "_rels/.rels":
            source = ""
        else:
            source = rel_name.replace("/_rels/", "/")[:-5]
        try:
            rr = _rels_root(data)
            for r in _rel_items(rr):
                if r.get("TargetMode") == "External":
                    continue
                target = _resolve(source, r.get("Target", ""))
                if target not in parts:
                    errors.append("unresolved %s -> %s" % (rel_name, target))
        except Exception as exc:
            errors.append("bad relationships %s: %s" % (rel_name, exc))
    for slide in ordered:
        rel_name = _rels_name(slide)
        rr = _rels_root(parts.get(rel_name, b"<Relationships xmlns='%s'/>" % PR.encode()))
        if not any(r.get("Type", "").endswith("/slideLayout") for r in _rel_items(rr)):
            errors.append("slide lacks layout relationship: " + slide)
    linked_notes = []
    for slide in ordered:
        rel_name = _rels_name(slide)
        rr = _rels_root(parts.get(rel_name, b"<Relationships xmlns='%s'/>" % PR.encode()))
        for r in _rel_items(rr):
            if r.get("Type", "").endswith("/notesSlide"):
                target = _resolve(slide, r.get("Target", ""))
                if target in parts:
                    linked_notes.append(target)
    notes = len(linked_notes)
    if notes != len(ordered):
        errors.append("linked notes count %d differs from slide count %d" % (notes, len(ordered)))
    return {"ok": not errors, "errors": errors, "slides": len(ordered), "notes": notes}


def slide_texts(path: Path) -> list[list[str]]:
    """Return visible text per presentation-ordered slide for real before/after diffs."""
    with zipfile.ZipFile(path) as zf:
        parts = {n: zf.read(n) for n in zf.namelist()}
    return [[t.text or "" for t in _xml(parts[name]).findall(".//{%s}t" % A)] for name in _ordered_slides(parts)]


def audit_layout(path: Path, expected_slides: int | None = None) -> dict:
    """Conservative geometry/overflow heuristic; never substitutes for rendered review."""
    with zipfile.ZipFile(path) as zf:
        parts = {n: zf.read(n) for n in zf.namelist()}
    width, height = _slide_size(parts); ordered = _ordered_slides(parts); pages = []
    for idx, name in enumerate(ordered, start=1):
        root = _xml(parts[name]); shapes = []
        for sp, typ, shape_name in _shape_records(root):
            xf = sp.find("./{%s}spPr/{%s}xfrm" % (P, A))
            texts = [t.text or "" for t in sp.findall(".//{%s}t" % A)]
            if xf is None:
                shapes.append({"shape": shape_name, "geometry": "inherited; overflow not measurable"})
                continue
            off, ext = xf.find("{%s}off" % A), xf.find("{%s}ext" % A)
            if off is None or ext is None:
                continue
            x, y, cx, cy = int(off.get("x", 0)), int(off.get("y", 0)), int(ext.get("cx", 0)), int(ext.get("cy", 0))
            sizes = [int(r.get("sz")) / 100 for r in sp.findall(".//{%s}rPr" % A) if r.get("sz", "").isdigit()]
            font = max(sizes or ([24] if typ in {"title", "ctrTitle"} else [18]))
            weighted = sum(sum(1.0 if ord(c) > 255 else .55 for c in text) for text in texts)
            chars_per_line = max(1.0, cx / 12700 / font)
            lines = max(1, int(weighted / chars_per_line) + 1) + max(0, len(texts)-1)
            needed = lines * font * 1.18 + 8
            available = cy / 12700
            outside = x < 0 or y < 0 or x+cx > width or y+cy > height
            overflow = bool(texts) and needed > available * 1.08
            shapes.append({"shape": shape_name, "outside_slide": outside, "overflow_risk": overflow,
                           "font_pt_max": font, "estimated_height_pt": round(needed, 1),
                           "available_height_pt": round(available, 1), "characters": sum(map(len, texts))})
        pages.append({"slide": idx, "part": name, "shapes": shapes,
                      "overflow_risk": any(s.get("overflow_risk") for s in shapes),
                      "outside_slide": any(s.get("outside_slide") for s in shapes)})
    return {"ok": len(ordered) == (expected_slides if expected_slides is not None else len(ordered))
            and not any(p["overflow_risk"] or p["outside_slide"] for p in pages),
            "slide_size": [width, height], "slides": pages,
            "overflow_slides": [p["slide"] for p in pages if p["overflow_risk"]],
            "outside_slides": [p["slide"] for p in pages if p["outside_slide"]],
            "note": "heuristic only; inspect actual PDF/PNG when available"}
