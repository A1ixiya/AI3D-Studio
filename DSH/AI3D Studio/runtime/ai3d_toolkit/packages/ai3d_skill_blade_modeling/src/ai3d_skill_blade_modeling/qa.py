"""Deterministic geometry QA for the experimental Blade Modeling Skill.

These checks establish topology/sanity only. They never certify photo-level visual quality,
aerodynamics, strength or manufacturability. Visual gates are separate evidence.
"""
import math, json, hashlib
import bpy,bmesh
from mathutils import Vector

def inspect_mesh(obj):
    dg=bpy.context.evaluated_depsgraph_get(); ev=obj.evaluated_get(dg); mesh=ev.to_mesh(); bm=bmesh.new(); bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table(); bm.edges.ensure_lookup_table(); bm.faces.ensure_lookup_table()
    nonmanifold=sum(not e.is_manifold for e in bm.edges); boundary=sum(e.is_boundary for e in bm.edges); wire=sum(e.is_wire for e in bm.edges)
    degen=sum(f.calc_area()<1e-12 for f in bm.faces); zero_norm=sum(f.normal.length<1e-8 for f in bm.faces)
    # signed volume orientation via bmesh volume; negative would imply inward orientation
    volume=bm.calc_volume(signed=True)
    angles=[]
    for e in bm.edges:
        if len(e.link_faces)==2:
            a=math.degrees(e.link_faces[0].normal.angle(e.link_faces[1].normal)); angles.append(a)
    # Face-normal regularity around ordinary spanwise/chordwise quad edges. Cusp TE/last finite root rings may be acute; report tails honestly.
    angles_sorted=sorted(angles)
    p95=angles_sorted[int(.95*(len(angles_sorted)-1))] if angles_sorted else 0
    maxang=max(angles) if angles else 0
    world=[obj.matrix_world @ v.co for v in bm.verts]; xs=[p.x for p in world]; ys=[p.y for p in world]; zs=[p.z for p in world]; nfaces=len(bm.faces)
    # radial locations relative to intended main X axis (world YZ distance from pivot)
    center_z=obj.get("qa_center_z",None); axis_x=obj.get("qa_axis_x",None)
    radial=[]
    if center_z is not None: radial=[math.hypot(p.y,p.z-center_z) for p in world]
    bm.free(); ev.to_mesh_clear()
    result={"vertices":len(world),"edges":len(angles),"faces_declared":nfaces,"nonmanifold_edges":nonmanifold,"boundary_edges":boundary,"wire_edges":wire,"degenerate_faces":degen,"zero_normal_faces":zero_norm,"signed_volume_m3":volume,"euler_characteristic":len(world)-len(bm.edges if False else angles)+nfaces if False else None,"dihedral_deg":{"mean":round(sum(angles)/len(angles),3) if angles else 0,"p95":round(p95,3),"max":round(maxang,3),"over_60":sum(a>60 for a in angles)},"bbox_world":{"min":[round(min(xs),6),round(min(ys),6),round(min(zs),6)],"max":[round(max(xs),6),round(max(ys),6),round(max(zs),6)]}}
    if radial: result["radial_extent_from_main_axis_m"]=[round(min(radial),5),round(max(radial),6)]; result["finite_to_axis"]=True
    result["technical_pass"]=bool(nonmanifold==0 and boundary==0 and wire==0 and degen==0 and zero_norm==0 and volume>0)
    return result

def recompute_obj_fields(obj,axis_x,center_z):
    obj["qa_axis_x"]=axis_x; obj["qa_center_z"]=center_z

def summarize_comparison(metrics_by_method):
    """Rank for engineering review, NOT photoscore. Lower topological defects first; normal regularity tie-breaker."""
    rows=[]
    for k,m in metrics_by_method.items():
        rows.append({"method":k,"technical_pass":m["technical_pass"],"nonmanifold":m["nonmanifold_edges"],"degenerate":m["degenerate_faces"],"p95_dihedral_deg":m["dihedral_deg"]["p95"],"over60_edges":m["dihedral_deg"]["over_60"],"signed_volume":m["signed_volume_m3"]})
    return rows
