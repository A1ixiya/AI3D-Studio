"""Deterministic capability-aware planner for the DSH MVP."""
from __future__ import annotations
import hashlib
import json
from datetime import datetime, timezone
from .visual_rules import DEFAULT_MAX_REWORK_ROUNDS, MIN_REWORK_ROUNDS_BEFORE_DELIVERY

PROJECT_PARAMS = {
    "mvp.blade_master": {"recipe": "naca_twisted_14_sections_v1", "nominal_blade_count": 30, "material_preset": "dark_forged_blade"},
    "mvp.rotor_hub_spinner": {"recipe": "forged_hub_ogive_v1", "material_preset": "dark_forged_hub_spinner"},
    "mvp.housing_core": {"recipe": "front_case_rear_drum_v1", "material_preset": "cast_painted_lamp"},
    "mvp.piping": {"recipe": "external_harness_tubes_v1", "route_profile": "compact_nominal", "clearance_offset_m": 0.0, "clearance_min_m": 0.035, "material_preset": "rubber_orange_copper"},
    "mvp.support_skid": {"recipe": "heavy_skid_pedestal_v1", "material_preset": "painted_cast_hazard"},
}

SKILL_ORDER = ["mvp.blade_master", "mvp.rotor_hub_spinner", "mvp.housing_core", "mvp.piping", "mvp.support_skid"]

DRONE_PARAMS = {
    "mvp.drone_cargo": {"recipe": "terran_rust_cargo_drum_ivory_cage_v1", "material_preset": "cargo_brown_ivory_gunmetal"},
    "mvp.drone_frame": {"recipe": "terran_red_ring_ivory_armor_chassis_v1", "material_preset": "ivory_oxide_red_gunmetal"},
    "mvp.drone_hatch": {"recipe": "terran_bronze_concentric_hatch_four_clamps_v1", "material_preset": "aged_bronze_blackened_steel"},
    "mvp.drone_sensors": {"recipe": "terran_twin_triple_amber_sensor_pods_v1", "material_preset": "ivory_gunmetal_amber_emissive"},
    "mvp.drone_emitters": {"recipe": "terran_laser_violet_engine_orange_toolpods_v1", "material_preset": "ivory_red_gunmetal_emissive"},
    "mvp.drone_antennae": {"recipe": "terran_four_diagonal_amber_tipped_booms_v1", "material_preset": "dark_bronze_gunmetal_amber_emissive"},
}
DRONE_SKILL_ORDER = ["mvp.drone_cargo", "mvp.drone_frame", "mvp.drone_hatch", "mvp.drone_sensors", "mvp.drone_emitters", "mvp.drone_antennae"]


def make_task(task_id, kind, depends_on, **kw):
    return {"task_id": task_id, "kind": kind, "depends_on": list(depends_on), **kw}


def build_plan(structure, registry):
    if structure.get("schema_version") != "ai3d.structure.tree.v1":
        raise ValueError("unsupported structure document")
    is_drone = structure.get("profile") == "terran_mining_drone_v1"
    order = DRONE_SKILL_ORDER if is_drone else SKILL_ORDER
    param_table = DRONE_PARAMS if is_drone else PROJECT_PARAMS
    root_id = "drone.terran.assembly" if is_drone else "r2.engine.assembly"
    assembly_skill = "mvp.drone_assembly" if is_drone else "mvp.assembly"
    assembly_worker = "workers/worker_drone_assembly.py" if is_drone else "workers/worker_assembly.py"
    tasks = []
    gaps = []
    modeling_ids = []
    for skill_id in order:
        try:
            skill = registry.get(skill_id)
        except Exception:
            gaps.append({"capability": skill_id, "reason": "not registered"})
            continue
        nodes = [n for n in structure["nodes"] if n.get("buildable") and n.get("responsible_skill") == skill_id]
        if not nodes:
            gaps.append({"capability": skill_id, "reason": "no buildable structure node assigned"})
            continue
        if not skill["dispatch_enabled"]:
            gaps.append({"capability": skill_id, "reason": "dispatch disabled in registry"})
            continue
        for node in nodes:
            module_id = node["module_id"]
            modeling_ids.append(module_id)
            params = dict(param_table.get(skill_id, {}))
            build = make_task(
                "build:" + module_id, "modeling", [], skill_id=skill_id, skill_version=skill["version"],
                module_id=module_id, version="1.0.0", target_node=module_id, params=params,
                skill_manifest_sha256=skill["_manifest_sha256"], expected_qc=skill["qa_entry"],
                outputs=["module.blend", "module.json", "stdout/stderr log", "OperationResult"],
            )
            qa = make_task(
                "qa:" + module_id, "component_qa", [build["task_id"]], skill_id=skill_id,
                module_id=module_id, version="1.0.0", qa_entry=skill["qa_entry"],
                outputs=["qa_raw.json", "QAReport", "Defect[]"],
            )
            tasks.extend([build, qa])
    tasks.append(make_task("assembly:"+root_id, "assembly", ["qa:" + m for m in modeling_ids], skill_id=assembly_skill, module_id=root_id, version="1.0.0", worker_entry=assembly_worker, outputs=(["assembled_drone.blend", "preview_gpu.png", "assembly.json", "process/stage PNG frames", "GPU render evidence"] if is_drone else ["assembled.blend", "preview.png", "assembly.json"])))
    tasks.append(make_task("visual_review:"+root_id, "visual_review", ["assembly:"+root_id], skill_id="mvp.visual_review", module_id=root_id, version="1.0.0", worker_entry="workers/worker_visual_review.py", outputs=["comparison.png", "image_metrics.json", "review_packet.json", "DSH findings", "visual_review_report.json", "bounded rework dispatch"]))
    tasks.append(make_task("overall_qa:"+root_id, "overall_qa", ["visual_review:"+root_id], module_id=root_id, outputs=["overall_qa.json", "visual_review_state"]))
    tasks.append(make_task("delivery:"+root_id, "delivery", ["overall_qa:"+root_id], module_id=root_id, outputs=["final.blend", "preview.png", "reports", "content hashes"]))
    explicit_gaps = ([
        {"capability": "game-production / scanned hard-surface fidelity", "reason": "MVP Skills are procedural stylized approximations of the concept hero, not EVE game assets or scanned models"},
        {"capability": "automatic photoreal semantic visual QA", "reason": "mvp.visual_review is a DSH multimodal agent-in-the-loop comparator with bounded rework; no independent photo-level PASS is claimed"},
        {"capability": "logos, decorative microtext, exact unseen internal mechanisms and rigging", "reason": "sheet branding and hidden mechanics are outside this modeling pass; drone is delivered in rigid static hero pose"},
        {"capability": "operational laser/engine/thrust/sensor certification", "reason": "colored emissives and pod functions are visual design cues only; no game-engine runtime or physics validation"},
    ] if is_drone else [
        {"capability": "photo-level geometry/material fidelity", "reason": "MVP Skills are simplified experimental procedural approximations"},
        {"capability": "automatic photo-level semantic visual QA", "reason": "mvp.visual_review is an experimental DSH multimodal comparator with bounded rework routing; it does not claim independent automatic photo-level PASS"},
        {"capability": "full engine internals/complete harness/cast surface micro-detail", "reason": "hidden or underspecified in single reference; outside this first vertical slice"},
        {"capability": "motion/strength/aero certification", "reason": "rotor grouping is a design hypothesis; no operational validation"},
    ])
    return {
        "schema_version": "ai3d.dsh_mvp.plan.v1",
        "profile": structure.get("profile", "engine_cutaway_v1"),
        "assembly_skill_id": assembly_skill,
        "project_id": structure["project_id"],
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "structure_reference": structure.get("reference_sha256"),
        "planner": {"mode": "capability_match_from_local_registry", "registry_count": len(registry.list_skills()), "deterministic": True},
        "tasks": tasks,
        "build_order": modeling_ids,
        "declared_capability_gaps": gaps + explicit_gaps,
        "repair_policy": {"max_rounds_per_defect": 3, "new_version_only": True, "affected_module_recompute_only": True, "stop_if_no_improvement": True, "visual_rework_min_rounds_required": MIN_REWORK_ROUNDS_BEFORE_DELIVERY, "visual_rework_max_rounds": DEFAULT_MAX_REWORK_ROUNDS, "visual_rework_only_responsible_skills": True, "visual_rework_acceptance_before_minimum_allowed": False},
        "plan_sha256": None,
    }


def finalize_plan(plan):
    if plan.get("plan_sha256") is not None:
        return plan
    copy = dict(plan)
    copy.pop("plan_sha256", None)
    raw = json.dumps(copy, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    copy["plan_sha256"] = hashlib.sha256(raw).hexdigest()
    return copy
