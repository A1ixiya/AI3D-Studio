"""AI3D Studio V1 procedural modeling runtime.

This is the bridge between the native Agent Skill, the Skill Retriever and the generic
LLM+Blender-MCP modeling workflow. It does not generate geometry itself: the outer
multimodal agent performs Blender operations through its Blender MCP tools. This module
provides deterministic skill lookup/content loading, versioned run state and hard gates.
"""
from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
import os
import re
import uuid
from pathlib import Path

from jsonschema import Draft202012Validator


class ProceduralError(ValueError):
    def __init__(self, code: str, message: str, **details):
        super().__init__(message)
        self.code = code
        self.details = details


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _canonical_bytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


RUN_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,79}$")
MODELING_EXTENSIONS = {".blend", ".py", ".bpy", ".mesh", ".glb", ".gltf", ".fbx", ".obj", ".usd", ".usda", ".usdc", ".stl"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


class ProceduralRuntime:
    """Persistent generic workflow state, intentionally separate from legacy MVP runs."""

    TOOL_NAMES = [
        "proc_skill_search", "proc_skill_get", "proc_run_start", "proc_run_plan",
        "proc_record_build", "proc_record_gate", "proc_begin_review",
        "proc_submit_review", "proc_complete_rework", "proc_deliver", "proc_run_status",
    ]

    def __init__(self, home, profile: str):
        self.home = Path(home).expanduser().resolve()
        self.home.mkdir(parents=True, exist_ok=True)
        self.runs_dir = self.home / "runs"
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.profile = profile
        self.version = "1.1.1"
        configured = os.environ.get("AI3D_PROCEDURAL_SKILL_PACK")
        if configured:
            self.pack = Path(configured).expanduser().resolve()
        else:
            # procedural.py -> ai3d_dsh_mvp -> src -> dsh_mvp -> runtime -> studio_platform
            platform = Path(__file__).resolve().parents[4]
            self.pack = (platform / "procedural_skills" / "ai3d-studio").resolve()
        if not (self.pack / "SKILL.md").is_file():
            raise ProceduralError("SKILL_PACK_MISSING", f"AI3D Studio skill pack missing: {self.pack}")
        self.cards_doc = json.loads((self.pack / "registry" / "skill_cards.json").read_text(encoding="utf-8"))
        self.cards = {card["id"]: card for card in self.cards_doc["cards"]}
        self.schemas = {}
        for path in sorted((self.pack / "schemas").glob("*.schema.json")):
            schema = json.loads(path.read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
            self.schemas[path.name] = Draft202012Validator(schema)
        router_path = self.pack / "scripts" / "skill_router.py"
        spec = importlib.util.spec_from_file_location("_ai3d_skill_router", router_path)
        if spec is None or spec.loader is None:
            raise ProceduralError("SKILL_ROUTER_MISSING", str(router_path))
        self.router = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.router)

    # ------------------------------------------------------------------ info
    def info(self) -> dict:
        return {
            "version": self.version,
            "skill_pack": str(self.pack),
            "skill_pack_master": "ai3d-studio",
            "cards_available": sum(1 for c in self.cards.values() if c.get("availability") == "available"),
            "cards_total": len(self.cards),
            "vendored_sources": sorted({c["source"] for c in self.cards.values()}),
            "runtime_home": str(self.home),
            "tools": list(self.TOOL_NAMES),
            "minimum_rework_rounds": 3,
            "maximum_rework_rounds": 5,
            "early_acceptance_allowed": False,
        }

    # ---------------------------------------------------------- skill retrieval
    def skill_search(self, stage: str, tags: list[str] | None = None, object_types: list[str] | None = None,
                     reference_type: str = "any", complexity: str = "C2",
                     preferred_latency: str = "standard", top_k: int = 1) -> dict:
        query = {
            "stage": stage, "tags": tags or [], "object_types": object_types or [],
            "reference_type": reference_type, "complexity": complexity,
            "preferred_latency": preferred_latency,
            "available_tools": list(self.cards_doc["tools_canonical"]),
        }
        result = self.router.route(query, self.cards_doc, top_k)
        # A card is executable only when its actual assigned body exists inside this pack.
        for selected in result["selected"]:
            card = self.cards[selected["id"]]
            local = (self.pack / card["local_path"]).resolve()
            selected["availability"] = "available" if local.is_file() and local.is_relative_to(self.pack) else "missing_body"
            selected["local_path"] = card["local_path"]
        result["warnings"] = [w for w in result["warnings"] if "pending_import" not in w]
        if result["selected"] and result["selected"][0]["availability"] != "available":
            result["warnings"].append("selected skill body missing from installed pack")
        result["instruction"] = (
            "Load only the selected primary skill with proc_skill_get, and only for this subtask. "
            "All listed bodies are installed locally. Never concatenate both external orchestrators, "
            "never dump all cards, and keep AI3D core as sole owner of stages/rounds."
        )
        return result

    def skill_get(self, skill_id: str, offset: int = 0, max_chars: int = 16000) -> dict:
        if skill_id not in self.cards:
            raise ProceduralError("SKILL_NOT_RETRIEVED", "skill_id is not an allowed primary card", skill_id=skill_id)
        if not isinstance(offset, int) or offset < 0:
            raise ProceduralError("INVALID_OFFSET", "offset must be a nonnegative integer")
        if not isinstance(max_chars, int) or not 200 <= max_chars <= 40000:
            raise ProceduralError("INVALID_MAX_CHARS", "max_chars must be between 200 and 40000")
        card = self.cards[skill_id]
        path = (self.pack / card["local_path"]).resolve()
        if not path.is_file() or not path.is_relative_to(self.pack):
            raise ProceduralError("SKILL_BODY_MISSING", "selected skill body is absent", skill_id=skill_id)
        text = path.read_text(encoding="utf-8")
        chunk = text[offset:offset + max_chars]
        next_offset = offset + len(chunk) if offset + len(chunk) < len(text) else None
        return {
            "ok": True, "skill_id": skill_id, "source": card["source"], "role": card["role"],
            "cost": card["cost"], "availability": "available", "local_path": str(path),
            "summary": card["summary"], "total_chars": len(text), "offset": offset,
            "returned_chars": len(chunk), "next_offset": next_offset, "content": chunk,
            "reminder": "Use this skill only for the current subtask; AI3D core rules and >=3 evidence-based rework rounds still govern.",
        }

    # ---------------------------------------------------------------- run state
    def _run_path(self, run_id: str) -> Path:
        return self.runs_dir / run_id

    def _load(self, run_id: str) -> tuple[Path, dict]:
        if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
            raise ProceduralError("INVALID_RUN_ID", "run_id must be a safe lower-case identifier")
        run_dir = self._run_path(run_id)
        path = run_dir / "state.json"
        if not path.is_file():
            raise ProceduralError("RUN_NOT_FOUND", "procedural run not found", run_id=run_id)
        return run_dir, json.loads(path.read_text(encoding="utf-8"))

    def _event(self, run_dir: Path, state: dict, kind: str, data: dict) -> None:
        previous = state.get("event_head", "GENESIS")
        event = {"seq": int(state.get("event_seq", 0)) + 1, "utc": _now(), "kind": kind, "data": data, "prev": previous}
        event["hash"] = hashlib.sha256(_canonical_bytes(event)).hexdigest()
        with open(run_dir / "events.jsonl", "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
        state["event_seq"] = event["seq"]
        state["event_head"] = event["hash"]

    def _save(self, run_dir: Path, state: dict, kind: str | None = None, data: dict | None = None) -> None:
        state["updated_utc"] = _now()
        if kind is not None:
            self._event(run_dir, state, kind, data or {})
        target = run_dir / "state.json"
        temp = run_dir / f"state.tmp.{uuid.uuid4().hex}"
        temp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(temp, target)

    def _artifacts(self, paths: list[str], extensions: set[str] | None = None) -> list[dict]:
        if not isinstance(paths, list) or not paths:
            raise ProceduralError("EVIDENCE_REQUIRED", "at least one actual file path is required")
        out = []
        for raw in paths:
            if not isinstance(raw, str) or not raw.strip():
                raise ProceduralError("INVALID_PATH", "evidence paths must be non-empty strings")
            p = Path(raw).expanduser().resolve()
            if not p.is_file():
                raise ProceduralError("EVIDENCE_NOT_FOUND", "evidence file does not exist", path=str(p))
            if extensions is not None and p.suffix.lower() not in extensions:
                raise ProceduralError("WRONG_EVIDENCE_TYPE", "file type not accepted for this evidence", path=str(p), accepted=sorted(extensions))
            out.append({"path": str(p), "bytes": p.stat().st_size, "sha256": _sha_file(p)})
        return out

    def start(self, reference_path: str, project_id: str, description: str = "", run_id: str | None = None,
              deliver_root: str | None = None, reference_mode: str = "reference_guided",
              physical_assembly: bool = False) -> dict:
        ref = Path(reference_path).expanduser().resolve()
        if not ref.is_file():
            raise ProceduralError("REFERENCE_NOT_FOUND", "reference image/file does not exist", path=str(ref))
        if not isinstance(project_id, str) or not project_id.strip():
            raise ProceduralError("PROJECT_ID_REQUIRED", "project_id must be a non-empty string")
        if reference_mode not in ("reference_guided", "reference_locked", "expressive_scene"):
            raise ProceduralError("INVALID_REFERENCE_MODE", "reference_mode must be reference_guided, reference_locked or expressive_scene")
        run_id = run_id or "proc-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
            raise ProceduralError("INVALID_RUN_ID", "run_id must match [a-z0-9][a-z0-9._-]{0,79}")
        run_dir = self._run_path(run_id)
        if run_dir.exists():
            raise ProceduralError("RUN_EXISTS", "run_id already exists", run_id=run_id)
        run_dir.mkdir(parents=True)
        (run_dir / "reports").mkdir()
        (run_dir / "evidence").mkdir()
        deliver = Path(deliver_root).expanduser().resolve() if deliver_root else (self.home / "deliverables" / run_id).resolve()
        state = {
            "schema": "ai3d.procedural.run.v1", "run_id": run_id, "project_id": project_id,
            "profile": self.profile, "created_utc": _now(), "updated_utc": _now(),
            "status": "ACTIVE", "stage": "understanding", "description": description,
            "reference_path": str(ref), "reference_sha256": _sha_file(ref), "reference_bytes": ref.stat().st_size,
            "deliver_root": str(deliver), "event_seq": 0, "event_head": "GENESIS",
            "reference_mode": reference_mode, "physical_assembly": bool(physical_assembly), "quality_priorities": [],
            "reference_brief": None, "part_graph": None, "gates": {}, "builds": [],
            "artifact_hashes": {}, "reviews": [], "pending_findings": [], "qa_history": [],
            "open_findings": {},
            "rework_rounds_completed": 0, "min_rework_rounds": 3, "max_rework_rounds": 5,
            "early_acceptance_allowed": False, "visual_status": "NOT_REVIEWED",
            "awaiting_review": None, "delivery": None,
            "note": "Generic LLM+BlenderMCP procedural workflow. Modes are task-adaptive: reference_guided is not pixel-locked; expressive_scene does not require physical connectivity; physical_assembly requests task-scoped connectivity checks only for built assemblies. Technical gates do not equal visual PASS.",
        }
        self._save(run_dir, state, "run.started", {"project_id": project_id, "reference_sha256": state["reference_sha256"]})
        return {"ok": True, "run_id": run_id, "status": state["status"], "stage": state["stage"], "run_dir": str(run_dir), "deliver_root": str(deliver), "state": state}

    def _validate(self, key: str, obj: dict) -> None:
        errors = sorted(self.schemas[key].iter_errors(obj), key=lambda e: list(e.path))
        if errors:
            detail = ["/".join(str(x) for x in e.path) + ": " + e.message for e in errors[:12]]
            raise ProceduralError("SCHEMA_INVALID", f"{key} validation failed", errors=detail)

    def plan(self, run_id: str, reference_brief: dict, part_graph: dict, planner: str = "") -> dict:
        run_dir, state = self._load(run_id)
        if state["status"] != "ACTIVE" or state["stage"] != "understanding":
            raise ProceduralError("INVALID_STAGE", "plan can only be recorded once at the initial understanding stage", stage=state["stage"])
        self._validate("reference_brief.schema.json", reference_brief)
        self._validate("part_graph.schema.json", part_graph)
        if part_graph["project_id"] != state["project_id"]:
            raise ProceduralError("PROJECT_MISMATCH", "part_graph.project_id must equal run project_id")
        parts = part_graph["parts"]
        ids = [p["id"] for p in parts]
        if len(ids) != len(set(ids)):
            raise ProceduralError("DUPLICATE_PART_ID", "part ids must be unique")
        idset = set(ids)
        for p in parts:
            parent = p.get("parent")
            if parent is not None and (parent == p["id"] or parent not in idset):
                raise ProceduralError("INVALID_PARENT", "part parent must be another existing part", part=p["id"], parent=parent)
            if "route" in p and "model_role" in p["route"] and p["route"]["model_role"] not in ("architect", "builder", "reviewer", "auditor"):
                raise ProceduralError("INVALID_MODEL_ROLE", "unsupported route.model_role", part=p["id"])
        # parent graph must be acyclic
        parents = {p["id"]: p.get("parent") for p in parts}
        for pid in ids:
            seen = set()
            cur = pid
            while cur is not None:
                if cur in seen:
                    raise ProceduralError("PARENT_CYCLE", "part parent graph contains a cycle", part=pid)
                seen.add(cur)
                cur = parents[cur]
        if set(part_graph["build_order"]) - idset:
            raise ProceduralError("UNKNOWN_BUILD_PART", "build_order references unknown part ids")
        ev = (run_dir / "reports" / "reference_brief.json")
        pg = (run_dir / "reports" / "part_graph.json")
        ev.write_text(json.dumps(reference_brief, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        pg.write_text(json.dumps(part_graph, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        state["reference_brief"] = {"path": str(ev), "sha256": _sha_file(ev)}
        state["part_graph"] = {"path": str(pg), "sha256": _sha_file(pg), "parts": len(parts), "build_order": part_graph["build_order"]}
        # Priorities are task-scoped, never global hard rules. The LLM owns design judgment;
        # the runtime only records which quality axes should dominate review/rework.
        complexity = reference_brief.get("global", {}).get("complexity", "C2")
        mode = state.get("reference_mode", "reference_guided")
        if mode == "expressive_scene":
            priorities = ["camera_composition_and_framing", "mood_atmosphere_and_lighting", "depth_layers_and_scale", "stylistic_coherence"]
        elif state.get("physical_assembly"):
            priorities = ["structural_integrity_and_real_assembly_connectivity", "macro_structure_topology_scale_and_complexity_preservation", "subsystem_inventory_diversity_and_module_variation", "geometric_detail_hierarchy_density_and_readability", "reference_style_material_and_lighting_as_final_polish"]
        elif complexity in ("C3", "C4"):
            priorities = ["macro_structure_topology_scale_and_complexity_preservation", "subsystem_inventory_diversity_and_module_variation", "geometric_detail_hierarchy_density_and_construction_readability", "design_coherence_and_physical_plausibility_without_simplification", "reference_style_material_and_lighting_as_final_polish"]
        else:
            priorities = ["design_identity_and_coherence", "structure_hierarchy_complexity_and_geometric_detail", "composition_readability", "style_material_and_surface_quality"]
        state["quality_priorities"] = priorities
        state["gates"]["G0_REFERENCE"] = {"passed": True, "kind": "planner_declared_vision", "planner": planner, "note": "Schema/record evidence only; runtime cannot verify that the model actually inspected pixels.", "utc": _now()}
        state["gates"]["G1_PLAN"] = {"passed": True, "evidence": [str(ev), str(pg)], "planner": planner, "utc": _now()}
        state["stage"] = "blockout"
        self._save(run_dir, state, "plan.recorded", {"parts": len(parts), "reference_brief_sha256": state["reference_brief"]["sha256"], "part_graph_sha256": state["part_graph"]["sha256"]})
        return {"ok": True, "run_id": run_id, "stage": state["stage"], "parts": parts, "build_order": part_graph["build_order"]}

    def record_build(self, run_id: str, part_id: str, version: str, summary: str, script_path: str | None = None, qa: dict | None = None) -> dict:
        run_dir, state = self._load(run_id)
        if state["status"] != "ACTIVE" or state["stage"] in ("understanding",):
            raise ProceduralError("INVALID_STATUS", "record_build requires an active planned run", status=state["status"], stage=state["stage"])
        if not state["part_graph"]:
            raise ProceduralError("PLAN_REQUIRED", "record plan before builds")
        known = {p["id"] for p in json.loads(Path(state["part_graph"]["path"]).read_text(encoding="utf-8"))["parts"]}
        if part_id not in known:
            raise ProceduralError("UNKNOWN_PART", "part_id not present in PartGraph", part_id=part_id)
        if not isinstance(summary, str) or not summary.strip() or not isinstance(version, str) or not version.strip():
            raise ProceduralError("BUILD_SUMMARY_REQUIRED", "version and summary are required")
        evidence = self._artifacts([script_path]) if script_path else []
        for e in evidence:
            state["artifact_hashes"][e["path"]] = e["sha256"]
        entry = {"seq": len(state["builds"]) + 1, "utc": _now(), "part_id": part_id, "version": version, "summary": summary, "evidence": evidence, "qa": qa or {}}
        state["builds"].append(entry)
        if state["stage"] == "blockout":
            state["stage"] = "modeling"
        self._save(run_dir, state, "build.recorded", {"part_id": part_id, "version": version, "seq": entry["seq"]})
        return {"ok": True, "build_seq": entry["seq"], "part_id": part_id, "version": version, "files_hashed": len(evidence)}

    def record_gate(self, run_id: str, gate: str, passed: bool, evidence: list[str] | None = None, notes: str = "") -> dict:
        run_dir, state = self._load(run_id)
        allowed = {"G2_BLOCKOUT": "modeling", "G3_ASSEMBLY": "surfacing", "TECH_QA": "visual_review_ready"}
        if gate not in allowed:
            raise ProceduralError("INVALID_GATE", "gate must be G2_BLOCKOUT, G3_ASSEMBLY or TECH_QA (G0/G1 are set by proc_run_plan)")
        if state["status"] != "ACTIVE":
            raise ProceduralError("INVALID_STATUS", "record_gate requires ACTIVE run", status=state["status"])
        if not isinstance(passed, bool):
            raise ProceduralError("INVALID_PASSED", "passed must be true or false")
        artifacts = self._artifacts(evidence or []) if passed else []
        state["gates"][gate] = {"passed": passed, "evidence": artifacts, "notes": notes, "utc": _now()}
        if passed:
            if gate == "G2_BLOCKOUT":
                state["stage"] = "modeling"
            elif gate == "G3_ASSEMBLY":
                state["stage"] = "surfacing_render"
            elif gate == "TECH_QA":
                state["stage"] = "visual_review_ready"
        self._save(run_dir, state, "gate.recorded", {"gate": gate, "passed": passed, "evidence_count": len(artifacts)})
        return {"ok": True, "gate": gate, "passed": passed, "stage": state["stage"], "evidence": artifacts}

    def begin_review(self, run_id: str, render_path: str) -> dict:
        run_dir, state = self._load(run_id)
        if state["status"] != "ACTIVE":
            raise ProceduralError("INVALID_STATUS", "begin_review requires ACTIVE run; complete pending rework first", status=state["status"])
        required = ("G2_BLOCKOUT", "G3_ASSEMBLY", "TECH_QA")
        missing = [g for g in required if not state["gates"].get(g, {}).get("passed")]
        if missing:
            raise ProceduralError("PREREQUISITE_GATE_FAILED", "blockout, assembly and technical QA gates must pass before visual review", missing=missing)
        art = self._artifacts([render_path], IMAGE_EXTENSIONS)[0]
        prior_renders = {r["render"]["sha256"] for r in state.get("reviews", []) if r.get("render")}
        if art["sha256"] in prior_renders:
            raise ProceduralError("REUSED_RENDER", "this render is byte-identical to a previously reviewed render; produce a new actual render after modifications")
        packet = {"round": state["rework_rounds_completed"], "utc": _now(), "render": art, "reviewed": False}
        state["awaiting_review"] = packet
        state["status"] = "AWAITING_VISUAL_REVIEW"
        state["stage"] = "visual_review"
        self._save(run_dir, state, "review.begun", {"round": packet["round"], "render_sha256": art["sha256"], "render_path": art["path"]})
        return {"ok": True, "run_id": run_id, "status": state["status"], "round": packet["round"], "render": art, "instruction": "Actually inspect this image against the reference, then submit structured findings. accept is rejected before 3 completed rework rounds."}

    def submit_review(self, run_id: str, reviewer: str, assessment: str, summary: str, findings: list[dict]) -> dict:
        run_dir, state = self._load(run_id)
        if state["status"] != "AWAITING_VISUAL_REVIEW" or not state["awaiting_review"]:
            raise ProceduralError("NO_PENDING_REVIEW", "begin_review must be called first", status=state["status"])
        if not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(summary, str) or not summary.strip():
            raise ProceduralError("REVIEW_META_REQUIRED", "reviewer and summary are required")
        completed = int(state["rework_rounds_completed"])
        if assessment not in ("accept", "rework"):
            raise ProceduralError("INVALID_ASSESSMENT", "assessment must be accept or rework")
        if not isinstance(findings, list):
            raise ProceduralError("INVALID_FINDINGS", "findings must be a list")
        for i, finding in enumerate(findings):
            if not isinstance(finding, dict):
                raise ProceduralError("INVALID_FINDING", "finding must be an object", index=i)
            self._validate("review_finding.schema.json", finding)
        if assessment == "accept":
            if completed < state["min_rework_rounds"] or state["early_acceptance_allowed"]:
                raise ProceduralError("EARLY_ACCEPTANCE_BLOCKED", f"at least {state['min_rework_rounds']} completed reference-comparison rework rounds are required", completed=completed, required=state["min_rework_rounds"])
            if any(f.get("severity") == "critical" and f.get("status") == "open" for f in findings):
                raise ProceduralError("CRITICAL_FINDINGS_OPEN", "cannot accept while critical findings remain open")
            tracked = dict(state.get("open_findings", {}))
            for f in findings:
                fid = f.get("id")
                if f.get("status") in ("resolved", "rolled_back"):
                    tracked.pop(fid, None)
            if tracked:
                raise ProceduralError("OPEN_FINDINGS_REMAIN", "earlier findings are still unresolved; submit explicit resolved evidence for each carried finding", open_ids=sorted(tracked))
            # Persist closure of carried findings on acceptance. Without this write,
            # status would still show resolved items as open although the run advanced.
            state["open_findings"] = tracked
            packet = state["awaiting_review"]; packet["reviewed"] = True
            record = {"utc": _now(), "round": completed, "kind": "acceptance", "reviewer": reviewer, "summary": summary, "findings": findings, "render": packet["render"]}
            state["reviews"].append(record); state["visual_status"] = "VISUAL_ACCEPTED"; state["status"] = "VISUAL_ACCEPTED"; state["stage"] = "delivery"; state["pending_findings"] = []; state["awaiting_review"] = None
            self._save(run_dir, state, "review.accepted", {"round": completed, "rework_rounds_completed": completed, "render_sha256": packet["render"]["sha256"]})
            return {"ok": True, "assessment": "accept", "status": state["status"], "rework_rounds_completed": completed, "next": "proc_deliver"}
        if completed >= state["max_rework_rounds"]:
            raise ProceduralError("REWORK_BUDGET_EXHAUSTED", "maximum rework rounds already consumed", completed=completed, maximum=state["max_rework_rounds"])
        if not findings:
            raise ProceduralError("FINDING_REQUIRED", "rework requires at least one evidence-based finding")
        actionable = [f for f in findings if f.get("status") == "open" and f.get("action") and f.get("evidence") and f.get("acceptance")]
        if not actionable:
            raise ProceduralError("NO_ACTIONABLE_FINDING", "at least one open finding with evidence/action/acceptance is required")
        tracked = dict(state.get("open_findings", {}))
        for f in findings:
            fid = f.get("id")
            if f.get("status") == "resolved":
                tracked.pop(fid, None)
            elif f.get("status") in ("open", "in_progress"):
                tracked[fid] = {"id": fid, "severity": f.get("severity"), "category": f.get("category"), "part_ids": f.get("part_ids"), "opened_round": f.get("round"), "defect": f.get("defect")}
        state["open_findings"] = tracked
        packet = state["awaiting_review"]; packet["reviewed"] = True
        record = {"utc": _now(), "round": completed, "kind": "rework_requested", "reviewer": reviewer, "summary": summary, "findings": findings, "render": packet["render"]}
        state["reviews"].append(record); state["pending_findings"] = findings; state["status"] = "REWORK_REQUIRED"; state["stage"] = "rework"; state["awaiting_review"] = None
        self._save(run_dir, state, "review.rework_requested", {"round": completed, "finding_ids": [f["id"] for f in findings], "rework_rounds_completed": completed})
        return {"ok": True, "assessment": "rework", "status": state["status"], "rework_rounds_completed": completed, "required_next": ["apply real modeling changes through Blender MCP", "save new blend/script artifacts", "run technical QA", "call proc_complete_rework"]}

    def complete_rework(self, run_id: str, summary: str, changed_paths: list[str], qa: dict) -> dict:
        run_dir, state = self._load(run_id)
        if state["status"] != "REWORK_REQUIRED" or not state["pending_findings"]:
            raise ProceduralError("NO_PENDING_REWORK", "submit rework findings before completing a rework round", status=state["status"])
        completed = int(state["rework_rounds_completed"])
        if completed >= state["max_rework_rounds"]:
            raise ProceduralError("REWORK_BUDGET_EXHAUSTED", "maximum rework rounds reached")
        if not isinstance(summary, str) or not summary.strip():
            raise ProceduralError("REWORK_SUMMARY_REQUIRED", "summary of actual changes is required")
        if not isinstance(qa, dict) or qa.get("passed") is not True:
            raise ProceduralError("QA_NOT_PASSED", "qa must be an object with passed=true after re-running affected checks")
        artifacts = self._artifacts(changed_paths)
        modeling = [a for a in artifacts if Path(a["path"]).suffix.lower() in MODELING_EXTENSIONS]
        if not modeling:
            raise ProceduralError("MODELING_EVIDENCE_REQUIRED", "changed_paths must include a real .blend/.py geometry artifact; render/image edits alone do not count")
        changed = []
        unchanged = []
        for a in modeling:
            old = state["artifact_hashes"].get(a["path"])
            if old == a["sha256"]:
                unchanged.append({"path": a["path"], "sha256": a["sha256"]})
            else:
                changed.append({"path": a["path"], "previous_sha256": old, "new_sha256": a["sha256"], "bytes": a["bytes"]})
        if not changed:
            raise ProceduralError("NO_ACTUAL_CHANGE", "no modeling artifact content hash differs from its recorded version", unchanged=unchanged)
        for a in modeling:
            if any(c["path"] == a["path"] for c in changed):
                state["artifact_hashes"][a["path"]] = a["sha256"]
        completed += 1
        entry = {"round": completed, "utc": _now(), "summary": summary, "changes": changed, "unchanged_attachments": unchanged, "all_artifacts": artifacts, "qa": qa, "resolved_findings_claimed": [f["id"] for f in state["pending_findings"]]}
        state["qa_history"].append({"round": completed, "utc": entry["utc"], "qa": qa})
        state["rework_rounds_completed"] = completed
        state["pending_findings"] = []
        state["status"] = "ACTIVE"; state["stage"] = "review_ready"; state["visual_status"] = "REWORK_COMPLETED_PENDING_REREVIEW"
        # qa is the fresh post-change technical check supplied with this round. It refreshes
        # the TECH_QA evidence; visual acceptance still requires a new render and review.
        state["gates"]["TECH_QA"] = {"passed": True, "qa": qa, "round": completed, "utc": entry["utc"], "notes": "technical QA re-run after rework round " + str(completed)}
        self._save(run_dir, state, "rework.completed", {"round": completed, "changes": changed})
        return {"ok": True, "round": completed, "rework_rounds_completed": completed, "remaining_to_minimum": max(0, state["min_rework_rounds"] - completed), "changes": changed, "required_next": ["save/render the newly changed assembly", "call proc_begin_review with the new actual render"]}

    def deliver(self, run_id: str, summary: str, deliverables: list[str]) -> dict:
        run_dir, state = self._load(run_id)
        if state["status"] != "VISUAL_ACCEPTED" or state["visual_status"] != "VISUAL_ACCEPTED":
            raise ProceduralError("VISUAL_ACCEPTANCE_REQUIRED", "final visual acceptance is required before delivery", status=state["status"])
        completed = int(state["rework_rounds_completed"])
        if completed < state["min_rework_rounds"]:
            raise ProceduralError("REWORK_MINIMUM_NOT_MET", "delivery blocked by minimum rework gate", completed=completed, required=state["min_rework_rounds"])
        if not isinstance(summary, str) or not summary.strip():
            raise ProceduralError("DELIVERY_SUMMARY_REQUIRED", "delivery summary required")
        arts = self._artifacts(deliverables)
        if not any(Path(a["path"]).suffix.lower() == ".blend" for a in arts):
            raise ProceduralError("EDITABLE_BLEND_REQUIRED", "delivery must include the final editable .blend")
        manifest = {"schema": "ai3d.procedural.delivery.v1", "run_id": run_id, "project_id": state["project_id"], "utc": _now(), "summary": summary, "rework_rounds_completed": completed, "visual_status": state["visual_status"], "remediation_rounds": state["qa_history"], "reviews": state["reviews"], "deliverables": arts, "event_head": state["event_head"]}
        deliver_dir = Path(state["deliver_root"]); deliver_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = deliver_dir / "AI3D_STUDIO_V1_DELIVERY.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        state["delivery"] = {"utc": manifest["utc"], "summary": summary, "manifest": str(manifest_path), "manifest_sha256": _sha_file(manifest_path), "deliverables": arts, "rework_rounds_completed": completed}
        state["status"] = "COMPLETED"; state["stage"] = "delivered"
        self._save(run_dir, state, "run.delivered", {"deliverables": arts, "manifest_sha256": state["delivery"]["manifest_sha256"], "rework_rounds_completed": completed})
        return {"ok": True, "status": state["status"], "delivery": state["delivery"], "event_head": state["event_head"]}

    def status(self, run_id: str) -> dict:
        _, state = self._load(run_id)
        summary = {k: state.get(k) for k in ("schema", "run_id", "project_id", "profile", "status", "stage", "created_utc", "updated_utc", "reference_path", "reference_sha256", "deliver_root", "visual_status", "rework_rounds_completed", "min_rework_rounds", "max_rework_rounds", "early_acceptance_allowed", "event_seq", "event_head", "awaiting_review", "pending_findings", "delivery")}
        summary["reference_mode"] = state.get("reference_mode", "reference_guided")
        summary["physical_assembly"] = state.get("physical_assembly", False)
        summary["quality_priorities"] = state.get("quality_priorities", [])
        summary["open_findings"] = list(state.get("open_findings", {}).values())
        summary["gates"] = {k: {"passed": v.get("passed"), "stale_after_rework": v.get("stale_after_rework", False), "notes": v.get("notes", "")} for k, v in state.get("gates", {}).items()}
        summary["parts"] = state["part_graph"]["parts"] if state.get("part_graph") else 0
        summary["build_count"] = len(state.get("builds", []))
        summary["review_count"] = len(state.get("reviews", []))
        summary["rework_rounds_remaining"] = max(0, state["min_rework_rounds"] - state["rework_rounds_completed"])
        return {"ok": True, "run": summary}
