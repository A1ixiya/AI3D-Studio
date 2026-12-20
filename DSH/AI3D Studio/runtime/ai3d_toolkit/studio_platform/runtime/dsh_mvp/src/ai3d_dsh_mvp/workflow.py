"""DSH-local AI3D Studio MVP orchestrator: reference -> plan -> workers -> QA -> repair -> assembly -> delivery."""
from __future__ import annotations
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import traceback
import uuid
from pathlib import Path

from ai3d_agent_core import ArtifactStore, ContractError, validate_module_artifact
from . import MVP_VERSION
from .registry import MvpSkillRegistry, PACKAGE_ROOT, utc_now
from .reference import analyze_reference
from .structure import decompose_structure
from .planner import build_plan, finalize_plan
from .geometry_rules import pipe_clearance
from .visual_rules import (
    DEFAULT_MAX_REWORK_ROUNDS,
    MIN_REWORK_ROUNDS_BEFORE_DELIVERY,
    completed_rework_rounds,
    rework_gate,
)

WORKSPACE_ROOT = Path(__file__).resolve().parents[5]
WORKER_DIR = PACKAGE_ROOT / "workers"


def _resolve_default_blender():
    """Portable worker discovery: explicit config > bundled tools dir > PATH > this workstation's DSH-dedicated copy."""
    env=(os.environ.get("AI3D_MVP_BLENDER_EXE") or "").strip()
    candidates=[]
    if env: candidates.append(Path(env))
    for rel in ("tools/blender/dsh-studio.exe","tools/blender/blender.exe","tools/blender/blender"):
        candidates.append(WORKSPACE_ROOT/rel)
    for name in ("dsh-studio.exe","dsh-studio","blender.exe","blender"):
        found=shutil.which(name)
        if found: candidates.append(Path(found))
    if os.name=="nt": candidates.append(Path(r"D:\ai工具\dsh-studio-5.2.6\dsh-studio.exe"))
    for c in candidates:
        if c.is_file(): return c
    return Path(env or "dsh-studio.exe")


DEFAULT_BLENDER = _resolve_default_blender()
DEFAULT_PROJECTS = Path((os.environ.get("AI3D_MVP_OUTPUT_ROOT") or "").strip() or (WORKSPACE_ROOT / "projects" / "dsh_multi_skill_mvp"))


def _iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _atomic_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp." + uuid.uuid4().hex)
    tmp.write_bytes(_json_bytes(obj))
    os.replace(tmp, path)


class RunJournal:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lines = []
        if self.path.exists():
            self.lines = [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]

    def append(self, kind, data=None):
        prev = self.lines[-1]["hash"] if self.lines else "GENESIS"
        e = {"seq": len(self.lines) + 1, "timestamp_utc": _iso(), "kind": kind, "data": data or {}, "prev_hash": prev}
        raw = json.dumps(e, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        e["hash"] = hashlib.sha256((prev + raw).encode("utf-8")).hexdigest()
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(e, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.lines.append(e)
        return e

    def verify(self):
        prev = "GENESIS"
        for e in self.lines:
            d = dict(e); got = d.pop("hash")
            raw = json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            if d["prev_hash"] != prev or hashlib.sha256((prev + raw).encode("utf-8")).hexdigest() != got:
                raise ValueError("MVP run journal hash chain invalid")
            prev = got
        return {"ok": True, "events": len(self.lines), "head": prev}


def _slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return s[:48] or "project"


class MvpWorkflow:
    def __init__(self, home=None, deliver_root=None, blender_exe=None, run_id=None, verbose=False):
        self.home = Path(home or os.environ.get("AI3D_MVP_HOME") or (WORKSPACE_ROOT / "studio_platform" / "runtime_instances" / "dsh_mvp")).resolve()
        self.deliver_root = Path(deliver_root or DEFAULT_PROJECTS).resolve()
        self.blender = Path(blender_exe or os.environ.get("AI3D_MVP_BLENDER_EXE") or DEFAULT_BLENDER)
        self.verbose = verbose
        self.registry = MvpSkillRegistry()
        if not self.registry.list_skills(category="modeling"):
            raise RuntimeError("MVP registry loaded no modeling skills: " + repr(self.registry.errors))
        self.run_id = run_id or ("run-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8])
        self.run_dir = self.home / "runs" / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.store = ArtifactStore(self.run_dir / "cas")
        self.journal = RunJournal(self.run_dir / "state" / "events.jsonl")
        self.state_path = self.run_dir / "state" / "run.json"
        self.producer = {"component": "ai3d_dsh_mvp.workflow", "version": MVP_VERSION, "agent_profile": "dsh"}
        if self.state_path.exists():
            self.run = json.loads(self.state_path.read_text(encoding="utf-8"))
        else:
            self.run = {
                "schema_version": "ai3d.dsh_mvp.run.v1", "run_id": self.run_id, "mvp_version": MVP_VERSION, "status": "NEW",
                "created_utc": _iso(), "updated_utc": _iso(), "runtime_home": str(self.home), "deliver_root": str(self.deliver_root),
                "stages": {}, "modules": {}, "defects": [], "checkpoints": [], "checkpoint_counter": 0,
                "visual_review": {"status": "NOT_REVIEWED", "reviewer": None, "notes": None, "recorded_utc": None, "round": 0, "rework_rounds_completed": 0, "min_rework_rounds": MIN_REWORK_ROUNDS_BEFORE_DELIVERY, "max_rework_rounds": DEFAULT_MAX_REWORK_ROUNDS, "acceptance_allowed": False, "skill_id": "mvp.visual_review", "reviews": [], "packets": []},
                "assembly_history": [],
                "artifacts": {},
            }
            self._save()

    def _log(self, msg):
        if self.verbose:
            print("[ai3d-dsh-mvp] " + msg, flush=True)

    def _save(self):
        self.run["updated_utc"] = _iso()
        _atomic_json(self.state_path, self.run)

    def _event(self, kind, data=None):
        e = self.journal.append(kind, data)
        self._log(kind + " " + json.dumps(data or {}, ensure_ascii=False)[:220])
        return e

    def _put_json(self, artifact_id, version, kind, obj, metadata=None):
        m, created = self.store.put_bytes(artifact_id, version, kind, _json_bytes(obj), "application/json", metadata or {}, self.producer)
        self.run["artifacts"][artifact_id] = {"version": version, "kind": kind, "sha256": m["sha256"]}
        return m

    def _put_file(self, artifact_id, version, kind, path, media_type, metadata=None):
        m, created = self.store.put_file(artifact_id, version, kind, path, media_type, metadata or {}, self.producer)
        self.run["artifacts"][artifact_id] = {"version": version, "kind": kind, "sha256": m["sha256"], "bytes": m["bytes"]}
        return m

    def _checkpoint(self, stage, summary=None):
        seq = self.run.get("checkpoint_counter", 0) + 1
        self.run["checkpoint_counter"] = seq
        prev = self.run["checkpoints"][-1]["hash"] if self.run["checkpoints"] else "GENESIS"
        core = {"seq": seq, "stage": stage, "created_utc": _iso(), "prev_checkpoint_hash": prev, "summary": summary or {}, "run_status": self.run["status"], "modules": {k: [a.get("version") for a in v.get("attempts", []) if a.get("status") == "accepted"] for k, v in self.run.get("modules", {}).items()}, "defects": [{"defect_id": d["defect_id"], "status": d["status"], "responsible_skill": d["responsible_skill"]} for d in self.run.get("defects", [])]}
        core["hash"] = hashlib.sha256(json.dumps(core, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        cp_path = self.run_dir / "checkpoints" / f"{seq:03d}-{stage}.json"
        _atomic_json(cp_path, core)
        aid = f"checkpoint.{seq:03d}.{_slug(stage)}"
        self._put_json(aid, "1", "checkpoint", core, {"stage": stage, "sequence": seq})
        self.run["checkpoints"].append({"seq": seq, "stage": stage, "artifact_id": aid, "hash": core["hash"], "path": str(cp_path)})
        self.run["stages"].setdefault(stage, {})["checkpoint"] = aid
        self._save()
        self._event("checkpoint.saved", {"stage": stage, "sequence": seq, "artifact_id": aid})
        return core

    def _worker(self, script, args, log_key, timeout=240):
        self.blender = Path(self.blender)
        if not self.blender.is_file():
            raise FileNotFoundError("Blender executable missing: " + str(self.blender))
        script = (WORKER_DIR / Path(script).name) if not Path(script).is_absolute() else Path(script)
        if not script.is_file():
            raise FileNotFoundError("worker script missing: " + str(script))
        log_dir = self.run_dir / "logs" / log_key
        log_dir.mkdir(parents=True, exist_ok=True)
        stdout = log_dir / "stdout.log"; stderr = log_dir / "stderr.log"
        cmd = [str(self.blender), "--background", "--factory-startup", "--python", str(script), "--"] + list(args)
        t0 = time.perf_counter()
        env = dict(os.environ); env["PYTHONUTF8"] = "1"; env["PYTHONIOENCODING"] = "utf-8"; env["PYTHONDONTWRITEBYTECODE"] = "1"
        with open(stdout, "wb") as out_f, open(stderr, "wb") as err_f:
            proc = subprocess.Popen(cmd, cwd=str(WORKSPACE_ROOT), stdout=out_f, stderr=err_f, env=env)
            try:
                rc = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait(timeout=15); rc = -999
        seconds = round(time.perf_counter() - t0, 3)
        result = {"exit_code": rc, "seconds": seconds, "stdout": str(stdout), "stderr": str(stderr), "cmd": cmd}
        if rc != 0:
            tail = ""
            for p in (stderr, stdout):
                try: tail += p.read_text(encoding="utf-8", errors="replace")[-1600:]
                except Exception: pass
            raise RuntimeError(f"Blender worker failed ({script.name}, exit {rc}): {tail}")
        return result

    def _invocation(self, skill_id, module_id, version, params, constraints):
        skill = self.registry.get(skill_id)
        return {
            "protocol": "ai3d.modular.skill/1.0", "invocation_id": f"{self.run_id}.{module_id}.{version}", "run_id": self.run_id,
            "target": {"node_id": module_id, "module_id": module_id, "version": version},
            "skill": {"id": skill_id, "version": skill["version"]},
            "objective": f"Experimental DSH MVP bounded part modeling for {module_id}; candidate only",
            "references": [{"asset_id": self.run["project_id"] + "-reference", "sha256": self.run["reference"]["sha256"], "view_id": "main_reference_sheet"}],
            "constraints": constraints,
            "deliverables": {"required": ["module.blend", "module.json"]},
            "qa_profile": "ai3d.dsh_mvp.component_technical.v1", "timeout_sec": 180,
            "inputs": {"params": params},
        }

    def _register_module_attempt(self, skill_id, module_id, version, params, constraints, repair_round=0):
        out_dir = self.run_dir / "modules" / module_id / version
        if out_dir.exists() and any(out_dir.iterdir()):
            raise RuntimeError("refusing to overwrite populated attempt dir " + str(out_dir))
        out_dir.mkdir(parents=True, exist_ok=True)
        inv = self._invocation(skill_id, module_id, version, params, constraints)
        inv_path = self.run_dir / "invocations" / f"{module_id}.{version}.json"
        _atomic_json(inv_path, inv)
        self._event("modeling.started", {"skill_id": skill_id, "module_id": module_id, "version": version, "repair_round": repair_round})
        skill = self.registry.get(skill_id)
        work = self._worker(skill["worker_entry"], ["--invocation", str(inv_path), "--out", str(out_dir)], f"modeling/{module_id}/{version}", timeout=180)
        manifest_path = out_dir / "module.json"; blend_path = out_dir / "module.blend"
        if not manifest_path.is_file() or not blend_path.is_file():
            raise RuntimeError("worker returned without module.blend/module.json: " + skill_id)
        module = json.loads(manifest_path.read_text(encoding="utf-8"))
        validate_module_artifact(module, base_dir=out_dir, verify_file=True)
        if _sha(blend_path) != module["geometry"]["sha256"]:
            raise RuntimeError("worker module hash check failed")
        self._put_file(f"module.{module_id}", version, "module-artifact", manifest_path, "application/json", {"module_id": module_id, "skill_id": skill_id})
        self._put_file(f"module.blend.{module_id}", version, "module-blend", blend_path, "application/blender", {"module_id": module_id, "skill_id": skill_id})
        rec = {"version": version, "skill_id": skill_id, "status": "candidate", "repair_round": repair_round, "params": params, "constraints": constraints, "module_artifact_id": f"module.{module_id}", "module_artifact_version": version, "blend_artifact_id": f"module.blend.{module_id}", "blend_artifact_version": version, "module_json": str(manifest_path), "module_blend": str(blend_path), "worker_seconds": work["seconds"], "worker_exit_code": 0, "created_utc": _iso()}
        self.run["modules"].setdefault(module_id, {"attempts": []})["attempts"].append(rec)
        self._save(); self._event("modeling.candidate_ready", {"module_id": module_id, "version": version, "blend_sha256": module["geometry"]["sha256"], "objects": module["geometry"]["object_count"]})
        return rec, module

    def _component_qa(self, rec, module):
        skill_id = rec["skill_id"]; module_id = module["module_id"]; version = rec["version"]
        qa_dir = self.run_dir / "qa" / module_id / version
        if qa_dir.exists() and any(qa_dir.iterdir()):
            raise RuntimeError("refusing to overwrite populated QA dir " + str(qa_dir))
        qa_dir.mkdir(parents=True, exist_ok=True)
        work = self._worker("worker_qa.py", ["--manifest", rec["module_json"], "--out", str(qa_dir)], f"qa/{module_id}/{version}", timeout=120)
        raw = json.loads((qa_dir / "qa_raw.json").read_text(encoding="utf-8"))
        defects = []
        custom = {}
        technical = bool(raw["technical_pass"])
        if not technical:
            for name in raw["aggregate"].get("failed_objects", []) or ["module"]:
                defects.append({"defect_id": f"DEF-{self.run_id[-8:]}-{module_id}-{version}-TOPO-{len(defects)+1:02d}", "severity": "blocker", "responsible_skill": skill_id, "area": "topology/material", "description": f"Evaluated mesh technical check failed for object {name}", "evidence": [{"module_id": module_id, "version": version, "object": name}]})
        if technical and skill_id == "mvp.piping":
            ev = module.get("qa_evidence") or {}
            required = float(ev.get("required_clearance_m", 0.035))
            route_results = []
            for route in ev.get("routes", []):
                if not route.get("clearance_monitored"):
                    continue
                res = pipe_clearance([tuple(p) for p in route["centerline"]], route["tube_radius_m_design"], required=required)
                route_results.append({"object": route["object"], **res})
                if not res["passed"]:
                    first = res.get("first_violation") or {}
                    desc = (f"{route['object']} outer surface clearance {res['minimum_surface_gap_m']:.4f} m is below required {required:.3f} m"
                            f" at x={first.get('x')} (tube radius {route['tube_radius_m_design']:.3f}, envelope {res['housing_envelope_radius_m_design']}); violations={res['violation_count']}/{res['samples_checked']}")
                    defects.append({"defect_id": f"DEF-{self.run_id[-8:]}-{module_id}-{version}-CLEAR-{len(defects)+1:02d}", "severity": "major", "responsible_skill": skill_id, "area": "clearance", "description": desc, "evidence": [{"object": route["object"], "minimum_surface_gap_m": res["minimum_surface_gap_m"], "required_clearance_m": required, "minimum_at": res.get("minimum_at"), "violations": res["violation_count"]}], "module_id": module_id, "detected_in_version": version, "repair_hint": {"parameter": "clearance_offset_m", "suggested_increment_m": 0.24}})
            custom["pipe_clearance"] = {"required_m": required, "routes": route_results, "passed": not any(r["violation_count"] for r in route_results)}
            technical = technical and custom["pipe_clearance"]["passed"]
        report = {
            "schema_version": "1.0", "report_id": f"qa.{self.run_id}.{module_id}.{version}", "module_id": module_id, "artifact_version": version, "job_id": self.run_id,
            "technical": {"passed": technical, "checks": {"generic_blender_qa": raw["aggregate"], "custom_rules": custom}, "summary": ("Generic closed-mesh/material QA passed" if raw["technical_pass"] else "Generic evaluated-mesh QA failed") + ("; custom rules passed" if not defects else "; defects=" + str(len(defects)))},
            "visual": {"status": "NOT_REVIEWED", "rubric": "ai3d.dsh_mvp.visual.engine_candidate.v1", "evidence_artifacts": [], "summary": "NOT_REVIEWED; technical checks never certify photo-level appearance"},
            "defects": defects, "overall_gate": "NEEDS_REVIEW" if technical else "REPAIR_REQUIRED", "created_utc": _iso(),
        }
        self.store.schemas.validate("qa-report-v1", report)
        qa_path = qa_dir / "qa_report.json"; _atomic_json(qa_path, report)
        self._put_json(f"qa.{module_id}", version, "qa-report", report, {"module_id": module_id, "technical_passed": technical})
        self._put_file(f"qa.raw.{module_id}", version, "qa-raw", qa_dir / "qa_raw.json", "application/json", {"module_id": module_id})
        rec.update({"qa_artifact_id": f"qa.{module_id}", "qa_artifact_version": version, "qa_json": str(qa_path), "qa_raw_json": str(qa_dir / "qa_raw.json"), "qa_seconds": work["seconds"], "technical_passed": technical, "defects": [d["defect_id"] for d in defects]})
        if technical:
            rec["status"] = "accepted"
            self._event("qa.accepted", {"module_id": module_id, "version": version, "technical_pass": True, "visual_status": "NOT_REVIEWED"})
        else:
            rec["status"] = "failed"
            for d in defects:
                stored = dict(d); stored.update({"status": "OPEN", "detected_in_version": version, "created_utc": _iso(), "repair_round": 0})
                self.run["defects"].append(stored)
                self._event("defect.routed", {"defect_id": d["defect_id"], "responsible_skill": d["responsible_skill"], "module_id": module_id, "version": version, "area": d["area"]})
        self._save()
        return rec, report

    def _stage_reference(self):
        if self.run.get("reference") and (self.run_dir / "reports" / "reference_bundle.json").is_file():
            self._log("reference: reuse checkpointed output")
            return
        self.run["status"] = "RUNNING"; self.run["stages"]["reference"] = {"status": "RUNNING"}; self._save()
        bundle = analyze_reference(self.run["reference_path"], self.run["project_id"], self.run["description"], self.run.get("profile"))
        bundle["bundle_sha256_content"] = hashlib.sha256(_json_bytes(bundle)).hexdigest()
        path = self.run_dir / "reports" / "reference_bundle.json"; _atomic_json(path, bundle)
        self._put_json("reference.bundle", "1.0.0", "reference-bundle", bundle, {"project_id": self.run["project_id"]})
        self.run["reference"] = {"bundle_db_id": "reference.bundle", "bundle_version": "1.0.0", "sha256": bundle["source"]["sha256"], "path": str(path), "profile": bundle["profile"], "width": bundle["source"]["width"], "height": bundle["source"]["height"], "bundle_file_sha256": _sha(path), "part_roi_count": len(bundle.get("part_rois", []))}
        self.run["stages"]["reference"] = {"status": "COMPLETE", "artifact_id": "reference.bundle", "artifact_version": "1.0.0"}
        self._save(); self._event("reference.analyzed", {"sha256": bundle["source"]["sha256"], "width": bundle["source"]["width"], "height": bundle["source"]["height"], "profile": bundle["profile"], "part_rois": len(bundle.get("part_rois", []))})
        self._checkpoint("reference")

    def _stage_structure(self):
        if self.run.get("structure") and (self.run_dir / "reports" / "structure_tree.json").is_file():
            self._log("structure: reuse checkpointed output"); return
        bundle = json.loads((self.run_dir / "reports" / "reference_bundle.json").read_text(encoding="utf-8"))
        tree = decompose_structure(bundle)
        path = self.run_dir / "reports" / "structure_tree.json"; _atomic_json(path, tree)
        self._put_json("structure.tree", "1.0.0", "structure-tree", tree, {"nodes": len(tree["nodes"])})
        self.run["structure"] = {"artifact_id": "structure.tree", "artifact_version": "1.0.0", "path": str(path), "nodes": len(tree["nodes"]), "buildable_modules": [n["module_id"] for n in tree["nodes"] if n.get("buildable")]}
        self.run["stages"]["structure"] = {"status": "COMPLETE", "artifact_id": "structure.tree", "artifact_version": "1.0.0", "node_count": len(tree["nodes"])}
        self._save(); self._event("structure.decomposed", {"nodes": len(tree["nodes"]), "buildable": self.run["structure"]["buildable_modules"]})
        self._checkpoint("structure")

    def _stage_plan(self):
        if self.run.get("plan") and (self.run_dir / "reports" / "execution_plan.json").is_file():
            self._log("plan: reuse checkpointed output"); return
        tree = json.loads((self.run_dir / "reports" / "structure_tree.json").read_text(encoding="utf-8"))
        plan = finalize_plan(build_plan(tree, self.registry))
        if len(plan["build_order"]) < 2:
            raise RuntimeError("planner produced fewer than two executable modeling tasks; capability gap")
        path = self.run_dir / "reports" / "execution_plan.json"; _atomic_json(path, plan)
        self._put_json("plan.execution", "1.0.0", "execution-plan", plan, {"plan_sha256": plan["plan_sha256"]})
        self.run["assembly_skill_id"] = plan.get("assembly_skill_id", "mvp.assembly")
        self.run["plan"] = {"artifact_id": "plan.execution", "artifact_version": "1.0.0", "path": str(path), "sha256": plan["plan_sha256"], "tasks": len(plan["tasks"]), "build_order": plan["build_order"], "profile": plan.get("profile", "engine_cutaway_v1"), "assembly_skill_id": self.run["assembly_skill_id"]}
        self.run["stages"]["plan"] = {"status": "COMPLETE", "artifact_id": "plan.execution", "artifact_version": "1.0.0", "task_count": len(plan["tasks"]), "build_order": plan["build_order"]}
        self._save(); self._event("plan.created", {"tasks": len(plan["tasks"]), "build_order": plan["build_order"], "sha256": plan["plan_sha256"]})
        self._checkpoint("plan")

    def _repair_parameters(self, defect, previous_params, next_round):
        if str(defect.get("responsible_skill", "")).startswith("mvp.drone_"):
            params = dict(previous_params)
            params["defect_retry"] = {"defect_id": defect["defect_id"], "area": defect.get("area"), "round": next_round, "strategy": "same_skill_closed_mesh_or_assignment_correction"}
            return params
        if defect.get("area") == "clearance" and defect.get("responsible_skill") == "mvp.piping":
            params = dict(previous_params)
            params["route_profile"] = "repaired_clearance"
            params["clearance_offset_m"] = round(float(params.get("clearance_offset_m", 0.0)) + float(defect.get("repair_hint", {}).get("suggested_increment_m", 0.24)), 6)
            params["repair_feedback"] = {"defect_id": defect["defect_id"], "area": defect["area"], "required_clearance_m": 0.035, "round": next_round, "strategy": "radially_offset_feed_route_outside_housing_envelope"}
            return params
        raise RuntimeError("no bounded repair operator for defect " + defect["defect_id"] + " area=" + defect.get("area", ""))

    def _stage_modeling(self):
        plan = json.loads((self.run_dir / "reports" / "execution_plan.json").read_text(encoding="utf-8"))
        tree = json.loads((self.run_dir / "reports" / "structure_tree.json").read_text(encoding="utf-8"))
        nodes = {n["module_id"]: n for n in tree["nodes"]}
        tasks = {t["skill_id"]: t for t in plan["tasks"] if t["kind"] == "modeling"}
        for module_id in plan["build_order"]:
            task = tasks[next(k for k in tasks if tasks[k]["module_id"] == module_id)]
            skill_id = task["skill_id"]; version = task["version"]; params = dict(task["params"])
            is_drone = self.run.get("plan", {}).get("profile") == "terran_mining_drone_v1"
            constraints = {"reference_sha256": self.run["reference"]["sha256"], "parent_module_id": nodes[module_id]["parent_module_id"], "design_frame": "X axis through z=1.75", "allowed_domain": ("terran_mining_drone_v1" if is_drone else "reference2_engine_mvp_simplified"), "extra_assumptions": ["Bounded experimental worker; no arbitrary geometry script parameters accepted."]}
            if not is_drone: constraints["nominal_blade_count"] = 30
            state = self.run["modules"].setdefault(module_id, {"attempts": []})
            if any(a.get("status") == "accepted" for a in state["attempts"]):
                self._log(module_id + ": reuse accepted attempt"); continue
            if state["attempts"]:
                last = state["attempts"][-1]
                if last["status"] == "failed":
                    open_defects = [d for d in self.run["defects"] if d["status"] == "OPEN" and d["responsible_skill"] == skill_id]
                    if not open_defects: raise RuntimeError("failed attempt without open defect: " + module_id)
                    defect = next((d for d in open_defects if d.get("detected_in_version") == last["version"]), open_defects[0])
                    next_round = int(defect.get("repair_round", 0)) + 1
                    if next_round > plan["repair_policy"]["max_rounds_per_defect"]:
                        raise RuntimeError("repair budget exhausted for " + defect["defect_id"])
                    params = self._repair_parameters(defect, last.get("params", params), next_round)
                    parts = [int(x) for x in last["version"].split("-")[0].split(".")]
                    version = f"{parts[0]}.{parts[1]}.{parts[2]+1}"
                    defect["repair_round"] = next_round; defect["status"] = "REPAIR_DISPATCHED"; defect["repair_version"] = version; defect["repair_skill"] = skill_id
                    self._event("repair.dispatched", {"defect_id": defect["defect_id"], "skill_id": skill_id, "module_id": module_id, "from_version": last["version"], "to_version": version, "params": {k: params[k] for k in ("route_profile", "clearance_offset_m", "repair_feedback") if k in params}})
                    self._save(); self._checkpoint("repair-" + module_id + "-v" + version.replace(".", "_"), {"defect_id": defect["defect_id"], "target_version": version})
                else:
                    raise RuntimeError("unexpected module attempt state " + module_id)
            # Worker candidate + technical QA. A failed candidate is recorded, then loop dispatches bounded repair.
            while True:
                rec, module = self._register_module_attempt(skill_id, module_id, version, params, constraints, repair_round=int(params.get("repair_feedback", {}).get("round", 0)) if isinstance(params.get("repair_feedback"), dict) else 0)
                rec["params"] = params
                self._component_qa(rec, module)
                self._save()
                if rec["technical_passed"]:
                    for d in self.run["defects"]:
                        if d["status"] in ("OPEN", "REPAIR_DISPATCHED") and d["defect_id"] in rec.get("repaired_defects", []) + [x.get("repair_feedback", {}).get("defect_id") for x in [params] if isinstance(x.get("repair_feedback"), dict)]:
                            d["status"] = "REPAIRED"; d["repaired_in_version"] = version; d["repaired_utc"] = _iso()
                    if isinstance(params.get("repair_feedback"), dict):
                        for d in self.run["defects"]:
                            if d["defect_id"] == params["repair_feedback"]["defect_id"]:
                                d["status"] = "REPAIRED"; d["repaired_in_version"] = version; d["repaired_utc"] = _iso()
                    break
                applied = params.get("repair_feedback")
                defect = next((d for d in self.run["defects"] if d["status"] == "OPEN" and d["detected_in_version"] == version), None)
                if defect is None:
                    raise RuntimeError("QA failed without a routeable open defect: " + module_id + " " + version)
                next_round = int(defect.get("repair_round", 0)) + 1
                if next_round > plan["repair_policy"]["max_rounds_per_defect"]:
                    raise RuntimeError("repair budget exhausted for " + defect["defect_id"])
                params = self._repair_parameters(defect, params, next_round)
                parts = [int(x) for x in version.split("-")[0].split(".")]; version = f"{parts[0]}.{parts[1]}.{parts[2]+1}"
                defect["repair_round"] = next_round; defect["status"] = "REPAIR_DISPATCHED"; defect["repair_version"] = version; defect["repair_skill"] = skill_id
                self._event("repair.dispatched", {"defect_id": defect["defect_id"], "skill_id": skill_id, "module_id": module_id, "to_version": version, "clearance_offset_m": params.get("clearance_offset_m")})
                self._save(); self._checkpoint("repair-" + module_id + "-v" + version.replace(".", "_"), {"defect_id": defect["defect_id"], "target_version": version})
            self.run["stages"]["module:" + module_id] = {"status": "COMPLETE_TECHNICAL_CANDIDATE", "accepted_version": version, "visual_status": "NOT_REVIEWED"}
            self._save(); self._checkpoint("module-" + module_id + "-accepted", {"module_id": module_id, "version": version})

    def _accepted_modules(self):
        out = []
        for module_id, state in sorted(self.run["modules"].items()):
            acc = [a for a in state["attempts"] if a["status"] == "accepted"]
            if acc:
                a = acc[-1]
                out.append({"module_id": module_id, "skill_id": a["skill_id"], "version": a["version"], "manifest_path": a["module_json"], "module_json": a["module_json"], "module_blend": a["module_blend"], "qa_json": a.get("qa_json"), "module_artifact": a["module_artifact_id"], "qa_report_artifact": a["qa_artifact_id"], "qa_report_version": a["qa_artifact_version"]})
        return out

    def _stage_assembly(self):
        if self.run.get("assembly") and Path(self.run["assembly"].get("blend", "")).is_file():
            self._log("assembly: reuse checkpointed output"); return
        round_no = int(self.run.get("visual_review", {}).get("round", 0))
        assembly_version = f"1.0.{round_no}"
        profile = self.run.get("plan", {}).get("profile", "engine_cutaway_v1")
        is_drone = profile == "terran_mining_drone_v1"
        assembly_skill = self.run.get("assembly_skill_id", "mvp.drone_assembly" if is_drone else "mvp.assembly")
        plan = json.loads((self.run_dir / "reports" / "execution_plan.json").read_text(encoding="utf-8"))
        assembly_task = next(t for t in plan["tasks"] if t["kind"] == "assembly")
        assembly_worker_script = assembly_task.get("worker_entry", "workers/worker_drone_assembly.py" if is_drone else "workers/worker_assembly.py")
        accepted = self._accepted_modules()
        if len(accepted) < 2:
            raise RuntimeError("not enough accepted modules for assembly")
        out_dir = self.run_dir / "assembly" / assembly_version
        if out_dir.exists() and any(p.name != "assembly_request.json" for p in out_dir.iterdir()): raise RuntimeError("assembly output already populated")
        out_dir.mkdir(parents=True, exist_ok=True)
        req = {"schema_version": "ai3d.dsh_mvp.assembly_request.v1", "project_id": self.run["project_id"], "run_id": self.run_id, "profile": profile, "visual_rework_round": round_no, "visual_rework_actions": list(self.run.get("visual_review", {}).get("assembly_rework_actions", [])), "modules": accepted}
        if is_drone: req["process_order"] = list(self.run["plan"]["build_order"])
        req_path = out_dir / "assembly_request.json"; _atomic_json(req_path, req)
        self._event("assembly.started", {"round": round_no, "assembly_version": assembly_version, "modules": [a["module_id"] + "@" + a["version"] for a in accepted]})
        work = self._worker(assembly_worker_script, ["--request", str(req_path), "--out", str(out_dir)], f"assembly/{assembly_version}", timeout=(420 if is_drone else 240))
        manifest_path = out_dir / "assembly.json"
        if not manifest_path.is_file(): raise RuntimeError("assembly worker returned without assembly.json")
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
        blend = out_dir / doc["geometry"]["blend"]
        if _sha(blend) != doc["geometry"]["sha256"]: raise RuntimeError("assembly blend hash mismatch")
        preview = out_dir / doc["preview"]["path"] if "path" in doc.get("preview", {}) else None
        if preview and preview.is_file() and _sha(preview) != doc["preview"]["sha256"]: raise RuntimeError("preview hash mismatch")
        self._put_file("assembly.blend", assembly_version, "assembly-blend", blend, "application/blender", {"project_id": self.run["project_id"], "round": round_no})
        self._put_json("assembly.manifest", assembly_version, "assembly-manifest", doc, {"modules": len(doc["modules"]), "round": round_no})
        if preview and preview.is_file(): self._put_file("assembly.preview", assembly_version, "preview-image", preview, "image/png", {"visual_status": "PENDING_DSH_VISUAL_REVIEW", "round": round_no})
        self.run["assembly"] = {"round": round_no, "profile": profile, "assembly_skill_id": assembly_skill, "artifact_id": "assembly.blend", "artifact_version": assembly_version, "manifest_artifact_id": "assembly.manifest", "manifest_path": str(manifest_path), "blend": str(blend), "preview": str(preview) if preview else None, "preview_artifact_id": "assembly.preview" if preview and preview.is_file() else None, "preview_sha256": doc.get("preview", {}).get("sha256"), "manual_blend_sha256": doc["geometry"]["sha256"], "model_object_count": doc["model_object_count"], "blade_master_instances": doc.get("blade_master_instances", 0), "motion_smoke": doc["motion_smoke"], "gpu_render": doc.get("gpu_render"), "process_recording": doc.get("process_recording"), "worker_seconds": work["seconds"], "worker_stdout": work.get("stdout"), "worker_stderr": work.get("stderr"), "visual_status": "PENDING_DSH_VISUAL_REVIEW"}
        self.run["stages"][f"assembly.round.{round_no:02d}"] = {"status": "COMPLETE_TECHNICAL_CANDIDATE", "artifact_id": "assembly.blend", "artifact_version": assembly_version, "preview_artifact_id": self.run["assembly"]["preview_artifact_id"]}
        self._save(); self._event("assembly.completed", {"round": round_no, "assembly_version": assembly_version, "profile": profile, "blend_sha256": doc["geometry"]["sha256"], "preview_sha256": doc.get("preview", {}).get("sha256"), "model_objects": doc["model_object_count"], "blades": doc.get("blade_master_instances", 0), "render_ok": "path" in doc.get("preview", {}), "gpu_backend": (doc.get("gpu_render") or {}).get("backend"), "gpu_devices": (doc.get("gpu_render") or {}).get("selected_devices"), "process_stage_frames": len(doc.get("process_recording", {}).get("stage_frames", [])) if isinstance(doc.get("process_recording", {}).get("stage_frames"), list) else doc.get("process_recording", {}).get("stage_frames")})
        self._checkpoint(f"assembly-round-{round_no:02d}", {"assembly_version": assembly_version, "round": round_no})

    def _stage_overall_qa(self):
        if self.run.get("overall_qa"):
            self._log("overall_qa: reuse checkpointed output"); return
        round_no = int(self.run.get("visual_review", {}).get("round", 0)); qa_version = f"1.0.{round_no}"
        vr = self.run["visual_review"]; vr_status = vr.get("status", "NOT_REVIEWED")
        gate = rework_gate(vr)
        visual_status = vr_status if vr_status in ("NOT_REVIEWED", "WAITING_REVIEW", "PASS", "PASS_WITH_NOTES", "FAIL") else ("PASS_WITH_NOTES" if vr.get("assessment") == "accept" else "FAIL")
        am = self.run["assembly"]; out_dir = self.run_dir / "qa" / "overall" / qa_version
        if out_dir.exists() and any(out_dir.iterdir()): raise RuntimeError("overall QA dir populated")
        out_dir.mkdir(parents=True, exist_ok=True)
        work = self._worker("worker_qa.py", ["--manifest", am["manifest_path"], "--out", str(out_dir)], f"qa/overall/{qa_version}", timeout=180)
        raw = json.loads((out_dir / "qa_raw.json").read_text(encoding="utf-8"))
        accepted = self._accepted_modules()
        open_defects = [d for d in self.run["defects"] if d["status"] not in ("REPAIRED", "CLOSED")]
        repaired = [d for d in self.run["defects"] if d["status"] == "REPAIRED"]
        profile = self.run.get("plan", {}).get("profile", "engine_cutaway_v1"); is_drone = profile == "terran_mining_drone_v1"
        gpu = am.get("gpu_render") or {}; proc = am.get("process_recording") or {}
        checks = {
            "all_accepted_modules_present": len(accepted) == len(self.run["plan"]["build_order"]) and all(Path(a["manifest_path"]).is_file() for a in accepted),
            "accepted_modules_count": len(accepted),
            "open_defects": [d["defect_id"] for d in open_defects],
            "repaired_defects": [d["defect_id"] for d in repaired],
            "defects_resolved": (len(open_defects) == 0 if is_drone else (len(open_defects) == 0 and len(repaired) >= 1)),
            "preview_exists_and_hash_valid": bool(am.get("preview") and Path(am["preview"]).is_file() and _sha(am["preview"]) == am.get("preview_sha256")),
            "visual_review_status": vr_status,
            "visual_review_round": round_no,
            "visual_review_report": vr.get("latest_report_artifact"),
            "visual_rework_minimum_met": gate["acceptance_allowed"],
            "visual_rework_rounds_completed": gate["rework_rounds_completed"],
            "visual_rework_min_rounds_required": gate["min_rework_rounds"],
        }
        if is_drone:
            checks.update({"profile":"terran_mining_drone_v1","gpu_used_for_final_render":bool(gpu.get("used_gpu") and gpu.get("selected_devices") and gpu.get("cycles_device")=="GPU"),"gpu_engine":gpu.get("engine"),"gpu_backend":gpu.get("backend"),"gpu_selected_device_names":[d.get("name") for d in gpu.get("selected_devices",[])],"gpu_final_render_seconds":gpu.get("final_render_seconds"),"process_stage_frames":proc.get("stage_frames"),"process_stage_frames_complete":proc.get("stage_frames")==len(self.run["plan"]["build_order"]),"static_pose_manifested":bool(am.get("motion_smoke",{}).get("operational_validation") is False)})
        else:
            checks.update({"blade_master_instances":am["blade_master_instances"],"nominal_blade_instances_pass":am["blade_master_instances"]==30,"rotor_hierarchy_moved_m":am["motion_smoke"]["moved_m"],"rotor_motion_smoke_pass":am["motion_smoke"]["moved_m"]>1e-3 and am["motion_smoke"]["reset_error_m"]<1e-6})
        integ = all(v for k, v in checks.items() if isinstance(v, bool) and k not in ("visual_review_status",))
        tech = bool(raw["technical_pass"] and integ)
        defects = []
        responsible_assembly = am.get("assembly_skill_id", "mvp.assembly")
        if not raw["technical_pass"]:
            defects.append({"defect_id": f"DEF-{self.run_id[-8:]}-OVERALL-TOPO", "severity": "blocker", "responsible_skill": responsible_assembly, "area": "assembly_topology", "description": "Overall evaluated mesh QA failed: " + ",".join(raw["aggregate"].get("failed_objects", [])), "evidence": [raw["aggregate"]]})
        if not integ:
            defects.append({"defect_id": f"DEF-{self.run_id[-8:]}-OVERALL-INTEGRATION", "severity": "blocker", "responsible_skill": responsible_assembly, "area": "integration", "description": "One or more integration checks failed", "evidence": [checks]})
        root_module = "drone.terran.assembly" if is_drone else "r2.engine.assembly"
        report = {"schema_version": "1.0", "report_id": f"qa.overall.{self.run_id}.{qa_version}", "module_id": root_module, "artifact_version": qa_version, "job_id": self.run_id,
                  "technical": {"passed": tech, "checks": {"generic_assembly_mesh_qa": raw["aggregate"], "integration": checks}, "summary": ("Overall deterministic mesh/integration checks plus OptiX GPU render evidence and process-frame completeness; static drone pose, no mechanics claim" if is_drone else "Overall deterministic technical/integration checks; motion smoke is hierarchy-only; no photo-level claim")},
                  "visual": {"status": visual_status, "rubric": ("ai3d.dsh_mvp.visual.drone_concept_candidate.v1 + mvp.visual_review bounded comparison rubric" if is_drone else "ai3d.dsh_mvp.visual.engine_candidate.v1 + mvp.visual_review bounded comparison rubric"), "evidence_artifacts": [x for x in [am.get("preview_artifact_id"), vr.get("latest_report_artifact"), vr.get("latest_comparison_artifact")] if x], "summary": vr.get("notes") or "No explicit visual reviewer result recorded; technical pass is not photo-level acceptance."},
                  "defects": defects, "overall_gate": "NEEDS_REVIEW" if tech else "REPAIR_REQUIRED", "created_utc": _iso()}
        self.store.schemas.validate("qa-report-v1", report)
        path = out_dir / "overall_qa_report.json"; _atomic_json(path, report)
        self._put_json("qa.overall", qa_version, "qa-report", report, {"technical_passed": tech, "round": round_no})
        self.run["overall_qa"] = {"artifact_id": "qa.overall", "artifact_version": qa_version, "path": str(path), "technical_passed": tech, "overall_gate": report["overall_gate"], "visual_status": visual_status, "visual_rework_minimum_met": gate["acceptance_allowed"], "visual_rework_rounds_completed": gate["rework_rounds_completed"], "visual_rework_min_rounds_required": gate["min_rework_rounds"], "worker_seconds": work["seconds"], "round": round_no}
        self.run["stages"][f"overall_qa.round.{round_no:02d}"] = {"status": "COMPLETE" if tech else "NEEDS_REPAIR", "artifact_id": "qa.overall", "artifact_version": qa_version}
        self._save(); self._event("overall_qa.evaluated", {"technical_passed": tech, "overall_gate": report["overall_gate"], "visual_status": visual_status, "round": round_no, "visual_rework_rounds_completed": gate["rework_rounds_completed"], "visual_rework_minimum_met": gate["acceptance_allowed"], "open_defects": len(open_defects), "repaired": len(repaired)})
        if not tech:
            raise RuntimeError("overall QA failed; see " + str(path))
        self._checkpoint(f"overall-qa-round-{round_no:02d}", {"qa_version": qa_version, "round": round_no})

    def _stage_visual_review(self):
        """mvp.visual_review: compare actual assembly render to reference, await structured DSH findings, route bounded rework and trigger re-render.

        Hard gate: acceptance and delivery are refused until MIN_REWORK_ROUNDS_BEFORE_DELIVERY
        compare -> rework -> re-QA -> re-assemble -> re-render iterations have actually completed.
        """
        vr = self.run.setdefault("visual_review", {})
        vr.setdefault("round", 0); vr.setdefault("reviews", []); vr.setdefault("packets", [])
        if "rework_rounds_completed" not in vr: vr["rework_rounds_completed"] = int(vr.get("round", 0))
        vr["rework_rounds_completed"] = completed_rework_rounds(vr)
        vr["min_rework_rounds"] = MIN_REWORK_ROUNDS_BEFORE_DELIVERY
        vr["max_rework_rounds"] = max(int(vr.get("max_rework_rounds", DEFAULT_MAX_REWORK_ROUNDS) or 0), MIN_REWORK_ROUNDS_BEFORE_DELIVERY)
        round_no = int(vr.get("round", 0)); ver = f"1.0.{round_no}"; am = self.run["assembly"]
        gate = rework_gate(vr)
        if not am.get("preview") or not Path(am["preview"]).is_file(): raise RuntimeError("visual review requires actual assembly preview PNG")
        preview = Path(am["preview"]); preview_sha = _sha(preview)
        round_dir = self.run_dir / "visual_review" / f"round_{round_no:02d}"; packet_dir = round_dir / "packet"; adjud_dir = round_dir / "adjudication"
        packet_path = packet_dir / "review_packet.json"
        if not packet_path.is_file():
            if packet_dir.exists() and any(packet_dir.iterdir()): shutil.rmtree(packet_dir)
            packet_dir.mkdir(parents=True, exist_ok=True)
            self._event("visual_review.packet_building", {"round": round_no, "assembly_version": am.get("artifact_version"), "preview_sha256": preview_sha})
            self._worker("worker_visual_review.py", ["--mode","packet","--reference",str(self.run["reference_path"]),"--preview",str(preview),"--round",str(round_no),"--out",str(packet_dir)], f"visual_review/round_{round_no:02d}/packet", timeout=150)
        packet = json.loads(packet_path.read_text(encoding="utf-8"))
        if packet["render"]["sha256"] != preview_sha: raise RuntimeError("visual review packet preview hash does not match current accepted assembly render")
        cmp_path = packet_dir / packet["comparison"]["path"]; metrics_path = packet_dir / packet["metrics_file"]
        if _sha(cmp_path) != packet["comparison"]["sha256"]: raise RuntimeError("visual comparison sheet hash invalid")
        if not any(x.get("round") == round_no for x in vr["packets"]):
            self._put_file("visual.review.comparison", ver, "visual-comparison-image", cmp_path, "image/png", {"round": round_no, "preview_sha256": preview_sha})
            self._put_file("visual.review.metrics", ver, "visual-image-probes", metrics_path, "application/json", {"round": round_no})
            self._put_json("visual.review.packet", ver, "visual-review-packet", packet, {"round": round_no, "preview_sha256": preview_sha})
            vr["packets"].append({"round": round_no, "assembly_version": am.get("artifact_version"), "preview_sha256": preview_sha, "comparison_sha256": packet["comparison"]["sha256"], "packet_artifact": "visual.review.packet", "packet_version": ver, "comparison_artifact": "visual.review.comparison", "comparison_version": ver, "metrics_artifact": "visual.review.metrics", "metrics_version": ver})
        submission_path = self.run_dir / "state" / "reviews" / f"round_{round_no:02d}_submission.json"
        if submission_path.is_file():
            try:
                submitted = json.loads(submission_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                submitted = {}
            # The MCP service rejects premature acceptance up front; this second gate also covers a
            # submission written by an older service process or placed directly in the run state.
            if isinstance(submitted, dict) and submitted.get("assessment") == "accept" and not gate["acceptance_allowed"]:
                rejected_path = submission_path.with_name(f"round_{round_no:02d}_submission_rejected_accept_{uuid.uuid4().hex[:8]}.json")
                shutil.move(str(submission_path), str(rejected_path))
                vr["last_blocked_acceptance"] = {"round": round_no, "submitted_utc": submitted.get("submitted_utc"), "reviewer": submitted.get("reviewer"), "rework_rounds_completed": gate["rework_rounds_completed"], "min_rework_rounds_required": gate["min_rework_rounds"], "remaining": gate["rework_rounds_remaining"], "rejected_submission_path": str(rejected_path), "rejected_utc": _iso()}
                self._event("visual_review.acceptance_blocked", {**vr["last_blocked_acceptance"], "reason": "minimum_rework_rounds_not_met"})
                self._save()
        if not submission_path.is_file():
            vr.update({"status":"WAITING_REVIEW","round":round_no,"reviewer":None,"notes":f"Round {round_no} render/reference comparison packet is ready; waiting for DSH multimodal reviewer findings. Hard policy: at least {gate['min_rework_rounds']} completed reference-comparison rework iterations are required before acceptance/delivery ({gate['rework_rounds_completed']} completed, {gate['rework_rounds_remaining']} remaining).","recorded_utc":None,"latest_report_artifact":None,"latest_report_version":None,"latest_comparison_artifact":"visual.review.comparison","latest_comparison_version":ver,"current_packet":str(packet_path),"current_comparison":str(cmp_path),"current_metrics":str(metrics_path),"rework_rounds_completed":gate["rework_rounds_completed"],"min_rework_rounds":gate["min_rework_rounds"],"rework_rounds_remaining":gate["rework_rounds_remaining"],"acceptance_allowed":gate["acceptance_allowed"]})
            self.run["status"]="AWAITING_VISUAL_REVIEW"
            self.run["stages"][f"visual_review.round.{round_no:02d}"]={"status":"AWAITING_DSH_REVIEW","skill_id":"mvp.visual_review","round":round_no,"packet_artifact":"visual.review.packet","packet_version":ver,"comparison_artifact":"visual.review.comparison","comparison_version":ver,"preview_sha256":preview_sha,"rework_rounds_completed":gate["rework_rounds_completed"],"min_rework_rounds":gate["min_rework_rounds"],"rework_rounds_remaining":gate["rework_rounds_remaining"],"acceptance_allowed":gate["acceptance_allowed"]}
            self._save(); self._event("visual_review.awaiting_dsh_review", {"round":round_no,"preview_sha256":preview_sha,"comparison_sha256":packet["comparison"]["sha256"],"packet":str(packet_path),"submission_path":str(submission_path),"metrics_delta":packet["metrics"]["render_minus_reference"],"rework_rounds_completed":gate["rework_rounds_completed"],"min_rework_rounds":gate["min_rework_rounds"],"rework_rounds_remaining":gate["rework_rounds_remaining"],"acceptance_allowed":gate["acceptance_allowed"]})
            self._checkpoint(f"visual-review-round-{round_no:02d}-awaiting", {"round":round_no,"preview_sha256":preview_sha,"rework_rounds_completed":gate["rework_rounds_completed"],"min_rework_rounds":gate["min_rework_rounds"],"acceptance_allowed":gate["acceptance_allowed"]})
            self._log("visual_review: awaiting structured DSH findings at " + str(submission_path))
            return "AWAITING_REVIEW"
        report_path = adjud_dir / "visual_review_report.json"
        if not report_path.is_file():
            adjud_dir.mkdir(parents=True, exist_ok=True)
            self._event("visual_review.adjudicating", {"round":round_no,"submission":str(submission_path)})
            self._worker("worker_visual_review.py", ["--mode","adjudicate","--submission",str(submission_path),"--packet",str(packet_path),"--round",str(round_no),"--out",str(adjud_dir)], f"visual_review/round_{round_no:02d}/adjudicate", timeout=120)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("schema_version") != "ai3d.dsh_mvp.visual_review.v1" or int(report.get("round",-1)) != round_no: raise RuntimeError("invalid visual review report")
        self._put_json("visual.review.report", ver, "visual-review-report", report, {"round":round_no,"assessment":report["assessment"],"reviewer":report["reviewer"]})
        entry = {"round":round_no,"assembly_version":am.get("artifact_version"),"preview_sha256":preview_sha,"review_report_artifact":"visual.review.report","review_report_version":ver,"report":report,"status":("ACCEPTED" if report["assessment"]=="accept" else "REWORK_REQUESTED")}
        vr["reviews"] = [x for x in vr["reviews"] if x.get("round") != round_no] + [entry]
        vr.update({"reviewer":report["reviewer"],"notes":report["summary"],"recorded_utc":report["created_utc"],"assessment":report["assessment"],"latest_report_artifact":"visual.review.report","latest_report_version":ver})
        if report["assessment"] == "accept":
            if not gate["acceptance_allowed"]:
                raise RuntimeError(f"visual acceptance blocked: hard policy requires at least {gate['min_rework_rounds']} completed reference-comparison rework iterations before acceptance/delivery; only {gate['rework_rounds_completed']} completed")
            vr.update({"status": report["visual_status_after"], "rework_rounds_completed": gate["rework_rounds_completed"], "min_rework_rounds": gate["min_rework_rounds"], "rework_rounds_remaining": 0, "acceptance_allowed": True})
            self.run["stages"][f"visual_review.round.{round_no:02d}"] = {"status":"ACCEPTED_BY_DSH_REVIEWER","skill_id":"mvp.visual_review","round":round_no,"visual_status":vr["status"],"review_report_artifact":"visual.review.report","review_report_version":ver,"findings":0,"rework_rounds_completed":gate["rework_rounds_completed"],"min_rework_rounds":gate["min_rework_rounds"]}
            self._save(); self._event("visual_review.accepted", {"round":round_no,"reviewer":report["reviewer"],"visual_status":vr["status"],"summary":report["summary"],"preview_sha256":preview_sha,"report_sha256":_sha(report_path),"rework_rounds_completed":gate["rework_rounds_completed"],"min_rework_rounds":gate["min_rework_rounds"]})
            self._checkpoint(f"visual-review-round-{round_no:02d}-accepted", {"round":round_no,"visual_status":vr["status"],"review_report_version":ver,"rework_rounds_completed":gate["rework_rounds_completed"],"min_rework_rounds":gate["min_rework_rounds"]})
            return "ACCEPTED"
        # Open, bounded visual findings: route only the named responsible skills and produce new immutable module versions.
        if round_no >= int(vr["max_rework_rounds"]):
            if not gate["acceptance_allowed"]:
                raise RuntimeError(f"rework budget exhausted before the hard minimum of {gate['min_rework_rounds']} completed rework iterations (completed {gate['rework_rounds_completed']})")
            vr["status"]="FAIL"; vr["assessment"]="rework_budget_exhausted"
            vr.update({"rework_rounds_completed":gate["rework_rounds_completed"],"min_rework_rounds":gate["min_rework_rounds"],"rework_minimum_met":True,"acceptance_allowed":False})
            self.run["stages"][f"visual_review.round.{round_no:02d}"] = {"status":"REWORK_BUDGET_EXHAUSTED","skill_id":"mvp.visual_review","round":round_no,"open_findings":len(report["findings"]),"review_report_artifact":"visual.review.report","review_report_version":ver,"rework_rounds_completed":gate["rework_rounds_completed"],"min_rework_rounds":gate["min_rework_rounds"],"rework_minimum_met":True}
            self._save(); self._event("visual_review.rework_budget_exhausted", {"round":round_no,"open_findings":[f["finding_id"] for f in report["findings"]],"rework_rounds_completed":gate["rework_rounds_completed"],"min_rework_rounds":gate["min_rework_rounds"],"rework_minimum_met":True})
            self._checkpoint(f"visual-review-round-{round_no:02d}-budget-exhausted", {"round":round_no,"open_findings":len(report["findings"]),"rework_rounds_completed":gate["rework_rounds_completed"],"min_rework_rounds":gate["min_rework_rounds"]})
            return "LIMIT"
        new_round = round_no + 1
        completed_after_rework = gate["rework_rounds_completed"] + 1
        minimum_met_after_rework = completed_after_rework >= MIN_REWORK_ROUNDS_BEFORE_DELIVERY
        tree = json.loads((self.run_dir / "reports" / "structure_tree.json").read_text(encoding="utf-8"))
        skill_to_node = {n["responsible_skill"]:n for n in tree["nodes"] if n.get("buildable") and n.get("responsible_skill")}
        assembly_actions = list(vr.get("assembly_rework_actions", []))
        assembly_skill_id = self.run.get("assembly_skill_id", "mvp.assembly")
        assembly_root = "drone.terran.assembly" if self.run.get("plan",{}).get("profile")=="terran_mining_drone_v1" else "r2.engine.assembly"
        self._event("visual_review.rework_requested", {"round":round_no,"reviewer":report["reviewer"],"next_round":new_round,"findings":[{"id":f["finding_id"],"skill":f["target_skill"],"action":f["action"],"area":f["area"]} for f in report["findings"]]})
        for f in report["findings"]:
            target=f["target_skill"]; action=f["action"]
            # Resume-safe: if an accepted immutable attempt already records this visual finding, reuse it instead of bumping again.
            reused=None
            for st in self.run.get("modules",{}).values():
                for att in st.get("attempts",[]):
                    vrq=(att.get("params") or {}).get("visual_rework") or {}
                    if att.get("status")=="accepted" and f["finding_id"] in (vrq.get("finding_ids") or []):
                        reused=att; break
                if reused: break
            if reused:
                f["status"]="REWORKED"; f["rework_version"]=reused["version"]; f["rework_module_id"]=reused.get("module_id", next((k for k,v in self.run.get("modules",{}).items() if reused in v.get("attempts",[])), None)); entry["status"]="ROUTED_AND_REWORKED"
                self._event("visual_rework.reused_accepted_attempt", {"finding_id":f["finding_id"],"target_skill":target,"action":action,"version":reused["version"],"round":new_round})
                continue
            if target==assembly_skill_id:
                if action not in assembly_actions: assembly_actions.append(action)
                f["status"]="REWORKED"; f["rework_version"]=f"1.0.{new_round}"; f["rework_module_id"]=assembly_root
                entry["status"]="ROUTED_AND_REWORKED"
                self._event("visual_rework.dispatched", {"finding_id":f["finding_id"],"target_skill":target,"action":action,"assembly_version_from":am.get("artifact_version"),"assembly_version_to":f"1.0.{new_round}","round":new_round})
                self._event("visual_rework.assembly_action_staged", {"finding_id":f["finding_id"],"action":action,"round":new_round})
                continue
            if target not in skill_to_node: raise RuntimeError("visual finding targets unsupported skill " + target)
            node=skill_to_node[target]; module_id=node["module_id"]
            prev=[a for a in self.run["modules"][module_id]["attempts"] if a["status"]=="accepted"][-1]
            major,minor,_=prev["version"].split("-")[0].split("."); next_version=f"{int(major)}.{int(minor)+1}.0"
            new_params=dict(prev.get("params") or {}); new_params["visual_rework"]={"round":new_round,"actions":[action],"finding_ids":[f["finding_id"]],"source_preview_sha256":preview_sha,"review_report_version":ver,"reviewer":report["reviewer"]}
            constraints=dict(prev.get("constraints") or {"reference_sha256":self.run["reference"]["sha256"],"parent_module_id":node["parent_module_id"],"design_frame":"X axis through z=1.75","allowed_domain":("terran_mining_drone_v1" if self.run.get("plan",{}).get("profile")=="terran_mining_drone_v1" else "reference2_engine_mvp_simplified"),"extra_assumptions":["Bounded visual rework from mvp.visual_review."]})
            self._event("visual_rework.dispatched", {"finding_id":f["finding_id"],"target_skill":target,"module_id":module_id,"action":action,"from_version":prev["version"],"to_version":next_version,"round":new_round})
            rec,module=self._register_module_attempt(target,module_id,next_version,new_params,constraints,repair_round=0)
            self._component_qa(rec,module); self._save()
            if not rec.get("technical_passed"): raise RuntimeError(f"visual rework {action} produced technically rejected {module_id}@{next_version}")
            f["status"]="REWORKED"; f["rework_version"]=next_version; f["rework_module_id"]=module_id
            entry["status"]="ROUTED_AND_REWORKED"
            self._event("visual_rework.accepted", {"finding_id":f["finding_id"],"target_skill":target,"module_id":module_id,"action":action,"version":next_version,"technical_passed":True})
        self.run.setdefault("assembly_history",[]).append(dict(am))
        self.run["assembly"]=None; self.run["overall_qa"]=None
        vr.update({"round":new_round,"rework_rounds_completed":completed_after_rework,"min_rework_rounds":MIN_REWORK_ROUNDS_BEFORE_DELIVERY,"rework_rounds_remaining":max(0,MIN_REWORK_ROUNDS_BEFORE_DELIVERY-completed_after_rework),"acceptance_allowed":minimum_met_after_rework,"rework_minimum_met":minimum_met_after_rework,"status":"REWORK_DISPATCHED","pending_review_round":new_round,"assembly_rework_actions":assembly_actions})
        self.run["stages"][f"visual_review.round.{round_no:02d}"]={"status":"REWORK_DISPATCHED","skill_id":"mvp.visual_review","round":round_no,"assessment":"rework","reviewer":report["reviewer"],"findings":[{"finding_id":f["finding_id"],"target_skill":f["target_skill"],"action":f["action"],"rework_version":f.get("rework_version")} for f in report["findings"]],"review_report_artifact":"visual.review.report","review_report_version":ver,"next_round":new_round,"rework_rounds_completed":completed_after_rework,"min_rework_rounds":MIN_REWORK_ROUNDS_BEFORE_DELIVERY,"rework_minimum_met":minimum_met_after_rework}
        self._save(); self._event("visual_review.rework_completed", {"completed_review_round":round_no,"next_round":new_round,"rework_rounds_completed":completed_after_rework,"min_rework_rounds":MIN_REWORK_ROUNDS_BEFORE_DELIVERY,"rework_minimum_met":minimum_met_after_rework,"new_versions":{f["target_skill"]:f.get("rework_version") for f in report["findings"]}})
        self._checkpoint(f"visual-rework-round-{new_round:02d}", {"review_round_completed":round_no,"new_round":new_round,"rework_rounds_completed":completed_after_rework,"min_rework_rounds":MIN_REWORK_ROUNDS_BEFORE_DELIVERY,"rework_minimum_met":minimum_met_after_rework,"versions":{f["target_skill"]:f.get("rework_version") for f in report["findings"]}})
        return "REWORKED"

    def _stage_delivery(self):
        vr = self.run.get("visual_review", {})
        gate = rework_gate(vr)
        if not gate["acceptance_allowed"]:
            raise RuntimeError(f"delivery blocked by hard policy: at least {gate['min_rework_rounds']} completed reference-comparison rework iterations are required before delivery; completed {gate['rework_rounds_completed']}, remaining {gate['rework_rounds_remaining']}")
        target = self.deliver_root / self.run_id
        if target.exists() and any(target.iterdir()):
            if self.run.get("delivery"):
                self._log("delivery: reuse exported folder"); return
            if target.parent != self.deliver_root or target.name != self.run_id:
                raise RuntimeError("delivery target exists and is not owned by this run: " + str(target))
            # Only this run's own incomplete export from an earlier failed attempt is rebuilt.
            shutil.rmtree(target)
        target.mkdir(parents=True, exist_ok=True)
        reports = target / "reports"; reports.mkdir(exist_ok=True)
        modules_out = target / "modules"; modules_out.mkdir(exist_ok=True)
        am = self.run["assembly"]
        vr_status = vr.get("status", "NOT_REVIEWED")
        final_status = ("COMPLETED_DSH_VISUAL_REVIEW_PASS_WITH_NOTES" if vr_status == "PASS_WITH_NOTES" else "COMPLETED_DSH_VISUAL_REVIEW_PASS" if vr_status == "PASS" else "COMPLETED_TECHNICAL_CANDIDATE_VISUAL_REWORK_LIMIT" if vr_status == "FAIL" else "COMPLETED_TECHNICAL_CANDIDATE_PENDING_VISUAL_REVIEW")
        profile = self.run.get("plan", {}).get("profile", "engine_cutaway_v1"); is_drone = profile == "terran_mining_drone_v1"
        final_blend = target / ("AI3D_DRONE_V1_GPU_ASSEMBLY.blend" if is_drone else "AI3D_DSH_MVP_ASSEMBLY.blend"); shutil.copy2(am["blend"], final_blend)
        if am.get("preview") and Path(am["preview"]).is_file():
            shutil.copy2(am["preview"], target / "preview.png")
        if is_drone:
            proc_src = Path(am["blend"]).parent / "process"
            if proc_src.is_dir(): shutil.copytree(proc_src, target / "process", dirs_exist_ok=True)
            for key,name in (("worker_stdout","gpu_worker_stdout.log"),("worker_stderr","gpu_worker_stderr.log")):
                p = am.get(key)
                if p and Path(p).is_file(): shutil.copy2(p, target / "process" / name)
        for src in (self.run_dir / "reports").glob("*.json"):
            shutil.copy2(src, reports / src.name)
        shutil.copy2(am["manifest_path"], reports / "assembly.json")
        shutil.copy2(self.run["overall_qa"]["path"], reports / "overall_qa_report.json")
        defect_report = {"schema_version": "ai3d.dsh_mvp.defect_routing.v1", "run_id": self.run_id, "policy": {"max_rounds_per_defect": 3, "new_version_only": True}, "defects": self.run["defects"]}
        _atomic_json(reports / "defect_routing_report.json", defect_report)
        # Full visual-review trail: actual render/ref comparison, DSH findings, adjudication and rework versions.
        vr_out = reports / "visual_review"; vr_out.mkdir(exist_ok=True)
        for rd in sorted((self.run_dir / "visual_review").glob("round_*")):
            dst = vr_out / rd.name; dst.mkdir(parents=True, exist_ok=True)
            for src_name, out_name in (("packet/review_packet.json", "review_packet.json"), ("packet/image_metrics.json", "image_metrics.json"), ("packet/comparison.png", "comparison.png"), ("adjudication/visual_review_report.json", "visual_review_report.json")):
                src = rd / src_name
                if src.is_file(): shutil.copy2(src, dst / out_name)
            sub = self.run_dir / "state" / "reviews" / f"{rd.name}_submission.json"
            if sub.is_file(): shutil.copy2(sub, dst / "dsh_submission.json")
        vr_summary = {
            "schema_version":"ai3d.dsh_mvp.visual_review_summary.v1",
            "skill_id":"mvp.visual_review",
            "status":vr_status,
            "round":vr.get("round"),
            "rework_rounds_completed":gate["rework_rounds_completed"],
            "min_rework_rounds_required":gate["min_rework_rounds"],
            "max_rework_rounds":vr.get("max_rework_rounds"),
            "rework_minimum_met":gate["acceptance_allowed"],
            "reviewer":vr.get("reviewer"),
            "summary":vr.get("notes"),
            "recorded_utc":vr.get("recorded_utc"),
            "review_rounds":[{"round":x.get("round"),"assembly_version":x.get("assembly_version"),"preview_sha256":x.get("preview_sha256"),"status":x.get("status"),"assessment":x.get("report",{}).get("assessment"),"review_report_artifact":x.get("review_report_artifact"),"review_report_version":x.get("review_report_version"),"findings":x.get("report",{}).get("findings",[])} for x in vr.get("reviews",[])],
        }
        _atomic_json(reports / "visual_review_report.json", vr_summary)
        for rec in self._accepted_modules():
            mod_dir = modules_out / rec["module_id"] / rec["version"]; mod_dir.mkdir(parents=True, exist_ok=True)
            mpath = Path(rec["module_json"]); shutil.copy2(mpath, mod_dir / "module.json"); shutil.copy2(mpath.parent / "module.blend", mod_dir / "module.blend")
            if rec.get("qa_json") and Path(rec["qa_json"]).is_file(): shutil.copy2(rec["qa_json"], mod_dir / "qa_report.json")
        # Keep failed v1 evidence for repaired modules as technical history.
        for module_id, state in self.run["modules"].items():
            for rec in state["attempts"]:
                if rec["status"] != "accepted" and rec.get("qa_json") and Path(rec["qa_json"]).is_file():
                    hist = reports / "failed_attempts" / module_id / rec["version"]; hist.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(rec["qa_json"], hist / "qa_report.json")
                    shutil.copy2(rec["module_json"], hist / "module.json")
                    shutil.copy2(rec["module_blend"], hist / "module.blend")
        self.run["delivery"] = {"status": final_status, "root": str(target), "blender_project": str(final_blend), "preview": str(target / "preview.png") if (target / "preview.png").is_file() else None, "delivery_manifest": str(reports / "delivery_manifest.json"), "final_blend_sha256": _sha(final_blend), "visual_status": vr_status, "visual_review_skill":"mvp.visual_review","visual_review_round":vr.get("round"),"visual_rework_rounds_completed":gate["rework_rounds_completed"],"visual_rework_min_rounds_required":gate["min_rework_rounds"],"visual_rework_max_rounds":vr.get("max_rework_rounds"),"visual_rework_minimum_met":gate["acceptance_allowed"]}
        self.run["status"] = final_status
        self.run["stages"]["delivery"] = {"status": "COMPLETE", "root": str(target), "visual_rework_rounds_completed":gate["rework_rounds_completed"], "visual_rework_min_rounds_required":gate["min_rework_rounds"]}
        self._save(); self._event("delivery.completed", {"root": str(target), "status": self.run["status"], "visual_status": vr_status, "visual_review_round":vr.get("round"), "visual_rework_rounds_completed":gate["rework_rounds_completed"], "visual_rework_min_rounds_required":gate["min_rework_rounds"], "visual_rework_minimum_met":gate["acceptance_allowed"]})
        self._checkpoint("delivery", {"visual_rework_rounds_completed":gate["rework_rounds_completed"], "visual_rework_min_rounds_required":gate["min_rework_rounds"], "visual_rework_minimum_met":gate["acceptance_allowed"]})
        # Export final state after the last checkpoint, then hash every delivered file except the manifest itself.
        state_copy = target / "run_state.json"
        shutil.copy2(self.state_path, state_copy)
        delivery_manifest = {"schema_version": "ai3d.dsh_mvp.delivery.v1", "run_id": self.run_id, "profile": profile, "created_utc": _iso(), "status": final_status, "technical_passed": True, "visual_status": vr_status, "visual_review_skill": "mvp.visual_review", "visual_review_round": vr.get("round"), "visual_rework_rounds_completed": gate["rework_rounds_completed"], "visual_rework_min_rounds_required": gate["min_rework_rounds"], "visual_rework_max_rounds": vr.get("max_rework_rounds"), "visual_rework_minimum_met": gate["acceptance_allowed"], "files": {}}
        manifest_path = reports / "delivery_manifest.json"
        for p in sorted(target.rglob("*")):
            if p.is_file() and p != manifest_path:
                rel = p.relative_to(target).as_posix(); delivery_manifest["files"][rel] = {"bytes": p.stat().st_size, "sha256": _sha(p)}
        _atomic_json(manifest_path, delivery_manifest)

    def run_workflow(self, reference_path, project_id=None, description="", profile=None, resume=False):
        if str(self.run.get("status", "")).startswith("COMPLETED_") and self.run.get("delivery"):
            self._event("resume.already_complete", {"run_id": self.run_id, "reused": True}); return self.run
        try:
            if not resume:
                self.run.update({"reference_path": str(Path(reference_path).resolve()), "project_id": project_id or _slug(Path(reference_path).stem), "description": description, "profile": profile, "status": "RUNNING"})
                self._event("run.created", {"run_id": self.run_id, "project_id": self.run["project_id"], "mvp_version": MVP_VERSION})
                self._save()
            else:
                self.run["status"] = "RUNNING"; self._event("resume.started", {"run_id": self.run_id, "completed_stages": list(self.run["stages"])}); self._save()
            self._stage_reference(); self._stage_structure(); self._stage_plan(); self._stage_modeling()
            while True:
                self._stage_assembly()
                outcome = self._stage_visual_review()
                if outcome == "AWAITING_REVIEW":
                    # Clean background exit 0: persisted state is the durable request for DSH multimodal findings.
                    return self.run
                if outcome in ("ACCEPTED", "LIMIT"):
                    break
                # REWORKED: assembly was invalidated; rebuild it from the newly accepted responsible-Skill versions and review again.
            self._stage_overall_qa(); self._stage_delivery()
            return self.run
        except Exception as exc:
            self.run["status"] = "FAILED"; self.run["error"] = {"type": type(exc).__name__, "message": str(exc), "traceback_tail": traceback.format_exc()[-2500:]}
            self._save(); self._event("run.failed", self.run["error"]); raise


def new_run_id():
    return "run-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
