"""Shared Blender-side helpers for DSH MVP experimental modeling workers."""
from __future__ import annotations
import hashlib
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
STABLE = ROOT / "releases" / "artifacts" / "ai3d_blender-0.2.0"
for p in (str(STABLE),):
    if p not in sys.path:
        sys.path.insert(0, p)

import bpy
import bmesh
from mathutils import Vector, Matrix
from ai3d_blender import __version__ as STABLE_VERSION
from ai3d_blender import geometry as G
from ai3d_blender import materials as M

Z0 = 1.75
X0 = -3.14


def palette():
    def get(name, base, metallic, rough, **kw):
        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = M.pbr_material(name, base, metallic, rough, **kw)
        return mat
    return {
        "cast": get("MVP_CastGunmetal", (0.052, 0.060, 0.073), 0.74, 0.385, rough_variation=0.16, noise_scale=34, bump_strength=0.19, bump_distance=0.0065),
        "paint": get("MVP_IndustrialBlueGreyPaint", (0.064, 0.077, 0.096), 0.54, 0.37, rough_variation=0.14, noise_scale=29, bump_strength=0.13, bump_distance=0.006),
        "dark": get("MVP_BlackOxide", (0.022, 0.027, 0.034), 0.80, 0.325, rough_variation=0.14, noise_scale=36, bump_strength=0.12, bump_distance=0.0045),
        "steel": get("MVP_MachinedSteel", (0.27, 0.30, 0.34), 0.965, 0.255, rough_variation=0.10, noise_scale=38, bump_strength=0.075, bump_distance=0.004),
        "gunmetal": get("MVP_DullGunmetal", (0.088, 0.102, 0.122), 0.88, 0.315, rough_variation=0.12, noise_scale=31, bump_strength=0.085, bump_distance=0.004),
        "spinner": get("MVP_SpinnerSatinAlloy", (0.195, 0.210, 0.232), 0.93, 0.255, rough_variation=0.065, noise_scale=42, bump_strength=0.035, bump_distance=0.0035),
        "hub": get("MVP_HubForgedAlloy", (0.052, 0.061, 0.075), 0.72, 0.35, rough_variation=0.09, noise_scale=36, bump_strength=0.075, bump_distance=0.004),
        "blade": get("MVP_BladeForgedTitanium", (0.032, 0.039, 0.050), 0.28, 0.48, rough_variation=0.10, noise_scale=39, bump_strength=0.040, bump_distance=0.0025),
        "rubber": get("MVP_RubberEPDM", (0.011, 0.014, 0.019), 0.07, 0.465, rough_variation=0.14, noise_scale=44, bump_strength=0.27, bump_distance=0.006),
        "braid": get("MVP_BraidedSteelFeed", (0.072, 0.081, 0.097), 0.86, 0.335, rough_variation=0.16, noise_scale=56, bump_strength=0.32, bump_distance=0.006),
        "spin": get("MVP_FilterSpinPaint", (0.070, 0.080, 0.095), 0.62, 0.35, rough_variation=0.14, noise_scale=34, bump_strength=0.12, bump_distance=0.005),
        "label": get("MVP_WarmMachineLabel", (0.34, 0.36, 0.35), 0.10, 0.47, rough_variation=0.09, noise_scale=30, bump_strength=0.08, bump_distance=0.004),
        "orange": get("MVP_OrangeSilicone", (0.315, 0.060, 0.014), 0.03, 0.40, rough_variation=0.08, noise_scale=28, bump_strength=0.10, bump_distance=0.006),
        "copper": get("MVP_CopperBronze", (0.175, 0.090, 0.040), 0.92, 0.29, rough_variation=0.11, noise_scale=26, bump_strength=0.11, bump_distance=0.005),
        "amber": get("MVP_AmberEmissive", (0.46, 0.12, 0.018), 0.05, 0.27, rough_variation=0, bump_strength=0, emission=(1.0, 0.27, 0.032), emission_strength=2.7),
        "cool": get("MVP_CoolWhiteLuminaire", (0.42, 0.62, 0.82), 0.05, 0.24, rough_variation=0, bump_strength=0, emission=(0.52, 0.76, 1.0), emission_strength=9.0),
        "amberpaint": get("MVP_AmberHazardPaint", (0.48, 0.175, 0.025), 0.12, 0.44, rough_variation=0.11, noise_scale=28, bump_strength=0.11, bump_distance=0.006),
        "floor": get("MVP_StageFloor", (0.021, 0.029, 0.040), 0.45, 0.275, rough_variation=0.14, noise_scale=3, bump_strength=0.18, bump_distance=0.026),
        "wall": get("MVP_StageWall", (0.036, 0.052, 0.075), 0.16, 0.45, rough_variation=0.10, noise_scale=4, bump_strength=0.10, bump_distance=0.02),
    }


def reset_scene(name):
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    bpy.context.scene.name = name
    bpy.context.scene.unit_settings.system = "METRIC"
    bpy.context.scene.unit_settings.scale_length = 1.0


def _sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _bounds(objects):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    for obj in objects:
        ev = obj.evaluated_get(dg)
        for corner in ev.bound_box:
            w = ev.matrix_world @ Vector(corner)
            for i in range(3):
                lo[i] = min(lo[i], float(w[i]))
                hi[i] = max(hi[i], float(w[i]))
    if not all(math.isfinite(x) for x in lo + hi):
        raise ValueError("non-finite object bounding box")
    return {"min": [round(x, 6) for x in lo], "max": [round(x, 6) for x in hi], "dimensions": [round(hi[i] - lo[i], 6) for i in range(3)]}


def _material_slots(objects):
    names = []
    for obj in objects:
        if obj.data and hasattr(obj.data, "materials"):
            for mat in obj.data.materials:
                if mat and mat.name not in names:
                    names.append(mat.name)
    return names


def write_module(out_dir, *, invocation, skill_id, skill_version, module_id, collection_name, objects, attachments, motion_binding, assumptions, builder_name, extra_provenance=None, extra_fields=None, worker_script=None):
    out_dir = Path(out_dir)
    blend_path = out_dir / "module.blend"
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), check_existing=False)
    bpy.context.view_layer.update()
    inv_raw = json.dumps(invocation, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    bbox = _bounds(objects)
    provenance = {
        "builder": builder_name, "worker_script": worker_script or "ai3d_dsh_mvp.parts",
        "stable_ai3d_blender_version": STABLE_VERSION,
        "stable_artifact": "releases/artifacts/ai3d_blender-0.2.0 (read-only import)",
        "invocation_sha256": hashlib.sha256(inv_raw).hexdigest(),
        "reference_sha256": invocation.get("constraints", {}).get("reference_sha256"),
        "runtime": "fresh Blender --background --factory-startup worker",
        "experimental_mvp": True,
    }
    if extra_provenance:
        provenance.update(extra_provenance)
    module = {
        "protocol": "ai3d.modular.skill/1.0",
        "status": "CANDIDATE",
        "module_id": module_id,
        "version": invocation["target"]["version"],
        "skill": {"id": skill_id, "version": skill_version, "maturity": "EXPERIMENTAL", "visual_status": "NOT_REVIEWED"},
        "invocation_id": invocation["invocation_id"],
        "run_id": invocation["run_id"],
        "geometry": {
            "blend": blend_path.name, "sha256": _sha_file(blend_path), "bytes": blend_path.stat().st_size,
            "collection": collection_name, "objects": [o.name for o in objects], "object_count": len(objects),
        },
        "origin": {"name": "R2_GLOBAL_DESIGN_FRAME", "axis": "main X", "centre_z_m_design": Z0, "units": "design_m_inferred_not_measured"},
        "transform": {"space": "assembly_design_world_coordinates", "translation": [0.0, 0.0, 0.0], "rotation_euler": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0]},
        "attachment_points": attachments,
        "parent_id": invocation.get("constraints", {}).get("parent_module_id"),
        "material_slots": _material_slots(objects),
        "motion_binding": motion_binding,
        "bounding_box": bbox,
        "qa_report": {"technical": "PENDING_COMPONENT_QA", "visual": {"status": "NOT_REVIEWED", "rubric": "ai3d.dsh_mvp.visual.engine_candidate.v1", "summary": "Experimental technical candidate only; no photo-level acceptance implied"}, "overall_gate": "NEEDS_REVIEW"},
        "assumptions_and_gaps": list(assumptions),
        "provenance": provenance,
    }
    if extra_fields:
        module.update(extra_fields)
    (out_dir / "module.json").write_text(json.dumps(module, ensure_ascii=False, indent=2), encoding="utf-8")
    return module


def prepare_paths():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    def arg(flag):
        if flag not in args:
            raise ValueError("missing worker arg " + flag)
        return args[args.index(flag) + 1]
    inv_path = Path(arg("--invocation"))
    out = Path(arg("--out"))
    inv = json.loads(inv_path.read_text(encoding="utf-8"))
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("immutable worker output dir already populated: " + str(out))
    out.mkdir(parents=True, exist_ok=True)
    return inv, out


def validate_invocation_base(inv, skill_id):
    if inv.get("protocol") != "ai3d.modular.skill/1.0":
        raise ValueError("unsupported invocation protocol")
    if inv.get("skill", {}).get("id") != skill_id:
        raise ValueError("skill mismatch: expected " + skill_id)
    if not inv.get("target", {}).get("module_id") or not inv.get("target", {}).get("version"):
        raise ValueError("target module_id/version required")


def report_done(out_dir, module, t0):
    msg = {"status": module["status"], "module_id": module["module_id"], "version": module["version"], "objects": module["geometry"]["object_count"], "bytes": module["geometry"]["bytes"], "seconds": round(time.perf_counter() - t0, 3), "visual_status": "NOT_REVIEWED"}
    print("AI3D_MVP_WORKER_DONE " + json.dumps(msg, ensure_ascii=False))
