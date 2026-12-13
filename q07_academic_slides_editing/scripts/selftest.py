"""Synthetic Q7 regression: edit the actual starting deck, not a new default deck."""
from __future__ import annotations
import base64,json,os,shutil,subprocess,sys,tempfile,uuid,zipfile
from contextlib import contextmanager
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
@contextmanager
def workspace():
 base=Path(os.environ.get("PG_SELFTEST_ROOT") or tempfile.gettempdir()); base.mkdir(parents=True,exist_ok=True)
 path=base/("q07_synth_"+uuid.uuid4().hex); path.mkdir()
 try: yield str(path)
 finally: shutil.rmtree(path,ignore_errors=True)
sys.path.insert(0,str(ROOT/"scripts")); import pptx_util as X
PNG=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFElEQVR4nGP8z8DAwMDAxMDAwMDAAAANHQEDasKb6QAAAABJRU5ErkJggg==")
def main():
 with workspace() as td:
  root=Path(td); inp=root/"input"; out=root/"output"; work=root/"work"; inp.mkdir(exist_ok=True)
  start=inp/"starting_deck.pptx"; X.generate_minimal([{"title":"Old title","bullets":["Old body must be edited"],"notes":"old"},{"title":"Old result","bullets":["Old evidence"],"notes":"old"}],start)
  with zipfile.ZipFile(start) as z: parts={n:z.read(n) for n in z.namelist()}
  parts["ppt/media/original.png"]=PNG
  with zipfile.ZipFile(start,"w",zipfile.ZIP_DEFLATED) as z:
   for n,b in parts.items(): z.writestr(n,b)
  original=X._file_sha(start)
  (inp/"material.txt").write_text("研究问题：合成材料需要验证真实编辑链路。\n方法：保留起始页面版式并更新文字。\n结果：合成结果为 2.5 倍，仅用于测试。\n限制：不推断正式科研结论。\n",encoding="utf-8")
  case={"case_id":"SYNTH_Q07","starting_deck":"starting_deck.pptx","slide_count":4,"duration_min":8,"output_contract":{"editable_source":"","edit_log":"","exported_previews":""}}
  (inp/"case.json").write_text(json.dumps(case,ensure_ascii=False),encoding="utf-8"); (inp/"task.md").write_text("编辑真实起始 deck，4页，8分钟；这是合成自检。",encoding="utf-8")
  env=os.environ.copy(); env.update(PG_INPUT_DIR=str(inp),PG_OUTPUT_DIR=str(out),PG_WORK_DIR=str(work))
  proc=subprocess.run([sys.executable,str(ROOT/"scripts"/"run.py")],env=env,capture_output=True,text=True,timeout=120); assert proc.returncode==0,(proc.stdout,proc.stderr)
  r=json.loads((out/"result.json").read_text(encoding="utf-8")); p=Path(r["editable_source"]); check=X.validate(p,4)
  assert check["ok"] and check["notes"]==4,check
  assert r["self_check"]["starting_deck_used"] and r["self_check"]["starting_deck_modified"]
  assert r["self_check"]["base_mode"]=="starting_deck_edit" and Path(r["self_check"]["base_deck"])==start
  assert X._file_sha(start)==original and X._file_sha(p)!=original
  log=json.loads((out/"edit_log.json").read_text(encoding="utf-8")); assert len(log["page_diff"])==4 and log["starting_sha256"]==original
  ev=json.loads((out/"evidence_map.json").read_text(encoding="utf-8")); assert ev["adaptation"]["preservation"]["original_media_preserved"]
  visible="\n".join(t for row in X.slide_texts(p) for t in row); assert "2.5 倍" in visible and "Old body must be edited" not in visible
  if r["status"]=="partial": assert r["self_check"]["preview_count"]==0 or r["self_check"]["overflow_slides"]
  print("Q07 SYNTH PASS",json.dumps({"status":r["status"],"slides":4,"notes":4,"diffs":4,"base":"starting_deck"},ensure_ascii=False))
if __name__=="__main__": main()
