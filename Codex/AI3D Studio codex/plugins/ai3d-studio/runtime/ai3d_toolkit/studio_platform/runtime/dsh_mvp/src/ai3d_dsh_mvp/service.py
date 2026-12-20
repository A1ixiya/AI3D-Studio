"""MCP-facing service wrapper. Starts/resumes the same CLI engine in a separate process."""
from __future__ import annotations
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from ai3d_agent_core import ArtifactStore, ArtifactError
from .registry import MvpSkillRegistry, PACKAGE_ROOT
from .workflow import DEFAULT_PROJECTS, RunJournal, _atomic_json
from .visual_rules import VISUAL_REVIEW_SCHEMA, rework_gate, validate_submission


class MvpServiceError(ValueError):
    pass


class MvpService:
    def __init__(self, home):
        self.home = Path(home).resolve(); self.home.mkdir(parents=True, exist_ok=True)
        self.registry = MvpSkillRegistry()
        self.procs = {}
        self.src = Path(__file__).resolve().parents[1]

    def describe_skills(self):
        return {"ok": True, **self.registry.describe()}

    def _run_dir(self, run_id):
        if not run_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in run_id):
            raise MvpServiceError("invalid run_id")
        d = self.home / "runs" / run_id
        if not d.is_dir():
            raise MvpServiceError("unknown run_id " + run_id)
        return d

    def _spawn(self, args, run_id):
        run_dir = self.home / "runs" / run_id
        log_dir = run_dir / "logs"; log_dir.mkdir(parents=True, exist_ok=True)
        log = log_dir / "launcher.log"
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"; env["PYTHONIOENCODING"] = "utf-8"; env["PYTHONDONTWRITEBYTECODE"] = "1"
        old = env.get("PYTHONPATH", "")
        core_src = PACKAGE_ROOT.parents[1] / "core" / "src"
        env["PYTHONPATH"] = os.pathsep.join([str(self.src), str(core_src)]) + (os.pathsep + old if old else "")
        f = open(log, "ab")
        proc = subprocess.Popen([sys.executable, "-m", "ai3d_dsh_mvp.cli"] + args, stdout=f, stderr=subprocess.STDOUT, env=env, cwd=str(PACKAGE_ROOT.parents[2]))
        self.procs[run_id] = {"proc": proc, "file": f, "log": str(log)}
        return proc

    def start_workflow(self, reference_path, project_id, description, profile=None, deliver_root=None, run_id=None):
        ref = Path(reference_path).expanduser().resolve()
        if not ref.is_file(): raise MvpServiceError("reference_path not found: " + str(ref))
        if not project_id or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in project_id.lower()): raise MvpServiceError("project_id must use lowercase letters, digits, hyphen or underscore")
        if run_id is None: run_id = __import__("datetime").datetime.now().strftime("run-%Y%m%d-%H%M%S-") + __import__("uuid").uuid4().hex[:8]
        if any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in run_id): raise MvpServiceError("invalid run_id")
        run_dir = self.home / "runs" / run_id
        if run_dir.exists(): raise MvpServiceError("run_id already exists: " + run_id)
        run_dir.mkdir(parents=True)
        dest = str(Path(deliver_root).resolve()) if deliver_root else str(DEFAULT_PROJECTS)
        args = ["run", "--home", str(self.home), "--deliver-root", dest, "--run-id", run_id, "--reference", str(ref), "--project-id", project_id.lower(), "--description", description or ""]
        if profile: args += ["--profile", profile]
        proc = self._spawn(args, run_id)
        return {"ok": True, "run_id": run_id, "status": "STARTED_ASYNCHRONOUSLY", "pid": proc.pid, "runtime_home": str(self.home), "deliver_root": dest, "poll_with": "mvp_workflow_status"}

    def status(self, run_id):
        d = self._run_dir(run_id)
        p = d / "state" / "run.json"
        if not p.is_file(): return {"run_id": run_id, "status": "STARTING", "state_file": str(p), "process_alive": self.procs.get(run_id, {}).get("proc") is not None and self.procs[run_id]["proc"].poll() is None}
        run = json.loads(p.read_text(encoding="utf-8"))
        entry = self.procs.get(run_id)
        run["process_alive"] = bool(entry and entry["proc"].poll() is None)
        run["returncode"] = entry["proc"].returncode if entry and entry["proc"].poll() is not None else None
        return run

    def resume_workflow(self, run_id):
        d = self._run_dir(run_id)
        run = json.loads((d / "state" / "run.json").read_text(encoding="utf-8"))
        if str(run["status"]).startswith("COMPLETED_"):
            return {"ok": True, "run_id": run_id, "status": run["status"], "already_complete": True, "reused_checkpoints": len(run.get("checkpoints", []))}
        args = ["resume", "--home", str(self.home), "--deliver-root", run.get("deliver_root") or str(DEFAULT_PROJECTS), "--run-id", run_id]
        proc = self._spawn(args, run_id)
        return {"ok": True, "run_id": run_id, "status": "RESUMING_ASYNCHRONOUSLY", "pid": proc.pid, "poll_with": "mvp_workflow_status"}

    def _store(self, run_id):
        d = self._run_dir(run_id)
        return ArtifactStore(d / "cas")

    def list_artifacts(self, run_id, kind=None):
        items = self._store(run_id).list(kind=kind)
        return {"ok": True, "run_id": run_id, "count": len(items), "artifacts": items}

    def get_artifact(self, run_id, artifact_id, version=None, include_text=False, max_chars=4000):
        store = self._store(run_id)
        try:
            m = store.get(artifact_id, version)
        except ArtifactError as exc:
            return {"ok": False, "error": {"code": "ARTIFACT_ERROR", "message": str(exc)}}
        out = {"ok": True, "run_id": run_id, "manifest": m, "blob_exists": store.blob_path(m).is_file()}
        if include_text and m["media_type"].startswith("text/") or include_text and m["media_type"] == "application/json":
            text = store.read_bytes(artifact_id, m["version"]).decode("utf-8", errors="replace")
            n = max(1, min(int(max_chars), 16000)); out["text_preview"] = text[:n]; out["truncated"] = len(text) > n
        return out

    def record_visual_review(self, run_id, status, reviewer, notes=""):
        allowed = {"WAITING_REVIEW", "PASS", "PASS_WITH_NOTES", "FAIL", "NOT_REVIEWED"}
        if status not in allowed: raise MvpServiceError("visual review status must be one of " + ",".join(sorted(allowed)))
        if status != "NOT_REVIEWED" and (not reviewer or not str(reviewer).strip()): raise MvpServiceError("reviewer is required when recording a visual review")
        d = self._run_dir(run_id); p = d / "state" / "run.json"
        run = json.loads(p.read_text(encoding="utf-8"))
        vr = run.get("visual_review") if isinstance(run.get("visual_review"), dict) else {}
        gate = rework_gate(vr)
        if status in ("PASS", "PASS_WITH_NOTES") and not gate["acceptance_allowed"]:
            raise MvpServiceError(f"hard policy requires at least {gate['min_rework_rounds']} completed reference-comparison rework iterations before recording {status}; only {gate['rework_rounds_completed']} completed")
        recorded_utc = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
        # Merge display fields only: never erase round history, completed rework counts or the policy state.
        vr.update({"status": status, "reviewer": reviewer, "notes": notes, "recorded_utc": recorded_utc})
        run["visual_review"] = vr
        run["overall_qa_visual_note"] = "Explicit visual review is recorded separately from deterministic technical QA; no automatic PASS implied."
        run["updated_utc"] = recorded_utc
        _atomic_json(p, run)
        RunJournal(d / "state" / "events.jsonl").append("visual_review.recorded", run["visual_review"])
        return {"ok": True, "run_id": run_id, "visual_review": run["visual_review"]}

    def submit_visual_review(self, run_id, reviewer, assessment, summary, findings):
        """Persist explicit DSH multimodal findings for the currently awaiting render; never auto-approve."""
        d=self._run_dir(run_id); p=d/"state"/"run.json"; run=json.loads(p.read_text(encoding="utf-8"))
        if run.get("status")!="AWAITING_VISUAL_REVIEW": raise MvpServiceError("run is not awaiting visual review (status="+str(run.get("status"))+")")
        vr=run["visual_review"]; round_no=int(vr.get("round",0)); out=d/"state"/"reviews"/f"round_{round_no:02d}_submission.json"
        if out.exists(): raise MvpServiceError("visual findings already submitted for round "+str(round_no))
        raw=[]
        for item in findings or []:
            if not isinstance(item,dict): raise MvpServiceError("each finding must be an object")
            raw.append(dict(item,_round=round_no))
        valid=validate_submission(reviewer,assessment,summary,raw)
        gate=rework_gate(vr)
        if valid["assessment"]=="accept" and not gate["acceptance_allowed"]:
            raise MvpServiceError(f"acceptance blocked by hard policy: at least {gate['min_rework_rounds']} completed reference-comparison rework iterations are required before delivery; round {round_no} has only {gate['rework_rounds_completed']} completed ({gate['rework_rounds_remaining']} remaining). Submit assessment='rework' with at least one bounded rework finding to continue.")
        payload={"schema_version":VISUAL_REVIEW_SCHEMA,"round":round_no,"submitted_utc":__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),**valid}
        out.parent.mkdir(parents=True,exist_ok=True); _atomic_json(out,payload)
        vr.update({"status":"REVIEW_SUBMITTED","reviewer":valid["reviewer"],"assessment":valid["assessment"],"notes":valid["summary"],"recorded_utc":payload["submitted_utc"],"pending_review_round":round_no})
        run["status"]="REVIEW_SUBMITTED"; run["updated_utc"]=payload["submitted_utc"]; _atomic_json(p,run)
        RunJournal(d/"state"/"events.jsonl").append("visual_review.dsh_findings_submitted",{"round":round_no,"reviewer":valid["reviewer"],"assessment":valid["assessment"],"finding_ids":[f["finding_id"] for f in valid["findings"]],"submission":str(out)})
        return {"ok":True,"run_id":run_id,"round":round_no,"reviewer":valid["reviewer"],"assessment":valid["assessment"],"findings":[f["finding_id"] for f in valid["findings"]],"submission_path":str(out),"resume_with":"mvp_resume_workflow","min_rework_rounds_required":gate["min_rework_rounds"],"rework_rounds_completed":gate["rework_rounds_completed"]}
