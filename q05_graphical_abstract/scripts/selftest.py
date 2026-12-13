"""Cue/overflow/reading-order regression and isolated synthetic smoke."""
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
    base = Path(os.environ.get("ZZU_SELFTEST_TMP", tempfile.gettempdir())) / ("zzu_q05_" + uuid.uuid4().hex)
    base.mkdir(parents=True)
    try:
        yield str(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main():
    assert all(not items for items in core._blocks("resulting values were archived without interpretation.").values())
    assert len(core.C.sentence_spans("Results show 3.5 mV. Conclusion follows.")) == 2
    lines, omitted = core._block_lines([{"text": "结果：显示" + "很长" * 180}])
    assert len(lines) == 8 and omitted > 0 and "block_manifest" in lines[-1]
    text = "研究背景：示例问题需要解决。方法：采用通用流程测量样本。结果：样本响应提高 12%。结论：该方法具有应用意义。"
    blocks = core._blocks(text)
    assert all(blocks[name] for name in ("question", "method", "result", "conclusion"))
    with _workspace() as td:
        base = Path(td)
        inp, out, work = base / "input", base / "output", base / "work"
        inp.mkdir()
        (inp / "case.json").write_text(json.dumps({"case_id": "SYNTHETIC_Q05", "output_contract": {
            "editable_source": "", "exported_previews": "", "required_but_absent": ""}}), encoding="utf-8")
        (inp / "task.md").write_text("制作单页可编辑图形摘要。", encoding="utf-8")
        (inp / "abstract.txt").write_text(text, encoding="utf-8")
        env = dict(os.environ, PG_INPUT_DIR=str(inp), PG_OUTPUT_DIR=str(out), PG_WORK_DIR=str(work), PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([sys.executable, "-B", str(ROOT / "src" / "reproduce.py")], cwd=ROOT, env=env,
                              capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        assert result["case_id"] == "SYNTHETIC_Q05" and result["required_but_absent"] == ""
        assert result["self_check"]["blocks_nonempty"] == 4
        assert result["self_check"]["reading_order_correct"] and result["self_check"]["max_displayed_lines"] <= 8
        manifest = json.loads((out / "block_manifest.json").read_text(encoding="utf-8"))
        for name in ("question", "method", "result", "conclusion"):
            assert all(item["quote"] in text for item in manifest[name]["items"])
        root = ET.parse(result["editable_source"]).getroot()
        edges = [el.attrib["data-reading-edge"] for el in root.iter() if "data-reading-edge" in el.attrib]
        assert edges == ["question-to-method", "method-to-result", "result-to-conclusion"]
        assert result["self_check"]["layout_ok"], manifest["layout_audit"]
        for preview in result["exported_previews"]:
            p = Path(preview)
            magic = p.read_bytes()[:8]
            assert (p.suffix == ".png" and magic.startswith(b"\x89PNG")) or (p.suffix == ".pdf" and magic.startswith(b"%PDF"))
        print("Q05 PASS", json.dumps({"blocks": 4, "reading_order": "Q-M-R-C", "bounded_lines": 8,
                                     "omission_notice": "passed", "previews": len(result["exported_previews"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
