"""Fixed, reviewed diagnostic Worker used only for A2 runtime lifecycle smoke tests.
Not a modeling Skill and never executes user-provided code/commands. Only mode echo|fail|sleep.
"""
from pathlib import Path
import argparse,json,time,sys,os,hashlib
def utc(): return __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--request",required=True); a=ap.parse_args(); req=json.loads(Path(a.request).read_text(encoding="utf-8")); p=req["params"]; mode=p.get("mode","echo"); delay=float(p.get("delay_sec",0)); marker=str(p.get("marker",""))[:256]; out=Path(req["output_dir"]); cp=Path(req["checkpoint_dir"]); out.mkdir(parents=True,exist_ok=True); cp.mkdir(parents=True,exist_ok=True); started=utc()
    def checkpoint(seq,step,units):
        d={"schema_version":"1.0","checkpoint_id":f"cp-{seq:03d}","job_id":req["job_id"],"sequence":seq,"created_utc":utc(),"kind":"progress","step":step,"path":f"step-{seq:03d}.json","sha256":hashlib.sha256(json.dumps({"mode":mode,"unit":units,"marker":marker}).encode()).hexdigest(),"bytes":len(json.dumps({"mode":mode,"unit":units,"marker":marker}).encode()),"completed_units":units,"total_units":2,"resumable":mode=="sleep"}
        (cp/f"step-{seq:03d}.json").write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding="utf-8")
    checkpoint(1,"started",0)
    if mode=="sleep":
        half=max(0,delay/2)
        time.sleep(half); checkpoint(2,"halfway",1); time.sleep(max(0,delay-half))
    elif mode not in ("echo","fail"): raise ValueError("unsupported diagnostic mode")
    if mode=="fail":
        (out/"worker_result.json").write_text(json.dumps({"status":"FAILED","message":"controlled diagnostic failure","exit_code":7}),encoding="utf-8"); sys.exit(7)
    if mode=="echo": checkpoint(2,"finished",2)
    (out/"worker_result.json").write_text(json.dumps({"status":"SUCCEEDED","echo":{"marker":marker,"delay_sec":delay,"mode":mode},"started_utc":started,"finished_utc":utc(),"pid":os.getpid()},ensure_ascii=False,indent=2),encoding="utf-8"); print("diagnostic worker completed; pid",os.getpid())
if __name__=="__main__": main()
