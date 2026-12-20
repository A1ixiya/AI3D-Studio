"""Technical QA worker. Runs inside fresh headless Blender against one module or assembly copy."""
from pathlib import Path
import argparse
import json
import math
import sys
import time
import bpy
import bmesh


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(args)
    out = Path(a.out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("immutable QA output dir already populated: " + str(out))
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
    blend = Path(a.manifest).parent / manifest["geometry"]["blend"]
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    rows = []
    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        if obj.type not in ("MESH", "CURVE", "SURFACE"):
            continue
        dg = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(dg)
        mesh = ev.to_mesh()
        if mesh is None or len(mesh.vertices) == 0:
            rows.append({"name": obj.name, "type": obj.type, "closed_mesh_pass": False, "error": "no evaluated geometry"})
            try: ev.to_mesh_clear()
            except Exception: pass
            continue
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        nonmanifold = sum(1 for e in bm.edges if not e.is_manifold)
        boundary = sum(1 for e in bm.edges if e.is_boundary)
        wire = sum(1 for e in bm.edges if e.is_wire)
        degenerate = sum(1 for f in bm.faces if f.calc_area() < 1e-12)
        zero_normal = sum(1 for f in bm.faces if f.normal.length < 1e-8)
        volume = bm.calc_volume(signed=True) if len(bm.faces) else 0.0
        world = [obj.matrix_world @ v.co for v in bm.verts]
        finite = all(math.isfinite(c) for p in world for c in p)
        has_material = len(obj.data.materials) > 0 if hasattr(obj.data, "materials") else False
        passed = bool(nonmanifold == 0 and boundary == 0 and wire == 0 and degenerate == 0 and zero_normal == 0 and volume > 0 and finite and has_material and len(bm.faces) > 0)
        row = {"name": obj.name, "type": obj.type, "vertices": len(world), "edges": len(bm.edges), "faces": len(bm.faces), "nonmanifold_edges": nonmanifold, "boundary_edges": boundary, "wire_edges": wire, "degenerate_faces": degenerate, "zero_normal_faces": zero_normal, "signed_volume_m3": round(volume, 10), "finite_vertices": finite, "has_material": has_material, "closed_mesh_pass": passed}
        if world:
            row["bbox_world"] = {"min": [round(min(p[i] for p in world), 6) for i in range(3)], "max": [round(max(p[i] for p in world), 6) for i in range(3)]}
        rows.append(row)
        bm.free()
        try: ev.to_mesh_clear()
        except Exception: pass
    failed = [r for r in rows if not r.get("closed_mesh_pass")]
    aggregate = {
        "objects_checked": len(rows), "objects_passed_closed_mesh": len(rows) - len(failed), "failed_objects": [r["name"] for r in failed],
        "total_vertices": sum(r.get("vertices", 0) for r in rows), "total_edges": sum(r.get("edges", 0) for r in rows), "total_faces": sum(r.get("faces", 0) for r in rows),
        "total_nonmanifold_edges": sum(r.get("nonmanifold_edges", 0) for r in rows), "total_boundary_edges": sum(r.get("boundary_edges", 0) for r in rows),
        "total_degenerate_faces": sum(r.get("degenerate_faces", 0) for r in rows), "all_materials_assigned": all(r.get("has_material", False) for r in rows),
    }
    result = {"schema_version": "ai3d.dsh_mvp.qa_raw.v1", "created_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(), "blender_version": bpy.app.version_string, "input": str(blend), "input_sha256": manifest.get("geometry", {}).get("sha256"), "aggregate": aggregate, "objects": rows, "technical_pass": bool(rows and not failed), "scope": "deterministic evaluated mesh topology/material-presence QA only; not visual or photo-level acceptance"}
    (out / "qa_raw.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("AI3D_MVP_QA_DONE " + json.dumps({"technical_pass": result["technical_pass"], "objects_checked": len(rows), "failed": aggregate["failed_objects"]}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
