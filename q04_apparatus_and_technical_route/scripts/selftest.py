"""Flow/connection/step-order regression and synthetic entrypoint smoke."""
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
    base = Path(os.environ.get("ZZU_SELFTEST_TMP", tempfile.gettempdir())) / ("zzu_q04_" + uuid.uuid4().hex)
    base.mkdir(parents=True)
    try:
        yield str(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main():
    text = "1) 进料泵连接反应器。\n2) 从进料泵泵入反应器。\n3) 然后加热反应器并收集样本。"
    units, steps, flows, rejected = core._units_and_steps(text)
    assert [u["label"] for u in units] == ["进料泵", "反应器"]
    assert [s["source_number"] for s in steps] == [1, 2, 3]
    edges = core._flow_edges(flows, [u["label"] for u in units])
    assert {(e["kind"], e["direction"]) for e in edges} == {("connection", "unspecified"), ("flow", "forward")}
    spaced = "步骤 1：连接装置 A 与装置 B。步骤 2：将样品转移进入反应器。步骤 3：使用探测器测量。"
    spaced_units, spaced_steps, _, _ = core._units_and_steps(spaced)
    assert len(spaced_steps) == 3, spaced_steps
    assert {"装置 A", "装置 B"}.issubset({u["label"] for u in spaced_units}), spaced_units
    with _workspace() as td:
        base = Path(td)
        inp, out, work = base / "input", base / "output", base / "work"
        inp.mkdir()
        (inp / "case.json").write_text(json.dumps({"case_id": "SYNTHETIC_Q04", "output_contract": {
            "editable_source": "", "exported_previews": "", "required_but_absent": ""}}), encoding="utf-8")
        (inp / "task.md").write_text("绘制装置与技术路线图，区分连接和物料流向。", encoding="utf-8")
        (inp / "method.txt").write_text(text, encoding="utf-8")
        env = dict(os.environ, PG_INPUT_DIR=str(inp), PG_OUTPUT_DIR=str(out), PG_WORK_DIR=str(work), PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([sys.executable, "-B", str(ROOT / "src" / "reproduce.py")], cwd=ROOT, env=env,
                              capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        assert result["case_id"] == "SYNTHETIC_Q04" and result["required_but_absent"] == ""
        manifest = json.loads((out / "apparatus_route_manifest.json").read_text(encoding="utf-8"))
        assert [s["source_number"] for s in manifest["steps"]] == [1, 2, 3]
        assert len(manifest["flow_edges"]) == 2
        root = ET.parse(result["editable_source"]).getroot()
        connection = next(el for el in root.iter() if el.attrib.get("data-flow-kind") == "connection")
        flow = next(el for el in root.iter() if el.attrib.get("data-flow-kind") == "flow")
        assert "marker-end" not in connection.attrib and "marker-end" in flow.attrib
        assert result["self_check"]["layout_ok"], manifest["layout_audit"]
        for preview in result["exported_previews"]:
            p = Path(preview)
            magic = p.read_bytes()[:8]
            assert (p.suffix == ".png" and magic.startswith(b"\x89PNG")) or (p.suffix == ".pdf" and magic.startswith(b"%PDF"))
        print("Q04 PASS", json.dumps({"steps": len(steps), "connection_has_no_arrow": True,
                                     "flow_has_arrow": True, "previews": len(result["exported_previews"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
