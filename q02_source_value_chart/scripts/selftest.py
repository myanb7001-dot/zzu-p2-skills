"""Signed/missing/error semantics regression plus isolated entrypoint smoke."""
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
    base = Path(os.environ.get("ZZU_SELFTEST_TMP", tempfile.gettempdir())) / ("zzu_q02_" + uuid.uuid4().hex)
    base.mkdir(parents=True)
    try:
        yield str(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main():
    assert core._error_kind("dose (uM)") == ""
    assert core._error_kind("response (mV)") == ""
    assert core._error_kind("SE (mV)") == "sem"
    assert core._error_kind("95% CI lower (mV)") == "ci_lower"
    table = {"file": "synthetic.csv", "sheet": "", "sha": "", "rows": [
        ["Group", "Response (mV)", "SD (mV)"], ["A", "-2", "0.5"],
        ["B", "0", ""], ["C", "3", "0.25"], ["D", "NA", "0.1"]]}
    issues = []
    header, series, data, text_cols = core._parse_rows(table)
    assert len([s for s in series if not s["is_error"]]) == 1
    assert data[0]["values"][1] == -2 and data[1]["values"][1] == 0
    assert 1 not in data[3]["values"] and data[3]["states"][1] == "missing"
    ci_table = {"file": "synthetic_ci.csv", "rows": [
        ["Group", "Response (mV)", "95% CI lower (mV)", "95% CI upper (mV)"],
        ["A", "2", "1", "3"]]}
    _, ci_series, ci_data, _ = core._parse_rows(ci_table)
    ci_result = {"uncertainty": []}
    core._associate_errors(ci_series, ci_table, ci_result)
    ci_value = next(s for s in ci_series if not s["is_error"])
    intervals = core._intervals(ci_data[0], ci_value, ci_table, ci_result)
    assert len(intervals) == 1 and intervals[0][0][:2] == (1, 3)  # absolute CI, not 2 +/- 1/3
    assert "ci" in intervals[0][0][2]
    with _workspace() as td:
        base = Path(td)
        inp, out, work = base / "input", base / "output", base / "work"
        inp.mkdir()
        (inp / "case.json").write_text(json.dumps({"case_id": "SYNTHETIC_Q02", "output_contract": {
            "editable_source": "", "exported_previews": "", "required_but_absent": ""}}), encoding="utf-8")
        (inp / "task.md").write_text("按源表绘制带误差线的可编辑图。", encoding="utf-8")
        (inp / "values.csv").write_text("\n".join(",".join(row) for row in table["rows"]), encoding="utf-8")
        env = dict(os.environ, PG_INPUT_DIR=str(inp), PG_OUTPUT_DIR=str(out), PG_WORK_DIR=str(work), PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([sys.executable, "-B", str(ROOT / "src" / "reproduce.py")], cwd=ROOT, env=env,
                              capture_output=True, text=True, timeout=120)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        assert result["case_id"] == "SYNTHETIC_Q02" and result["required_but_absent"] == ""
        mapping_files = result.get("evidence_map", result["outputs"].get("evidence_map", []))
        assert mapping_files and all(Path(p).is_file() for p in mapping_files)
        check = result.get("chart_checks", result["outputs"].get("chart_checks", []))[0]
        assert check["actual_value_marks"] == 3 and check["missing_value_cells"] == 1
        assert check["negative_values"] == 1 and check["zero_values"] == 1
        assert check["error_bars"] == 2 and check["legend_entries"] == 1
        root = ET.parse(result["editable_source"]).getroot()
        baseline = next(float(el.attrib["y1"]) for el in root.iter() if el.attrib.get("data-role") == "zero-baseline")
        negative = next(el for el in root.iter() if el.attrib.get("data-value") == "-2" and el.tag.endswith("rect"))
        positive = next(el for el in root.iter() if el.attrib.get("data-value") == "3" and el.tag.endswith("rect"))
        zero = next(el for el in root.iter() if el.attrib.get("data-value") == "0" and el.attrib.get("data-zero") == "true")
        assert abs(float(negative.attrib["y"]) - baseline) < 0.01 and float(negative.attrib["height"]) > 0
        assert abs(float(positive.attrib["y"]) + float(positive.attrib["height"]) - baseline) < 0.01
        assert abs(float(zero.attrib["y1"]) - baseline) < 0.01
        errors = [el for el in root.iter() if el.attrib.get("data-role") == "error"]
        assert len(errors) == 2 and all(el.attrib["data-error-kind"] == "sd" for el in errors)
        assert len([el for el in root.iter() if el.attrib.get("data-role") == "missing"]) == 1
        assert result["self_check"]["layout_ok"], check["layout_audit"]
        for preview in result["exported_previews"]:
            p = Path(preview)
            data_bytes = p.read_bytes()[:8]
            assert (p.suffix == ".png" and data_bytes.startswith(b"\x89PNG")) or (p.suffix == ".pdf" and data_bytes.startswith(b"%PDF"))
        print("Q02 PASS", json.dumps({"negative": "below zero", "zero": "baseline", "missing": "NA/no bar",
                                     "SD_error_bars": len(errors), "previews": len(result["exported_previews"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
