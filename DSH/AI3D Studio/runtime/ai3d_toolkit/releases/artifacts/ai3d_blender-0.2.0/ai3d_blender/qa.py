"""Read-only QA helpers for the P2 pilot."""
from __future__ import annotations
import bmesh
import bpy


def scene_metrics(object_names=None):
    names = set(object_names) if object_names is not None else None
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    result = {"objects": 0, "mesh_objects": 0, "curve_objects": 0, "evaluated_polygons": 0, "evaluated_vertices": 0,
              "materials_used": [], "unassigned_meshes": [], "suffix_like_duplicates": [], "non_manifold_mesh_checks": {}}
    for obj in bpy.context.scene.objects:
        if names is not None and obj.name not in names:
            continue
        if names is None and obj.name.startswith("STAGE_"):
            continue
        result["objects"] += 1
        if obj.type == "MESH":
            result["mesh_objects"] += 1
            ev = obj.evaluated_get(dg)
            me = ev.to_mesh()
            try:
                result["evaluated_polygons"] += len(me.polygons)
                result["evaluated_vertices"] += len(me.vertices)
            finally:
                ev.to_mesh_clear()
            mats = [m.name for m in obj.data.materials if m]
            if not mats:
                result["unassigned_meshes"].append(obj.name)
            result["materials_used"] = sorted(set(result["materials_used"]) | set(mats))
            if obj.name.rsplit(".", 1)[-1].isdigit() and not obj.name.startswith("FanBlade_") and not obj.name.startswith("Bolt_"):
                result["suffix_like_duplicates"].append(obj.name)
        elif obj.type == "CURVE":
            result["curve_objects"] += 1
    return result


def manifold_check(mesh_objects):
    report = {}
    for obj in mesh_objects:
        bm = bmesh.new()
        try:
            bm.from_mesh(obj.data)
            bad = sum(1 for e in bm.edges if not e.is_manifold)
            report[obj.name] = {"vertices": len(bm.verts), "faces": len(bm.faces), "non_manifold_edges": bad}
        finally:
            bm.free()
    return report
