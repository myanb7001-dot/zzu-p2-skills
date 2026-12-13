"""Synthetic Q9 regression for real template inheritance and media preservation."""
from __future__ import annotations
import base64,json,os,shutil,subprocess,sys,tempfile,uuid,zipfile
from contextlib import contextmanager
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
@contextmanager
def workspace():
 base=Path(os.environ.get("PG_SELFTEST_ROOT") or tempfile.gettempdir()); base.mkdir(parents=True,exist_ok=True)
 path=base/("q09_synth_"+uuid.uuid4().hex); path.mkdir()
 try: yield str(path)
 finally: shutil.rmtree(path,ignore_errors=True)
sys.path.insert(0,str(ROOT/"scripts")); import pptx_util as X
PNG=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFElEQVR4nGP8z8DAwMDAxMDAwMDAAAANHQEDasKb6QAAAABJRU5ErkJggg==")
def main():
 with workspace() as td:
  root=Path(td); inp=root/"input"; out=root/"output"; work=root/"work"; inp.mkdir(exist_ok=True)
  template=inp/"frozen_template.pptx"; X.generate_minimal([{"title":"Cover","bullets":["placeholder"],"notes":"old"},{"title":"Body","bullets":["placeholder"],"notes":"old"}],template)
  with zipfile.ZipFile(template) as z: parts={n:z.read(n) for n in z.namelist()}
  parts["ppt/media/original.png"]=PNG
  with zipfile.ZipFile(template,"w",zipfile.ZIP_DEFLATED) as z:
   for n,b in parts.items(): z.writestr(n,b)
  protected={n:__import__('hashlib').sha256(b).hexdigest() for n,b in parts.items() if n.startswith(("ppt/slideMasters/","ppt/slideLayouts/","ppt/theme/","ppt/media/"))}
  original=X._file_sha(template); (inp/"figure_1.png").write_bytes(PNG)
  (inp/"material.txt").write_text("[[PAGE 2]]\n研究问题：合成材料用于模板适配测试。\n方法：保留母版版式主题并更新正文。\n结果：图1对应合成结果 3.0 单位。\n限制：不将合成结果用于正式结论。\n",encoding="utf-8")
  case={"case_id":"SYNTH_Q09","template":"frozen_template.pptx","slide_count":5,"duration_min":8,"output_contract":{"editable_source":"","layout_checks":"","render_report":""}}
  (inp/"case.json").write_text(json.dumps(case,ensure_ascii=False),encoding="utf-8"); (inp/"task.md").write_text("将材料套入指定模板，5页，8分钟；合成自检。",encoding="utf-8")
  env=os.environ.copy(); env.update(PG_INPUT_DIR=str(inp),PG_OUTPUT_DIR=str(out),PG_WORK_DIR=str(work))
  proc=subprocess.run([sys.executable,str(ROOT/"scripts"/"run.py")],env=env,capture_output=True,text=True,timeout=120); assert proc.returncode==0,(proc.stdout,proc.stderr)
  r=json.loads((out/"result.json").read_text(encoding="utf-8")); p=Path(r["editable_source"]); check=X.validate(p,5)
  assert check["ok"] and check["notes"]==5,check; assert X._file_sha(template)==original
  with zipfile.ZipFile(p) as z: after={n:__import__('hashlib').sha256(z.read(n)).hexdigest() for n in protected}
  assert after==protected, "protected template parts changed"
  checks=json.loads((out/"layout_checks.json").read_text(encoding="utf-8")); assert checks["protected_part_preservation"]["original_media_preserved"]
  assert checks["actual_slide_count"]==checks["requested_slide_count"]==checks["batch_slides_filled"]==5
  assert not checks["figure_number_check"]["unsupported_slide_references"] and checks["visual_bindings"]
  assert r["self_check"]["input_template_used"] and r["self_check"]["protected_parts_preserved"]
  empty=root/"zero_slide_template.pptx"; X.generate_minimal([],empty)
  filled=root/"zero_filled.pptx"; X.adapt_template(empty,[{"title":"A","bullets":["B"],"notes":"N"},{"title":"C","bullets":["D"],"notes":"M"}],filled)
  assert X.validate(filled,2)["ok"], "zero-slide template adaptation failed"
  overflow=root/"overflow.pptx"; X.generate_minimal([{"title":"T","bullets":["长"*2000],"notes":"N"}],overflow)
  assert X.audit_layout(overflow,1)["overflow_slides"]==[1], "overflow heuristic failed to catch dense text"
  print("Q09 SYNTH PASS",json.dumps({"status":r["status"],"slides":5,"notes":5,"protected_parts":len(protected),"visual_bindings":len(checks["visual_bindings"])},ensure_ascii=False))
if __name__=="__main__": main()
