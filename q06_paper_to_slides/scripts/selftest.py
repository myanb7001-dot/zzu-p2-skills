"""Executable synthetic smoke test; artifacts stay in a temporary directory."""
from __future__ import annotations
import base64, json, os, shutil, subprocess, sys, tempfile, uuid, zipfile
from contextlib import contextmanager
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
@contextmanager
def workspace():
    base = Path(os.environ.get("PG_SELFTEST_ROOT") or tempfile.gettempdir())
    base.mkdir(parents=True, exist_ok=True)
    path = base / ("q06_synth_" + uuid.uuid4().hex)
    path.mkdir()
    try:
        yield str(path)
    finally:
        shutil.rmtree(path, ignore_errors=True)
sys.path.insert(0, str(ROOT / "scripts"))
import pptx_util as X
import slides_common as S
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFElEQVR4nGP8z8DAwMDAxMDAwMDAAAANHQEDasKb6QAAAABJRU5ErkJggg==")
def add_media(path):
    with zipfile.ZipFile(path) as z: parts={n:z.read(n) for n in z.namelist()}
    parts["ppt/media/original.png"] = PNG
    with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED) as z:
        for n,b in parts.items(): z.writestr(n,b)
def main():
    with workspace() as td:
        root=Path(td); inp=root/"input"; out=root/"output"; work=root/"work"; inp.mkdir(exist_ok=True)
        template=inp/"template.pptx"
        X.generate_minimal([{"title":"Template cover","bullets":["placeholder"],"notes":"old"},{"title":"Template body","bullets":["placeholder"],"notes":"old"}],template); add_media(template)
        original=X._file_sha(template); (inp/"figure_1.png").write_bytes(PNG)
        (inp/"paper.txt").write_text("[[PAGE 1]]\n研究问题：本合成材料询问方法是否改善合成指标。\n方法：采用两轮合成流程并保留全部对照。\n结果：如图1所示，合成指标从 1.0 升至 1.7（70%）。\n限制：合成样本仅用于接口自检，不能外推。\n结论：在该合成设定内观察到指标改善。\n",encoding="utf-8")
        case={"case_id":"SYNTH_Q06","slide_count":7,"duration_min":10,"audience":"同行","output_contract":{"editable_source":"","evidence_map":"","exported_previews":"","custom_required":""}}
        (inp/"case.json").write_text(json.dumps(case,ensure_ascii=False),encoding="utf-8")
        (inp/"task.md").write_text("合成冒烟测试：7页，10分钟，听众为同行；按论文证据生成，不代表官方案例。",encoding="utf-8")
        env=os.environ.copy(); env.update(PG_INPUT_DIR=str(inp),PG_OUTPUT_DIR=str(out),PG_WORK_DIR=str(work))
        proc=subprocess.run([sys.executable,str(ROOT/"scripts"/"run.py")],env=env,capture_output=True,text=True,timeout=120)
        assert proc.returncode==0,(proc.stdout,proc.stderr)
        r=json.loads((out/"result.json").read_text(encoding="utf-8")); p=Path(r["editable_source"])
        assert r["case_id"]=="SYNTH_Q06" and "custom_required" in r
        assert r["status"] in {"partial","success"} and r["status"]!="failed",r
        check=X.validate(p,7); assert check["ok"] and check["notes"]==7,check
        assert X._file_sha(template)==original
        ev=json.loads((out/"evidence_map.json").read_text(encoding="utf-8"))
        assert ev["adaptation"]["preservation"]["original_media_preserved"]
        assert ev["base_mode"]=="template_adaptation" and not r["self_check"]["evidence_quote_failures"]
        chain=json.loads((out/"claim_chain.json").read_text(encoding="utf-8"))
        assert not chain["missing_roles"] and len(chain["chain"])==5,chain
        assert any(s.get("image_kind") for s in ev["slides"]), "figure was not inserted"
        visible="\n".join(t for row in X.slide_texts(p) for t in row)
        assert "1.0 升至 1.7（70%）" in visible and "讲述任务" not in visible
        with zipfile.ZipFile(p) as z:
            notes="".join(z.read(n).decode("utf-8") for n in z.namelist() if n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml"))
        assert "讲述任务" in notes
        if r["status"]=="success": assert r["self_check"]["rendered_pdf_pages"]==7 or r["self_check"]["rendered_png_pages"]==7
        else: assert any("preview" in x for x in r["uncertainty"]) or r["self_check"]["overflow_slides"]
        english=S.sentences_from([{"path":str(inp/"paper.txt"),"status":"ok","text":"We show in Fig. 1 that the synthetic result remains source-bound."}])
        assert len(english)==1 and english[0]["refs"][0]["number"]=="1",english
        print("Q06 SYNTH PASS",json.dumps({"status":r["status"],"slides":7,"notes":7,"visual_pages":r["self_check"]["pages_with_visual_evidence"],"previews":r["self_check"]["preview_count"]},ensure_ascii=False))
if __name__=="__main__": main()
