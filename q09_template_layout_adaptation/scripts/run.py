"""Harness entrypoint: read /input, build draft artifacts, write /app/output/result.json."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C
import core

SKILL_ID = "zzu-p2-q09"


def main() -> int:
    case, task, issues = C.load_case()
    result = C.new_result(case, task, SKILL_ID)
    result["uncertainty"].extend(issues)
    materials = []
    for p in C.discover_materials():
        r = C.read_material(p)
        r["path"] = str(p)
        materials.append(r)
        if r.get("partial_note"):
            result["uncertainty"].append(r["partial_note"])
        elif r.get("status") != "ok":
            result["uncertainty"].append("material %s: %s; %s" % (p.name, r.get("status", "unknown"), r.get("note", "not read")))
    ctx = {"case": case, "task": task, "issues": issues, "materials": materials,
          "result": result, "input_dir": C.INPUT_DIR, "work_dir": C.WORK_DIR,
          "out_dir": C.OUTPUT_DIR}
    try:
        C.WORK_DIR.mkdir(parents=True, exist_ok=True)
        payload = core.build(ctx, result)
    except Exception as exc:  # honest partial delivery, never a fabricated success
        result["status"] = "failed"
        result["uncertainty"].append("build raised %s: %s" % (type(exc).__name__, exc))
        payload = {"error": str(exc)}
    if result["status"] != "failed":
        result["status"] = "success" if result["self_check"].get("ok", False) else "partial"
    path = C.finalize_result(result, case, payload)
    print("result.json ->", path)
    return 0 if result["status"] != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
