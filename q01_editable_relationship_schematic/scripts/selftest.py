"""Synthetic regression/smoke test; writes only to an OS temporary directory."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import core  # noqa: E402


@contextmanager
def _workspace():
    base = Path(os.environ.get("ZZU_SELFTEST_TMP", tempfile.gettempdir())) / ("zzu_q01_" + uuid.uuid4().hex)
    base.mkdir(parents=True)
    try:
        yield str(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main():
    text = "KINASA 激活 KINASB。KINASB 抑制 KINASC。KINASC 与 KINASA 结合。GROUPA 包含 KINASC。KINASA 不抑制 KINASC。"
    rels, rejected = core._relations(text, ["KINASA", "KINASB", "KINASC", "GROUPA"])
    assert {(r["source"], r["target"], r["kind"]) for r in rels} >= {
        ("KINASA", "KINASB", "activation"), ("KINASB", "KINASC", "inhibition"),
        ("KINASC", "KINASA", "association"), ("GROUPA", "KINASC", "containment")}
    assert len(rejected) == 1 and all(r["kind"] != "inhibition" or r["source"] != "KINASA" or r["target"] != "KINASC" for r in rels)
    spaced = "蛋白 A 抑制蛋白 B。"
    spaced_entities = core._entities(spaced)
    spaced_rels, _ = core._relations(spaced, [e["label"] for e in spaced_entities])
    assert any(r["source"] == "蛋白 A" and r["target"] == "蛋白 B" for r in spaced_rels), spaced_entities
    with _workspace() as td:
        base = Path(td)
        inp, out, work = base / "input", base / "output", base / "work"
        inp.mkdir()
        (inp / "case.json").write_text(json.dumps({"case_id": "SYNTHETIC_Q01", "output_contract": {
            "editable_source": "", "exported_previews": "", "required_but_absent": ""}}), encoding="utf-8")
        (inp / "task.md").write_text("生成关系图，并将“旧标签”改为“新标签”。", encoding="utf-8")
        (inp / "material.txt").write_text(text, encoding="utf-8")
        original = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 100"><g id="labels"><text x="20" y="50">旧标签</text></g></svg>'
        (inp / "source.svg").write_text(original, encoding="utf-8")
        env = dict(os.environ, PG_INPUT_DIR=str(inp), PG_OUTPUT_DIR=str(out), PG_WORK_DIR=str(work), PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([sys.executable, "-B", str(ROOT / "src" / "reproduce.py")], cwd=ROOT, env=env,
                              capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        assert result["case_id"] == "SYNTHETIC_Q01" and "required_but_absent" in result
        assert result["required_but_absent"] == "" and result["status"] == "partial"
        assert result["self_check"]["relations_with_sentence_evidence"] == result["self_check"]["relations"]
        assert result["self_check"]["negated_statements_rejected"] == 1
        assert result["self_check"]["layout_ok"], result["self_check"]
        svg = Path(result["editable_source"])
        root = ET.parse(svg).getroot()
        assert any(el.attrib.get("data-role") == "containment-diamond" for el in root.iter())
        assert any(el.attrib.get("data-role") == "inhibition-tbar" for el in root.iter())
        manifest = json.loads((out / "element_manifest.json").read_text(encoding="utf-8"))
        for rel in manifest["relations"]:
            assert rel["evidence"]["quote"] in text
        edited = out / "source_1_edited.svg"
        assert edited.is_file() and "新标签" in edited.read_text(encoding="utf-8")
        assert (inp / "source.svg").read_text(encoding="utf-8") == original
        for preview in result["exported_previews"]:
            p = Path(preview)
            data = p.read_bytes()[:8]
            assert (p.suffix == ".png" and data.startswith(b"\x89PNG")) or (p.suffix == ".pdf" and data.startswith(b"%PDF"))
        print("Q01 PASS", json.dumps({"relations": len(rels), "previews": len(result["exported_previews"]),
                                     "source_edit": "passed", "layout": "passed"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
