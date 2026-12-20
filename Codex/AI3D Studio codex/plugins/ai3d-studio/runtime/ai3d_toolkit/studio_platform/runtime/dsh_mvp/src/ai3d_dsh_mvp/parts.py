"""Experimental DSH MVP part builders. Each runs only inside a fresh Blender worker."""
from __future__ import annotations
import json
import math
import sys
import time
from pathlib import Path

from . import worker_support as WS
from .geometry_rules import (
    DESIGN_Z0, HOUSING_ENVELOPE_RADIUS, REQUIRED_PIPE_CLEARANCE,
    offset_route_radially, pipe_clearance, radial_route, sample_catmull_rom,
)
from .worker_support import G, bpy, bmesh, Vector, Matrix, Z0, X0, palette, ROOT


def _common_assumptions():
    return [
        "Experimental DSH MVP procedural candidate; simplified from a single perspective reference sheet.",
        "All dimensions are design-relative guesses, not calibrated CAD; hidden internals are not modelled.",
        "Preliminary procedural PBR materials only; no photo-level surface or wear validation.",
        "Visual status is NOT_REVIEWED; technical worker completion is not visual acceptance.",
    ]


def _mesh_recalc(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def build_blade(inv, pal):
    src = ROOT / "packages" / "ai3d_skill_blade_modeling" / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    from ai3d_skill_blade_modeling.methods import BladeSpec, SectionRule, build_naca_section_loft
    sections = [
        (0.00, .066, .205, .085, 25.0), (.035, .079, .180, .090, 24.0), (.095, .095, .155, .095, 22.0),
        (.17, .113, .135, .096, 19.0), (.25, .131, .118, .094, 15.5), (.34, .147, .105, .090, 11.0),
        (.44, .158, .094, .087, 6.0), (.54, .164, .085, .083, 1.0), (.64, .168, .076, .078, -4.0),
        (.74, .169, .066, .071, -9.0), (.83, .165, .057, .064, -13.0), (.905, .151, .049, .055, -17.0),
        (.96, .127, .041, .047, -20.0), (1.00, .084, .033, .036, -22.0),
    ]
    rules = []
    for idx, (s, chord, tr, mc, tw) in enumerate(sections):
        r = 0.405 + (1.165 - 0.405) * s
        sweep = .16 * s * s - .20 * s ** 3
        rules.append(SectionRule(r=r, chord=chord, thickness_ratio=tr, camber_ratio=mc, twist_deg=tw, sweep=sweep, rake=0.0))
    col = G.collection("MVP_MOD_BLADE_MASTER")
    spec = BladeSpec("MVP_BLADE_MASTER", 0.0, 0.0, tuple(rules), chord_points=21, radial_subdivisions=0)
    obj, record = build_naca_section_loft(spec, pal["blade"], col)
    obj.name = "MVP_BLADE_MASTER"
    obj.location = (X0, 0.0, Z0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj["module_id"] = inv["target"]["module_id"]
    obj["mvp_role"] = "closed twisted master blade, nominal base angle 0"
    obj["mvp_section_count"] = len(sections)
    attachments = [
        {"id": "ROOT_CENTER", "kind": "blade_root_inferred", "world_design_m": [X0, 0.0, Z0 + 0.405], "radial_extent_m_design": [0.405, 1.165]},
        {"id": "TIP_PROFILE", "kind": "blade_tip", "world_design_m": [X0, 0.0, Z0 + 1.165], "clearance_note": "inside housing envelope, not measured"},
        {"id": "ROTATION_AXIS", "kind": "rotor_axis_hypothesis", "axis": [1.0, 0.0, 0.0], "pivot_world_m": [0.0, 0.0, Z0]},
    ]
    motion = {"role": "member_of_rotor_group", "mode": "RIGID_ROTATE", "group": "r2.front.rotor.motion_group", "axis": [1.0, 0.0, 0.0], "independent_dof": [], "state": "DESIGN_GEOMETRY_INFERRED_NOT_OPERATIONALLY_VALIDATED"}
    extra = {"design_record": record, "qa_evidence": {"nominal_blade_count": 30, "count_basis": "visible periodicity estimate 28-32; 30 nominal", "single_master": True}}
    return {"collection":"MVP_MOD_BLADE_MASTER","objects":[obj],"attachments":attachments,"motion":motion,"extra":extra,"builder":"mvp.blade_master.naca_loft_from_existing_experimental_methods"}


def build_rotor(inv, pal):
    col = G.collection("MVP_MOD_ROTOR_HUB_SPINNER")
    objs = []
    objs.append(G.lathe_solid("MVP_ROTOR_HubBody", [(-3.305,.385),(-3.295,.425),(-3.25,.442),(-3.20,.450),(-3.045,.450),(-2.995,.439),(-2.955,.405),(-2.90,.395),(-2.875,.36),(-2.875,.20),(-2.94,.20)], pal["hub"], col, segments=96, location=(0,0,Z0)))
    for i,(x,rr,w,mk) in enumerate([(-3.265,.449,.036,"steel"),(-3.225,.451,.018,"hub"),(-3.10,.450,.024,"steel"),(-2.985,.440,.052,"hub")]):
        ob = G.chamfer_ring(f"MVP_ROTOR_HubLand_{i}", x, w, rr-.027, rr+.006 if i in (0,2) else rr+.004, pal[mk], col, chamfer=.007, segments=96)
        ob.location=(0,0,Z0); objs.append(ob)
    for i in range(30):
        a = 2*math.pi*i/30
        seat = G.box(f"MVP_ROTOR_RootSeat_{i:02d}", (.135,.106,.074), (X0+.015,.454*math.cos(a),Z0+.454*math.sin(a)), pal["hub"], col, rotation=(a,0,0), bevel=.016, bevel_segments=1)
        objs.append(seat)
    objs.append(G.lathe_solid("MVP_ROTOR_SpinnerOgive", [(-4.33,.012),(-4.305,.032),(-4.24,.068),(-4.145,.112),(-4.02,.17),(-3.88,.242),(-3.74,.31),(-3.61,.365),(-3.50,.405),(-3.415,.430),(-3.35,.443),(-3.30,.437),(-3.28,.414)], pal["spinner"], col, segments=128, location=(0,0,Z0)))
    for i,(x,rr,minor) in enumerate([(-3.36,.440,.006),(-3.335,.444,.005),(-3.31,.442,.0045)]):
        ob = G.torus_x(f"MVP_ROTOR_SpinnerTurnLine_{i}", x, rr, minor, pal["hub"], col, segments=96, tube_segments=8, location=(0,0,Z0)); objs.append(ob)
    flange = G.lathe_solid("MVP_ROTOR_SpinnerBackingFlange", [(-3.302,.438),(-3.292,.452),(-3.255,.456),(-3.235,.445),(-3.235,.395),(-3.29,.395)], pal["steel"], col, segments=96, location=(0,0,Z0)); objs.append(flange)
    attachments = [
        {"id": "ROTOR_AXIS", "kind": "rotor_axis_hypothesis", "axis": [1,0,0], "pivot_world_m": [0,0,Z0]},
        {"id": "SPINNER_TIP", "kind": "nose_tip", "world_design_m": [-4.33,0,Z0]},
        {"id": "HUB_BLADE_SEAT_RING", "kind": "inferred_root_seat_annulus", "radius_m_design": 0.454, "nominal_positions": 30, "x_m_design": X0+.015},
        {"id": "HUB_REAR_SHAFT_INTERFACE", "kind": "unobserved_internal_interface", "world_design_m": [-2.875,0,Z0], "state": "NOT_MODELLED"},
    ]
    motion = {"role": "rotor_group_core_member", "mode": "RIGID_ROTATE", "group": "r2.front.rotor.motion_group", "axis": [1,0,0], "independent_dof": [], "state": "DESIGN_GEOMETRY_INFERRED_NOT_OPERATIONALLY_VALIDATED"}
    extra = {"qa_evidence": {"root_seat_count": 30, "spinner_profile_points": 13, "hub_profile_points": 11}}
    return {"collection":"MVP_MOD_ROTOR_HUB_SPINNER","objects":objs,"attachments":attachments,"motion":motion,"extra":extra,"builder":"mvp.rotor_hub_spinner.forged_hub_ogive_lathes"}


def build_housing(inv, pal):
    col = G.collection("MVP_MOD_HOUSING_CORE")
    objs = []
    objs.append(G.lathe_solid("MVP_HOUSING_CasingCore", [(-3.08,1.01),(-3.05,1.12),(-2.92,1.19),(-2.72,1.19),(-2.65,1.12),(-2.52,1.12),(-2.46,1.20),(-1.92,1.20),(-1.83,1.12),(-1.45,1.12),(-1.34,1.17),(-.72,1.17),(-.62,1.09),(-.08,1.07),(.12,1.16),(.74,1.16),(.84,1.07),(1.48,1.07),(1.62,1.15),(2.17,1.18),(2.28,1.28),(3.48,1.38),(3.60,1.34),(3.62,1.28)], pal["cast"], col, segments=112, location=(0,0,Z0)))
    objs.append(G.revolve_closed("MVP_HOUSING_FrontOuterRing", [(-3.56,1.13),(-3.56,1.39),(-3.50,1.46),(-3.33,1.47),(-3.22,1.43),(-3.16,1.32),(-3.18,1.14),(-3.28,1.10),(-3.46,1.10)], pal["paint"], col, segments=128, location=(0,0,Z0)))
    bands = [(-3.30,.085,1.385,1.485,"steel",.018),(-2.95,.105,1.12,1.235,"paint",.025),(-2.50,.11,1.10,1.235,"dark",.024),(-1.85,.12,1.10,1.225,"paint",.022),(-.70,.12,1.09,1.225,"paint",.025),(.12,.095,1.08,1.205,"dark",.022),(1.52,.105,1.07,1.20,"paint",.022),(2.29,.14,1.20,1.37,"dark",.03),(3.30,.085,1.31,1.43,"steel",.018)]
    for j,(x,w,ri,ro,mk,ch) in enumerate(bands):
        ob=G.chamfer_ring(f"MVP_HOUSING_CaseBand_{j:02d}",x,w,ri,ro,pal[mk],col,chamfer=ch,segments=112); ob.location=(0,0,Z0); objs.append(ob)
    objs.append(G.lathe_solid("MVP_HOUSING_FanBackTunnel", [(-3.15,1.13),(-3.12,1.16),(-2.98,1.16),(-2.92,1.12),(-2.92,.20),(-3.0,.20)], pal["dark"], col, segments=96, location=(0,0,Z0)))
    objs.append(G.lathe_solid("MVP_HOUSING_RearDrum", [(2.30,1.28),(2.43,1.37),(3.47,1.42),(3.59,1.35),(3.61,1.24),(3.58,.96),(3.52,.72),(3.45,.56),(3.36,.50),(3.33,.42)], pal["dark"], col, segments=112, location=(0,0,Z0)))
    rim=G.chamfer_ring("MVP_HOUSING_RearMachinedRim",3.49,.13,1.31,1.455,pal["steel"],col,chamfer=.028,segments=112); rim.location=(0,0,Z0); objs.append(rim)
    objs.append(G.lathe_solid("MVP_HOUSING_RearCenterPlug", [(3.35,.16),(3.48,.26),(3.63,.35),(3.66,.28),(3.62,.17),(3.55,.10)], pal["steel"], col, segments=72, location=(0,0,Z0)))
    for i in range(12):
        a=2*math.pi*i/12
        lamp=G.box(f"MVP_HOUSING_InletLamp_{i:02d}",(.075,.085,.255),(-3.548,1.414*math.cos(a),Z0+1.414*math.sin(a)),pal["amber"],col,rotation=(a,0,0),bevel=.023,bevel_segments=2)
        objs.append(lamp)
    attachments = [
        {"id": "ROTOR_COAXIAL_BORE", "kind": "housing_inner_opening", "axis": [1,0,0], "pivot_world_m": [0,0,Z0], "nominal_inner_radius_m_design": 1.19},
        {"id": "HOUSING_OUTER_ENVELOPE", "kind": "clearance_envelope", "axis": [1,0,0], "pivot_world_m": [0,0,Z0], "max_outer_radius_m_design": HOUSING_ENVELOPE_RADIUS, "x_range_m_design": [-3.58,3.66]},
        {"id": "SUPPORT_CRADLE_ZONES", "kind": "inferred_support_contact_regions", "x_stations_m_design": [-2.2,0.55]},
    ]
    motion = {"role": "fixed_structure", "mode": "FIXED", "independent_dof": [], "state": "DESIGN_INTENT_FIXED_HOUSING"}
    extra = {"qa_evidence": {"outer_envelope_radius_m_design": HOUSING_ENVELOPE_RADIUS, "envelope_x_range_m_design": [-3.58,3.66], "fixed_ring_band_count": len(bands), "emissive_inlet_lamps": 12}}
    return {"collection":"MVP_MOD_HOUSING_CORE","objects":objs,"attachments":attachments,"motion":motion,"extra":extra,"builder":"mvp.housing_core.revolved_fixed_case_and_rear_drum"}


def _tube_mesh(name, points, radius, material, col, sides=14):
    pts = [Vector(p) for p in points]
    verts, faces = [], []
    for i,p in enumerate(pts):
        if i == 0: tangent = pts[1]-pts[0]
        elif i == len(pts)-1: tangent = pts[-1]-pts[-2]
        else: tangent = pts[i+1]-pts[i-1]
        tangent.normalize()
        ref = Vector((0,0,1))
        if abs(tangent.dot(ref)) > 0.92:
            ref = Vector((0,1,0))
        n1 = tangent.cross(ref).normalized()
        n2 = tangent.cross(n1).normalized()
        for k in range(sides):
            ang = 2*math.pi*k/sides
            verts.append(tuple(p + radius*(math.cos(ang)*n1 + math.sin(ang)*n2)))
    for i in range(len(pts)-1):
        for k in range(sides):
            a=i*sides+k; b=i*sides+(k+1)%sides; c=(i+1)*sides+(k+1)%sides; d=(i+1)*sides+k
            faces.append((a,b,c,d))
    faces.append(tuple(reversed(range(sides))))
    faces.append(tuple((len(pts)-1)*sides+k for k in range(sides)))
    obj = G.mesh_object(name, verts, faces, material, col, smooth=True)
    _mesh_recalc(obj)
    return obj


def build_piping(inv, pal):
    col = G.collection("MVP_MOD_EXTERNAL_PIPING")
    params = inv["inputs"]["params"]
    offset = float(params.get("clearance_offset_m", 0.0))
    if not 0.0 <= offset <= 0.5:
        raise ValueError("clearance_offset_m outside bounded range 0..0.5")
    route_profile = params.get("route_profile", "compact_nominal")
    feed_x = [-2.92,-2.60,-2.10,-1.45,-.70,.10,.62]
    feed_r = [1.40,1.38,1.40,1.44,1.51,1.60,1.68]
    feed_a = [18,23,29,35,40,45,49]
    feed_ctrl = radial_route(feed_x, feed_r, feed_a)
    if offset > 0:
        feed_ctrl = offset_route_radially(feed_ctrl, offset)
    feed_pts = sample_catmull_rom(feed_ctrl, 8)
    ret_ctrl = radial_route([-2.70,-2.45,-1.95,-1.35,-.65,.05], [1.66,1.63,1.64,1.68,1.75,1.83], [56,52,48,44,40,36])
    ret_pts = sample_catmull_rom(ret_ctrl, 8)
    man_ctrl = radial_route([-2.55,-2.15,-1.55,-.85,-.10,.55], [1.66,1.64,1.66,1.69,1.76,1.82], [9,13,18,24,29,32])
    man_pts = sample_catmull_rom(man_ctrl, 8)
    specs = [
        ("MVP_PIPE_FeedBraided", feed_pts, 0.060, pal["rubber"], True, feed_ctrl),
        ("MVP_PIPE_ReturnOrange", ret_pts, 0.050, pal["orange"], True, ret_ctrl),
        ("MVP_PIPE_ManifoldCopper", man_pts, 0.038, pal["copper"], True, man_ctrl),
    ]
    objs=[]; routes=[]
    for name, pts, radius, mat, monitored, ctrl in specs:
        obj=_tube_mesh(name, pts, radius, mat, col, sides=16)
        obj["mvp_route_name"] = name
        objs.append(obj)
        routes.append({"object":name,"tube_radius_m_design":radius,"clearance_monitored":monitored,"control_points":[[round(c,6) for c in p] for p in ctrl],"centerline":[[round(c,6) for c in p] for p in pts]})
    evidence = {"route_profile":route_profile,"clearance_offset_applied_m":offset,"required_clearance_m":REQUIRED_PIPE_CLEARANCE,"housing_envelope_radius_m_design":HOUSING_ENVELOPE_RADIUS,"routes":routes,"repair_feedback_applied":bool(inv.get("inputs",{}).get("params",{}).get("repair_feedback"))}
    attachments = [
        {"id": "FEED_ROUTE_START", "kind": "external_hose_end_inferred_port", "world_design_m": list(feed_pts[0])},
        {"id": "FEED_ROUTE_END", "kind": "external_hose_end_inferred_port", "world_design_m": list(feed_pts[-1])},
        {"id": "RETURN_ORANGE_ROUTE_START", "kind": "inferred_port", "world_design_m": list(ret_pts[0])},
        {"id": "MANIFOLD_ROUTE_START", "kind": "inferred_port", "world_design_m": list(man_pts[0])},
    ]
    motion = {"role": "fixed_external_harness", "mode": "FIXED", "elastic_flex_verified": False, "independent_dof": [], "state": "DESIGN_INTENT_FIXED_NOT_FLEX_SIMULATED"}
    return {"collection":"MVP_MOD_EXTERNAL_PIPING","objects":objs,"attachments":attachments,"motion":motion,"extra":{"qa_evidence":evidence},"builder":"mvp.piping.sampled_closed_mesh_tubes_with_clearance_rule","qa_evidence":evidence}


def build_support(inv, pal):
    col=G.collection("MVP_MOD_SUPPORT_SKID")
    objs=[]
    objs.append(G.box("MVP_SUPPORT_SkidBase",(7.0,1.95,.20),(-.05,0,.10),pal["paint"],col,bevel=.05,bevel_segments=3))
    for i,y in enumerate((-.86,.86)):
        objs.append(G.box(f"MVP_SUPPORT_SkidRail_{i}",(7.12,.14,.13),(-.05,y,.245),pal["cast"],col,bevel=.025,bevel_segments=2))
    for i,x in enumerate((-2.85,-1.35,.45,1.95,2.98)):
        objs.append(G.box(f"MVP_SUPPORT_CrossFoot_{i}",(.27,2.04,.10),(x,0,.045),pal["dark"],col,bevel=.025,bevel_segments=2))
    for i,(x,y) in enumerate([(-2.20,-.90),(-2.20,.90),(.55,-.90),(.55,.90)]):
        objs.append(G.box(f"MVP_SUPPORT_Pedestal_{i}",(.46,.25,.78),(x,y,.59),pal["paint"],col,bevel=.05,bevel_segments=3))
        objs.append(G.box(f"MVP_SUPPORT_PedestalFoot_{i}",(.67,.43,.10),(x,y,.23),pal["dark"],col,bevel=.03,bevel_segments=2))
        sign=1 if y>0 else -1
        objs.append(G.box(f"MVP_SUPPORT_PedestalCap_{i}",(.36,.36,.11),(x,y-sign*.055,.995),pal["cast"],col,rotation=(sign*.18,0,0),bevel=.04,bevel_segments=2))
    for i,x in enumerate((-2.73,-2.57,-2.41,-2.25,-2.09)):
        objs.append(G.box(f"MVP_SUPPORT_HazardStripe_{i}",(.078,.025,.105),(x,-.978,.235),pal["amberpaint"],col,rotation=(0,-.35,0),bevel=.010,bevel_segments=1))
    attachments=[{"id":"GROUND_PLANE","kind":"support_base", "plane_z_m_design":0.0},{"id":"ENGINE_CRADLE","kind":"support_zones","x_stations_m_design":[-2.20,.55],"note":"visual cradle placement, no structural certification"}]
    motion={"role":"fixed_support_structure","mode":"FIXED","independent_dof":[],"state":"DESIGN_INTENT_FIXED"}
    return {"collection":"MVP_MOD_SUPPORT_SKID","objects":objs,"attachments":attachments,"motion":motion,"extra":{"qa_evidence":{"pedestals":4,"base_length_m_design":7.0}},"builder":"mvp.support_skid.fabricated_beveled_boxes"}


BUILDERS = {
    "mvp.blade_master": build_blade,
    "mvp.rotor_hub_spinner": build_rotor,
    "mvp.housing_core": build_housing,
    "mvp.piping": build_piping,
    "mvp.support_skid": build_support,
}
SKILL_VERSIONS = {k: "0.1.0" for k in BUILDERS}


def run(skill_id):
    if skill_id not in BUILDERS:
        raise ValueError("unknown MVP modeling worker skill: " + str(skill_id))
    t0=time.perf_counter()
    inv,out=WS.prepare_paths()
    WS.validate_invocation_base(inv,skill_id)
    WS.reset_scene("MVP_WORKER_" + skill_id.replace(".","_"))
    pal=palette()
    built=BUILDERS[skill_id](inv,pal)
    extra=dict(built.get("extra") or {})
    if "qa_evidence" in built:
        extra["qa_evidence"] = built["qa_evidence"]
    module=WS.write_module(
        out, invocation=inv, skill_id=skill_id, skill_version=SKILL_VERSIONS[skill_id], module_id=inv["target"]["module_id"],
        collection_name=built["collection"], objects=built["objects"], attachments=built["attachments"], motion_binding=built["motion"],
        assumptions=_common_assumptions()+list(inv.get("constraints",{}).get("extra_assumptions",[])), builder_name=built["builder"], extra_fields=extra,
        worker_script="workers/" + skill_id.split(".")[-1] + ".py",
    )
    WS.report_done(out,module,t0)
