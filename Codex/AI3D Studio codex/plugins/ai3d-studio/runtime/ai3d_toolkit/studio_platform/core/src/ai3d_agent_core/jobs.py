"""Agent-neutral A2 job/worker lifecycle: immutable outputs, classified failures, checkpoints, cancel/timeout.

Only reviewed skill 'utility.runtime.probe' is dispatchable here. Modeling/Blender workers are A3+.
"""
from pathlib import Path
import json,os,hashlib,uuid,datetime,threading,time,subprocess,shutil
from .contracts import default_schemas
from .artifacts import ArtifactStore
from .registry import SharedSkillRegistry
from .version import __version__ as CORE_VERSION
def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha_bytes(b): return hashlib.sha256(b).hexdigest()
class JobError(ValueError):
    def __init__(self,message,code="JOB_ERROR"): super().__init__(message); self.code=code
class RuntimeLayout:
    """Private mutable runtime directories for exactly one Agent profile instance."""
    def __init__(self,root,profile):
        if profile not in ("codex","dsh","test"): raise JobError("unsupported agent profile","INVALID_PROFILE")
        self.profile=profile; self.root=Path(root).resolve(); self.directories={n:self.root/n for n in ("artifacts","jobs","work","logs","checkpoints","temp","state")}
    def ensure(self):
        for d in self.directories.values(): d.mkdir(parents=True,exist_ok=True)
        return self
    def __getattr__(self,n):
        if n in self.directories: return self.directories[n]
        raise AttributeError(n)
class EventLog:
    def __init__(self,path,schemas):
        self.path=Path(path); self.path.parent.mkdir(parents=True,exist_ok=True); self.path.touch(exist_ok=True); self.schemas=schemas; self.events=[json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]
        for i,e in enumerate(self.events,1):
            if e["seq"]!=i: raise JobError("event sequence corrupt","EVENT_CORRUPT")
    def append(self,event_type,actor,job_id=None,data=None):
        prev=self.events[-1]["hash"] if self.events else "GENESIS"; seq=len(self.events)+1
        e={"schema_version":"1.0","seq":seq,"event_id":uuid.uuid4().hex,"timestamp_utc":utc(),"event_type":event_type,"actor":actor,"job_id":job_id,"data":data or {},"prev_hash":prev}
        raw=json.dumps(e,ensure_ascii=False,sort_keys=True,separators=(",",":")); e["hash"]=sha_bytes((prev+raw).encode()); self.schemas.validate("event-v1",e)
        with self.path.open("a",encoding="utf-8") as f: f.write(json.dumps(e,ensure_ascii=False,separators=(",",":"))+"\n"); f.flush(); os.fsync(f.fileno())
        self.events.append(e); return e
    def verify(self):
        prev="GENESIS"
        for e in self.events:
            d=dict(e); got=d.pop("hash"); self.schemas.validate("event-v1",e)
            if d["prev_hash"]!=prev or sha_bytes((prev+json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(",",":"))).encode())!=got: raise JobError("event hash chain invalid","EVENT_TAMPER")
            prev=got
        return {"ok":True,"events":len(self.events),"head":prev}
class JobManager:
    def __init__(self,runtime_root,profile,registry,python_exe,worker_entry,schemas=None,timeout_default=8):
        self.schemas=schemas or default_schemas(); self.layout=RuntimeLayout(runtime_root,profile).ensure(); self.profile=profile; self.registry=registry; self.python=Path(python_exe).resolve(); self.worker=Path(worker_entry).resolve(); self.timeout_default=float(timeout_default); self.lock=threading.RLock(); self.procs={}; self.logs={}; self._mono={}; self.events=EventLog(self.layout.state/"events.jsonl",self.schemas)
        if not self.python.exists() or not self.worker.exists(): raise JobError("fixed worker executable/entry missing","WORKER_UNAVAILABLE")
        self.store=ArtifactStore(self.layout.artifacts,self.schemas)
    def _write_job(self,rec):
        self.schemas.validate("job-record-v1",rec); p=self.layout.jobs/rec["job_id"]/"job.json"; tmp=p.with_suffix(".tmp"); tmp.write_text(json.dumps(rec,ensure_ascii=False,indent=2),encoding="utf-8"); os.replace(tmp,p)
    def _event(self,typ,rec_or_id,data=None):
        jid=rec_or_id["job_id"] if isinstance(rec_or_id,dict) else rec_or_id; e=self.events.append(typ,"job_manager",jid,data or {}); return e
    def _producer(self): return {"component":"ai3d_agent_core.jobs","version":CORE_VERSION,"agent_profile":self.profile}
    def create(self,inv,timeout_sec=None):
        self.schemas.validate("skill-invocation-v1",inv); sid=inv["skill"]["id"]
        try: skill=self.registry.get(sid)
        except Exception as e: raise JobError("unknown Skill "+sid,"SKILL_NOT_REGISTERED")
        if not (skill.get("dispatchable") is True and skill.get("dispatch",{}).get("enabled") is True): raise JobError("Skill is not marked dispatchable: "+sid,"SKILL_NOT_DISPATCHABLE")
        if self.profile not in skill.get("dispatch",{}).get("allow_agent_profiles",[]): raise JobError("profile not allowed for this dispatcher","PROFILE_NOT_ALLOWED")
        if sid!="utility.runtime.probe": raise JobError("no reviewed A2 worker adapter for "+sid,"WORKER_NOT_IMPLEMENTED")
        params=inv.get("inputs",{}).get("params",{}); allowed={"mode","delay_sec","marker"}
        if set(params)-allowed: raise JobError("unexpected diagnostic params: "+",".join(sorted(set(params)-allowed)),"INVALID_PARAMS")
        mode=params.get("mode","echo"); delay=params.get("delay_sec",0); marker=params.get("marker","")
        if mode not in ("echo","sleep","fail"): raise JobError("diagnostic mode must be echo|sleep|fail","INVALID_PARAMS")
        if not isinstance(delay,(int,float)) or isinstance(delay,bool) or not (0<=delay<=30): raise JobError("delay_sec must be 0..30","INVALID_PARAMS")
        if not isinstance(marker,str) or len(marker)>256: raise JobError("marker must be string ≤256 chars","INVALID_PARAMS")
        timeout=float(inv.get("timeout_sec",timeout_sec if timeout_sec is not None else skill.get("dispatch",{}).get("timeout_default_sec",self.timeout_default)))
        if not (0.05<=timeout<=60): raise JobError("timeout must be in [0.05,60] seconds for A2 diagnostic","INVALID_TIMEOUT")
        with self.lock:
            jid="job-"+uuid.uuid4().hex[:16]; base=self.layout.jobs/jid; base.mkdir(parents=True,exist_ok=False)
            work=self.layout.work/jid; artifact=self.layout.artifacts/jid; logdir=self.layout.logs/jid; cp=self.layout.checkpoints/jid
            for d in (work,artifact,logdir,cp): d.mkdir(parents=True,exist_ok=False)
            inv_bytes=json.dumps(inv,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode(); invhash=sha_bytes(inv_bytes); (work/"invocation.json").write_bytes(inv_bytes)
            worker_req={"job_id":jid,"profile":self.profile,"params":{"mode":mode,"delay_sec":float(delay),"marker":marker},"output_dir":str(artifact/"staging"),"checkpoint_dir":str(cp)}; (work/"worker_request.json").write_text(json.dumps(worker_req,ensure_ascii=False,indent=2),encoding="utf-8")
            now=utc(); rec={"schema_version":"1.0","job_id":jid,"run_id":inv["run_id"],"invocation_sha256":invhash,"skill_id":sid,"skill_version":inv["skill"]["version"],"agent_profile":self.profile,"channel":"test","status":"QUEUED","created_utc":now,"updated_utc":now,"timeout_sec":timeout,"work_dir":str(work),"artifact_dir":str(artifact),"log_dir":str(logdir),"checkpoint_dir":str(cp),"worker_template":"fixed-python-diagnostic-v1","pid":None,"exit_code":None,"cancel_requested":False,"attempts":0,"artifacts":[],"checkpoint_ids":[],"qa_artifact_id":None,"result_artifact_id":None,"error":None}
            self._write_job(rec); self._event("job.created",rec,{"skill_id":sid,"invocation_sha256":invhash}); return rec
    def _load(self,jid):
        if not isinstance(jid,str) or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in jid): raise JobError("invalid job id","INVALID_JOB_ID")
        p=self.layout.jobs/jid/"job.json"
        if not p.exists(): raise JobError("unknown job "+jid,"JOB_NOT_FOUND")
        d=json.loads(p.read_text(encoding="utf-8")); self.schemas.validate("job-record-v1",d); return d
    def start(self,jid):
        with self.lock:
            rec=self._load(jid)
            if rec["status"]!="QUEUED": raise JobError("job must be QUEUED to start; no blind retry after timeout/disconnect","INVALID_JOB_STATE")
            work=Path(rec["work_dir"]); logdir=Path(rec["log_dir"]); out=open(logdir/"stdout.log","wb"); err=open(logdir/"stderr.log","wb")
            env={"SYSTEMROOT":os.environ.get("SYSTEMROOT","C:\\Windows"),"PYTHONIOENCODING":"utf-8","PYTHONDONTWRITEBYTECODE":"1"}
            cmd=[str(self.python),"-I","-B",str(self.worker),"--request",str(work/"worker_request.json")]
            try: p=subprocess.Popen(cmd,cwd=str(work),stdout=out,stderr=err,env=env,shell=False,close_fds=True)
            except Exception as e:
                out.close();err.close(); rec["status"]="FAILED";rec["updated_utc"]=utc();rec["error"]={"code":"WORKER_SPAWN_FAILED","category":"EXECUTION_FAILED","message":str(e),"retriable":False}; self._write_job(rec); self._event("job.failed",rec,rec["error"]); return rec
            self.procs[jid]=p; self.logs[jid]=(out,err); self._mono[jid]=time.monotonic(); rec["status"]="RUNNING"; rec["pid"]=p.pid; rec["attempts"]+=1; rec["updated_utc"]=utc(); self._write_job(rec); self._event("job.started",rec,{"pid":p.pid,"worker_template":rec["worker_template"]}); return rec
    def _close_logs(self,jid):
        for f in self.logs.pop(jid,()):
            try: f.flush(); f.close()
            except Exception: pass
    def _terminate(self,jid):
        p=self.procs.get(jid)
        if p and p.poll() is None:
            p.terminate()
            try: p.wait(timeout=2)
            except subprocess.TimeoutExpired: p.kill(); p.wait(timeout=2)
        self._close_logs(jid)
    def _scan_checkpoints(self,rec):
        cp=Path(rec["checkpoint_dir"])
        for p in sorted(cp.glob("step-*.json")):
            try: d=json.loads(p.read_text(encoding="utf-8")); self.schemas.validate("checkpoint-v1",d); seq=d["sequence"]; aid=f"job.{rec['job_id']}.checkpoint.{seq:03d}"
            except Exception: continue
            if aid in rec["checkpoint_ids"]: continue
            m,_=self.store.put_bytes(aid,"1","checkpoint",p.read_bytes(),"application/json",{"job_id":rec["job_id"],"sequence":seq,"step":d.get("step")},self._producer()); rec["checkpoint_ids"].append(aid); rec["artifacts"].append({"artifact_id":aid,"version":"1","sha256":m["sha256"]}); self._event("job.checkpoint",rec,{"artifact_id":aid,"sequence":seq,"step":d.get("step")})
    def _store_result(self,rec,status,cls,exit_code,message,retriable=False,error=None):
        now=utc(); work_result=Path(rec["artifact_dir"])/"staging"/"worker_result.json"; resdoc={"schema_version":"1.0","operation_id":"op."+rec["job_id"],"protocol":"ai3d.operation-result/1.0","status":status,"class":cls,"exit_code":exit_code,"retriable":retriable,"message":message,"started_utc":rec["created_utc"],"finished_utc":now,"artifacts":[],"logs":[str(Path(rec["log_dir"])/"stdout.log"),str(Path(rec["log_dir"])/"stderr.log")],"error":error,"checkpoint_ids":rec["checkpoint_ids"]}
        self.schemas.validate("operation-result-v1",resdoc); aid=f"job.{rec['job_id']}.result.operation"; m,_=self.store.put_bytes(aid,"1","operation-result",json.dumps(resdoc,ensure_ascii=False,indent=2).encode(),"application/json",{"job_id":rec["job_id"]},self._producer()); rec["result_artifact_id"]=aid; rec["artifacts"].append({"artifact_id":aid,"version":"1","sha256":m["sha256"]})
        if rec["skill_id"]=="utility.runtime.probe":
            qa={"schema_version":"1.0","report_id":"qa."+rec["job_id"],"module_id":"runtime.diagnostic."+rec["job_id"],"artifact_version":"1","job_id":rec["job_id"],"technical":{"passed":status=="SUCCEEDED","checks":{"worker_exit_code":exit_code,"operation_status":status},"summary":"Runtime lifecycle diagnostic only; no geometry was produced."},"visual":{"status":"NOT_REVIEWED","rubric":"not applicable: diagnostic has no visual/model artifact","evidence_artifacts":[],"summary":"No modeling quality claim"},"defects":[],"overall_gate":"NEEDS_REVIEW" if status=="SUCCEEDED" else "REJECTED","created_utc":now}; self.schemas.validate("qa-report-v1",qa); qid=f"job.{rec['job_id']}.qa"; m,_=self.store.put_bytes(qid,"1","qa-report",json.dumps(qa,ensure_ascii=False,indent=2).encode(),"application/json",{"job_id":rec["job_id"],"diagnostic_only":True},self._producer()); rec["qa_artifact_id"]=qid; rec["artifacts"].append({"artifact_id":qid,"version":"1","sha256":m["sha256"]})
    def _reap(self,jid):
        rec=self._load(jid)
        if rec["status"] in ("CANCELLING","RUNNING"):
            self._scan_checkpoints(rec); p=self.procs.get(jid)
            if p is None:
                # No live Popen handle after restart: never blind retry writes. Classify uncertain/disconnected.
                if rec["status"]=="CANCELLING": rec["status"]="UNCERTAIN_RECONCILIATION_REQUIRED"; rec["error"]={"code":"CANCEL_OUTCOME_UNKNOWN","category":"UNCERTAIN_RECONCILIATION_REQUIRED","message":"manager lost worker handle during cancel","retriable":False}; self._event("job.reconciliation_required",rec,rec["error"])
                else: rec["status"]="DISCONNECTED"; rec["error"]={"code":"WORKER_HANDLE_LOST","category":"DISCONNECTED","message":"manager restarted/lost handle; manual reconciliation required","retriable":False}; self._event("job.disconnected",rec,rec["error"])
                rec["updated_utc"]=utc(); self._write_job(rec); return rec
            rc=p.poll()
            if rc is None:
                if time.monotonic()-self._mono.get(jid,time.monotonic())>rec["timeout_sec"]:
                    rec["status"]="TIMING_OUT"; self._event("job.cancel_requested",rec,{"reason":"timeout"}); self._terminate(jid); rc=p.poll(); rec["status"]="TIMED_OUT"; rec["exit_code"]=rc; rec["error"]={"code":"DEADLINE_EXCEEDED","category":"TIMEOUT","message":"worker exceeded wall-clock limit; terminating; no blind auto-retry","retriable":False}; rec["updated_utc"]=utc(); self._store_result(rec,"TIMED_OUT","TIMEOUT",rc,rec["error"]["message"],False,rec["error"]); self._write_job(rec); self._event("job.timed_out",rec,rec["error"])
                else: self._write_job(rec)
                return rec
            # exited
            self._close_logs(jid); rec["exit_code"]=rc; rec["updated_utc"]=utc(); wr=Path(rec["artifact_dir"])/"staging"/"worker_result.json"
            if rec.get("cancel_requested"): rec["status"]="CANCELLED"; rec["error"]={"code":"CANCELLED_BY_REQUEST","category":"CANCELLED","message":"cancel requested by client","retriable":False}; self._store_result(rec,"CANCELLED","CANCELLED",rc,"cancel requested",False,rec["error"]); self._event("job.cancelled",rec,{"exit_code":rc})
            elif rc==0 and wr.exists():
                data=json.loads(wr.read_text(encoding="utf-8")); rid=f"job.{jid}.result.worker"; m,_=self.store.put_file(rid,"1","worker-raw-result",wr,"application/json",{"job_id":jid},self._producer()); rec["artifacts"].append({"artifact_id":rid,"version":"1","sha256":m["sha256"]}); rec["status"]="SUCCEEDED"; self._store_result(rec,"SUCCEEDED","SUCCESS",0,"diagnostic completed"); self._event("job.completed",rec,{"exit_code":0,"worker_result_echo":data.get("echo")})
            elif rc==7 and wr.exists(): rec["status"]="FAILED"; rec["error"]={"code":"DIAGNOSTIC_REQUESTED_FAILURE","category":"EXECUTION_FAILED","message":"controlled diagnostic failure","retriable":False}; self._store_result(rec,"FAILED","EXECUTION_FAILED",rc,rec["error"]["message"],False,rec["error"]); self._event("job.failed",rec,rec["error"])
            elif wr.exists(): rec["status"]="FAILED"; rec["error"]={"code":"WORKER_NONZERO_EXIT","category":"EXECUTION_FAILED","message":"worker exit "+str(rc),"retriable":False}; self._store_result(rec,"FAILED","EXECUTION_FAILED",rc,rec["error"]["message"],False,rec["error"]); self._event("job.failed",rec,rec["error"])
            else: rec["status"]="DISCONNECTED"; rec["error"]={"code":"WORKER_EXITED_WITHOUT_RESULT","category":"DISCONNECTED","message":"exit "+str(rc)+" without typed result","retriable":False}; self._store_result(rec,"DISCONNECTED","DISCONNECTED",rc,rec["error"]["message"],False,rec["error"]); self._event("job.disconnected",rec,rec["error"])
            self.procs.pop(jid,None); self._write_job(rec)
        return rec
    def get(self,jid):
        with self.lock: return self._reap(jid)
    def cancel(self,jid):
        with self.lock:
            rec=self._load(jid)
            if rec["status"] in ("SUCCEEDED","FAILED","CANCELLED","TIMED_OUT","REJECTED","DISCONNECTED","UNCERTAIN_RECONCILIATION_REQUIRED"): return rec
            if rec["status"]=="QUEUED": rec["cancel_requested"]=True; rec["status"]="CANCELLED"; rec["updated_utc"]=utc(); rec["error"]={"code":"CANCELLED_BEFORE_START","category":"CANCELLED","message":"cancelled while queued","retriable":False}; self._store_result(rec,"CANCELLED","CANCELLED",None,"cancelled while queued",False,rec["error"]); self._write_job(rec); self._event("job.cancel_requested",rec,{}); self._event("job.cancelled",rec,{"exit_code":None}); return rec
            p=self.procs.get(jid)
            if p is not None:
                rec["cancel_requested"]=True; rec["status"]="CANCELLING"; rec["updated_utc"]=utc(); self._write_job(rec); self._event("job.cancel_requested",rec,{}); self._terminate(jid); rec=self._reap(jid)
            return rec
    def checkpoints(self,jid):
        rec=self.get(jid); out=[]
        for aid in rec["checkpoint_ids"]:
            m=self.store.get(aid,"1"); out.append({"manifest":m})
        return {"job_id":jid,"checkpoints":out}
    def get_artifact(self,aid,version=None,include_text=False,max_chars=4000):
        m=self.store.get(aid,version); out={"manifest":m,"blob_exists":self.store.blob_path(m).exists()}
        if include_text and (m["media_type"].startswith("text/") or m["media_type"]=="application/json"):
            t=self.store.read_bytes(aid,m["version"]).decode("utf-8",errors="replace"); n=max(1,min(int(max_chars),16000)); out["text_preview"]=t[:n]; out["truncated"]=len(t)>n
        return out
