"""Synthetic Q8 regression for audience weighting, exact timing and real notes."""
from __future__ import annotations
import json,os,shutil,subprocess,sys,tempfile,uuid,zipfile
from contextlib import contextmanager
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
@contextmanager
def workspace():
 base=Path(os.environ.get("PG_SELFTEST_ROOT") or tempfile.gettempdir()); base.mkdir(parents=True,exist_ok=True)
 path=base/("q08_synth_"+uuid.uuid4().hex); path.mkdir()
 try: yield str(path)
 finally: shutil.rmtree(path,ignore_errors=True)
sys.path.insert(0,str(ROOT/"scripts")); import pptx_util as X; import core

def main():
 with workspace() as td:
  root=Path(td); inp=root/"input"; out=root/"output"; work=root/"work"; inp.mkdir(exist_ok=True)
  X.generate_minimal([{"title":"Template","bullets":["placeholder"],"notes":"old"}],inp/"template.pptx")
  (inp/"material.txt").write_text("研究问题：需要向评审解释合成研究的问题。\n方法：采用可复核的合成方法与对照。\n结果：结果显示合成指标提高 20%。\n限制：当前假设仅覆盖合成测试范围。\n结论：证据支持限定范围内的合成结论。\n",encoding="utf-8")
  case={"case_id":"SYNTH_Q08","slide_count":6,"duration_min":7,"audience":"项目评审专家","output_contract":{"editable_source":"","timing_plan":"","qa_preparation":""}}
  (inp/"case.json").write_text(json.dumps(case,ensure_ascii=False),encoding="utf-8"); (inp/"task.md").write_text("为项目评审专家组织6页、7分钟汇报；合成自检。",encoding="utf-8")
  env=os.environ.copy(); env.update(PG_INPUT_DIR=str(inp),PG_OUTPUT_DIR=str(out),PG_WORK_DIR=str(work))
  proc=subprocess.run([sys.executable,str(ROOT/"scripts"/"run.py")],env=env,capture_output=True,text=True,timeout=120); assert proc.returncode==0,(proc.stdout,proc.stderr)
  r=json.loads((out/"result.json").read_text(encoding="utf-8")); p=Path(r["editable_source"]); assert X.validate(p,6)["ok"]
  assert r["self_check"]["audience_profile"]=="reviewer" and r["self_check"]["time_exact"] and r["self_check"]["time_sum"]==7.0
  timing=json.loads((out/"timing_plan.json").read_text(encoding="utf-8")); assert len(timing["pages"])==6 and abs(sum(x["minutes"] for x in timing["pages"])-7)<.001
  assert all(x["minutes"]>0 for x in timing["pages"]); assert r["self_check"]["qa_items"]>=1
  with zipfile.ZipFile(p) as z: notes="".join(z.read(n).decode("utf-8") for n in z.namelist() if n.startswith("ppt/notesSlides/notesSlide") and n.endswith(".xml"))
  assert "项目评审专家" in notes and "min" in notes
  # Directly catch rounding regression independently of the full run.
  vals=core.allocate([{"role":"title"}]+[{"role":"result"}]*4+[{"role":"close"}],7,"reviewer"); assert abs(sum(vals)-7)<.001
  minimal=root/"minimal_fallback.pptx"; X.generate_minimal([{"title":"A","bullets":["B"],"notes":"N"},{"title":"C","bullets":["D"],"notes":"M"}],minimal)
  fallback_check=X.validate(minimal,2); assert fallback_check["ok"] and fallback_check["notes"]==2,fallback_check
  print("Q08 SYNTH PASS",json.dumps({"status":r["status"],"slides":6,"minutes":r["self_check"]["time_sum"],"qa":r["self_check"]["qa_items"]},ensure_ascii=False))
if __name__=="__main__": main()
