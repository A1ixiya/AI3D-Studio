"""DSH MVP v0.2 visual-enhancement builders.

The v0.1 builders remain in parts.py for provenance. These workers deepen silhouette,
mechanical density and material separation while keeping bounded procedural Blender.
They still make an experimental technical candidate, not a photogrammetric copy.
"""
from __future__ import annotations
import json
import math
import time

from . import parts as V1
from . import worker_support as WS
from .worker_support import G, bpy, bmesh, Vector, Matrix, Z0, X0, palette, ROOT
from .geometry_rules import (
    HOUSING_ENVELOPE_RADIUS, REQUIRED_PIPE_CLEARANCE,
    offset_route_radially, pipe_clearance, radial_route, sample_catmull_rom,
)

_tube_mesh = V1._tube_mesh


def _assumptions_v2():
    return [
        "DSH-local AI3D Studio MVP v0.2 EXPERIMENTAL procedural candidate; second visual-density pass against the same supplied sheet.",
        "Reference-inspired silhouette, layered housing, visible harness, filters, auxiliary vessel and skid are simplified design reconstructions; all dimensions remain inferred.",
        "Occluded internals, exact alloy grades, port identities, load paths and manufacturing tolerances are not established.",
        "Procedural PBR micro-variation and beveled primitives do not equal photoreal castings, scanned surfaces, photogrammetry or production CAD.",
        "Visual status is NOT_REVIEWED until an explicit reviewer records a result; technical mesh checks are not photo-level acceptance.",
    ]


def build_blade_v2(inv, pal):
    out = V1.build_blade(inv, pal)
    actions = list((inv.get("inputs", {}).get("params", {}).get("visual_rework") or {}).get("actions", []))
    if "blade_presence_pass_v1" in actions:
        obj = out["objects"][0]
        mat = obj.data.materials[0]
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = (.098, .112, .135, 1.0)
        bsdf.inputs["Metallic"].default_value = .42
        out["builder"] = "mvp.blade_master.v0_3_visual_rework_blade_presence"
        out["extra"]["qa_evidence"]["visual_rework_actions"] = actions
        out["extra"]["qa_evidence"]["rework_note"] = "Visual reviewer requested readable mid-gray forged fan faces; same 14 closed loft sections, only neutral forged material response lifted."
    else:
        out["builder"] = "mvp.blade_master.v0_2_tuned_naca_loft_material"
        out["extra"]["qa_evidence"]["iteration"] = "v0.2 material tuning for darker forged response; 14 radial sections unchanged"
    return out


def build_rotor_v2(inv, pal):
    out = V1.build_rotor(inv, pal)
    actions = list((inv.get("inputs", {}).get("params", {}).get("visual_rework") or {}).get("actions", []))
    if "spinner_presence_pass_v1" in actions:
        mat = pal["spinner"]
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = (.285, .300, .325, 1.0)
        bsdf.inputs["Metallic"].default_value = .90
        out["builder"] = "mvp.rotor_hub_spinner.v0_3_visual_rework_spinner_presence"
        out["extra"]["qa_evidence"]["visual_rework_actions"] = actions
        out["extra"]["qa_evidence"]["rework_note"] = "Visual reviewer requested readable satin forged midtone on pointed spinner; hub remains darker."
    else:
        out["builder"] = "mvp.rotor_hub_spinner.v0_2_tuned_forged_finish"
        out["extra"]["qa_evidence"]["iteration"] = "v0.2 tuned dark hub/satin spinner material separation"
    return out


def build_housing_v2(inv, pal):
    """Front layered inlet/casing, rear drum, cast gearbox, fasteners and top reservoir."""
    col = G.collection("MVP_MOD_HOUSING_CORE")
    objs = []

    def put(ob):
        ob["ai3d_skill_module"] = inv["target"]["module_id"]
        objs.append(ob)
        return ob

    # Main pressure/casing silhouette: stepped cast core and rear tapered drum.
    put(G.lathe_solid("MVP_HOUSING_CasingCore", [(-3.08,1.01),(-3.05,1.12),(-2.92,1.19),(-2.72,1.19),(-2.65,1.12),(-2.52,1.12),(-2.46,1.20),(-1.92,1.20),(-1.83,1.12),(-1.45,1.12),(-1.34,1.17),(-.72,1.17),(-.62,1.09),(-.08,1.07),(.12,1.16),(.74,1.16),(.84,1.07),(1.48,1.07),(1.62,1.15),(2.17,1.18),(2.28,1.28),(3.48,1.38),(3.60,1.34),(3.62,1.28)], pal["cast"], col, segments=128, location=(0,0,Z0)))
    put(G.revolve_closed("MVP_HOUSING_FrontOuterRing", [(-3.56,1.13),(-3.56,1.39),(-3.50,1.46),(-3.33,1.47),(-3.22,1.43),(-3.16,1.32),(-3.18,1.14),(-3.28,1.10),(-3.46,1.10)], pal["paint"], col, segments=144, location=(0,0,Z0)))
    bands = [(-3.50,.105,1.34,1.485,"dark",.026),(-3.30,.085,1.385,1.485,"steel",.018),(-2.95,.105,1.12,1.235,"paint",.025),(-2.50,.11,1.10,1.235,"dark",.024),(-1.85,.12,1.10,1.225,"paint",.022),(-.70,.12,1.09,1.225,"paint",.025),(.12,.095,1.08,1.205,"dark",.022),(1.52,.105,1.07,1.20,"paint",.022),(2.29,.14,1.20,1.37,"dark",.03),(2.82,.105,1.28,1.405,"paint",.022),(3.30,.085,1.31,1.43,"steel",.018),(3.51,.095,1.31,1.44,"dark",.022)]
    for j, (x,w,ri,ro,mk,ch) in enumerate(bands):
        ob = G.chamfer_ring(f"MVP_HOUSING_CaseBand_{j:02d}", x, w, ri, ro, pal[mk], col, chamfer=ch, segments=128)
        ob.location = (0,0,Z0); put(ob)
    put(G.lathe_solid("MVP_HOUSING_FanBackTunnel", [(-3.15,1.13),(-3.12,1.16),(-2.98,1.16),(-2.92,1.12),(-2.92,.20),(-3.0,.20)], pal["dark"], col, segments=112, location=(0,0,Z0)))
    put(G.lathe_solid("MVP_HOUSING_RearDrum", [(2.30,1.28),(2.43,1.37),(3.47,1.42),(3.59,1.35),(3.61,1.24),(3.58,.96),(3.52,.72),(3.45,.56),(3.36,.50),(3.33,.42)], pal["dark"], col, segments=128, location=(0,0,Z0)))
    rim = G.chamfer_ring("MVP_HOUSING_RearMachinedRim", 3.49, .13, 1.31, 1.455, pal["steel"], col, chamfer=.028, segments=128)
    rim.location=(0,0,Z0); put(rim)
    for k,(x,r,minor,mk) in enumerate([(2.70,1.40,.024,"steel"),(3.19,1.425,.025,"gunmetal"),(3.55,1.40,.024,"steel"),(3.58,.82,.019,"gunmetal"),(3.47,.64,.018,"steel")]):
        put(G.torus_x(f"MVP_HOUSING_RearMachinedBead_{k}", x, r, minor, pal[mk], col, segments=112, tube_segments=10, location=(0,0,Z0)))
    put(G.lathe_solid("MVP_HOUSING_RearCenterPlug", [(3.35,.16),(3.48,.26),(3.63,.35),(3.66,.28),(3.62,.17),(3.55,.10)], pal["steel"], col, segments=80, location=(0,0,Z0)))

    # Warm inlet practical lights and the ring's front-facing fastener circle.
    for i in range(12):
        a=2*math.pi*i/12
        put(G.box(f"MVP_HOUSING_InletLamp_{i:02d}",(.070,.082,.245),(-3.548,1.414*math.cos(a),Z0+1.414*math.sin(a)),pal["amber"],col,rotation=(a,0,0),bevel=.023,bevel_segments=2))
    bolt = G.bolt_template("MVP_HOUSING_FrontBolt_000", .043, .042, pal["gunmetal"], col)
    for i in range(24):
        a=2*math.pi*i/24
        p=(-3.566,1.305*math.cos(a),Z0+1.305*math.sin(a)); rot=(0,-math.pi/2,0)
        if i==0:
            o=bolt; o.location=p; o.rotation_euler=rot
        else:
            o=G.linked_copy(bolt, f"MVP_HOUSING_FrontBolt_{i:02d}", p, rot, col)
        put(o)

    # Cast transfer gearbox with separate raised cover, warm technical label, recessed "ink" ribs and fasteners.
    put(G.box("MVP_HOUSING_GearboxMain",(1.38,.62,1.02),(.30,-.90,Z0-.02),pal["paint"],col,bevel=.13,bevel_segments=3))
    put(G.box("MVP_HOUSING_GearboxCover",(.90,.095,.67),(.33,-1.235,Z0-.02),pal["cast"],col,bevel=.075,bevel_segments=3))
    put(G.box("MVP_HOUSING_GearboxPlaque",(.48,.035,.19),(.34,-1.293,Z0+.12),pal["label"],col,bevel=.025,bevel_segments=2))
    for i in range(3):
        put(G.box(f"MVP_HOUSING_GearboxPlaqueInk_{i}",(.34-i*.07,.013,.025),(.34,-1.317,Z0+.15-i*.05),pal["dark"],col,bevel=.006,bevel_segments=1))
    for i,(x,z) in enumerate([(-.06,.28),(.68,.28),(.68,-.30),(-.06,-.30)]):
        put(G.lathe_solid(f"MVP_HOUSING_GearboxBolt_{i}",[(0,.035),(.012,.043),(.038,.043),(.052,.027)],pal["steel"],col,segments=6,location=(x,-1.291,Z0+z),rotation=(0,0,-math.pi/2),smooth=False))

    # Top auxiliary reservoir / longitudinal pod breaks the cylindrical skyline as in the reference.
    put(G.lathe_solid("MVP_HOUSING_TopReservoir",[(-1.15,.10),(-1.12,.18),(-1.02,.22),(-.74,.225),(-.69,.20),(-.60,.20),(-.54,.24),(-.21,.24),(-.16,.20),(-.07,.20),(-.01,.23),(.28,.23),(.34,.19),(.46,.14)],pal["cast"],col,segments=88,location=(0,.03,Z0+1.13)))
    for i,x in enumerate([-1.04,-.56,-.10,.31]):
        put(G.torus_x(f"MVP_HOUSING_TopReservoirBand_{i}",x,.228 if i!=3 else .244,.013,pal["steel"],col,segments=64,tube_segments=8,location=(0,.03,Z0+1.13)))
    for i,x in enumerate([-.88,-.31,.16]):
        put(G.box(f"MVP_HOUSING_TopReservoirClamp_{i}",(.095,.085,.055),(x,.225,Z0+1.08),pal["dark"],col,bevel=.016,bevel_segments=2))

    actions = list((inv.get("inputs", {}).get("params", {}).get("visual_rework") or {}).get("actions", []))
    rework_detail = None
    if "cast_detail_pass_v1" in actions:
        # Visual-review return: break the camera-facing cast barrel into raised cast ribs and bolted service panels.
        rib_specs = [
            ("FrontUpperLong", -1.24, 1.72, 13.0, 1.184, .120, .078, "gunmetal"),
            ("MidUpperLong", -.34, 1.88, 28.5, 1.170, .112, .072, "cast"),
            ("RearDrumLong", 2.74, 1.12, 22.0, 1.392, .118, .072, "gunmetal"),
        ]
        for nm,xc,length,deg,r,w,thick,mk in rib_specs:
            a=math.radians(deg)
            put(G.box(f"MVP_HOUSING_Rework_Stiffener_{nm}",(length,w,thick),(xc,-r*math.sin(a),Z0+r*math.cos(a)),pal[mk],col,rotation=(a,0,0),bevel=.026,bevel_segments=2))
            # Paired dark recessed-looking witness bars add scale rhythm without changing the underlying casing mesh.
            for k,dx in enumerate((-length*.29,length*.27)):
                r2=r+thick*.53
                put(G.box(f"MVP_HOUSING_Rework_StiffenerSlot_{nm}_{k}",(.25,.044,.018),(xc+dx,-r2*math.sin(a),Z0+r2*math.cos(a)),pal["dark"],col,rotation=(a,0,0),bevel=.012,bevel_segments=1))
        # Large rectangular rear-side service cover with stepped lid and corner fasteners.
        def service_cover(prefix,xc,deg,r,length,width,base_mk,lid_mk):
            a=math.radians(deg); sy=-r*math.sin(a); sz=Z0+r*math.cos(a)
            put(G.box(prefix+"_Base",(length,width,.082),(xc,sy,sz),pal[base_mk],col,rotation=(a,0,0),bevel=.052,bevel_segments=3))
            r2=r+.058
            put(G.box(prefix+"_RaisedLid",(length-.21,width-.14,.062),(xc,-r2*math.sin(a),Z0+r2*math.cos(a)),pal[lid_mk],col,rotation=(a,0,0),bevel=.044,bevel_segments=3))
            # local y is tangent; offsets are rotated about X with the same cover frame.
            for k,(dx,dy) in enumerate([(-length*.31,-width*.29),(length*.31,-width*.29),(length*.31,width*.29),(-length*.31,width*.29)]):
                ly=dy*math.cos(a); lz=dy*math.sin(a); r3=r+.030
                put(G.box(f"{prefix}_Fastener_{k}",(.073,.073,.052),(xc+dx,-r3*math.sin(a)+ly,Z0+r3*math.cos(a)+lz),pal["gunmetal"],col,rotation=(a,0,0),bevel=.019,bevel_segments=2))
            r4=r+.091
            put(G.box(prefix+"_DarkLegend",(length*.28,.050,.018),(xc,-r4*math.sin(a),Z0+r4*math.cos(a)),pal["amberpaint"],col,rotation=(a,0,0),bevel=.012,bevel_segments=1))
        service_cover("MVP_HOUSING_Rework_RearServiceCover",1.80,57.0,1.185,.94,.46,"paint","cast")
        service_cover("MVP_HOUSING_Rework_RearDrumAccess",2.94,66.0,1.405,.52,.31,"dark","paint")
        rework_detail={"action":"cast_detail_pass_v1","raised_longitudinal_stiffeners":len(rib_specs),"stiffener_witness_bars":6,"bolted_service_covers":2,"cover_fastener_meshes":8}

    attachments = [
        {"id":"ROTOR_COAXIAL_BORE","kind":"housing_inner_opening","axis":[1,0,0],"pivot_world_m":[0,0,Z0],"nominal_inner_radius_m_design":1.19},
        {"id":"HOUSING_OUTER_ENVELOPE","kind":"clearance_envelope","axis":[1,0,0],"pivot_world_m":[0,0,Z0],"max_outer_radius_m_design":HOUSING_ENVELOPE_RADIUS,"x_range_m_design":[-3.58,3.66]},
        {"id":"GEARBOX_CAMERA_SIDE","kind":"cast_accessory_on_casing","world_design_m":[.33,-1.235,Z0-.02]},
        {"id":"TOP_RESERVOIR","kind":"longitudinal_casting_accessory","world_design_m":[0,.03,Z0+1.13]},
        {"id":"SUPPORT_CRADLE_ZONES","kind":"inferred_support_contact_regions","x_stations_m_design":[-2.28,-1.93,.47,1.47]},
    ]
    motion={"role":"fixed_structure","mode":"FIXED","independent_dof":[],"state":"DESIGN_INTENT_FIXED_HOUSING"}
    extra={"qa_evidence":{"outer_envelope_radius_m_design":HOUSING_ENVELOPE_RADIUS,"envelope_x_range_m_design":[-3.58,3.66],"case_band_count":len(bands),"emissive_inlet_lamps":12,"front_fasteners":24,"gearbox_assemblies":1,"top_reservoirs":1},"optimization_pass":"v0.2 layered silhouette, cast gearbox and mechanical density"}
    if rework_detail:
        extra["qa_evidence"]["visual_rework"]=rework_detail
        extra["optimization_pass"]="v0.3 DSH visual reviewer returned cast_detail_pass_v1: raised stiffeners and bolted service covers"
    return {"collection":"MVP_MOD_HOUSING_CORE","objects":objs,"attachments":attachments,"motion":motion,"extra":extra,"builder":("mvp.housing_core.v0_3_visual_rework_cast_detail" if rework_detail else "mvp.housing_core.v0_2_layered_cast_gearbox_reservoir")}


def _tube_mesh_ribbed(name, points, radius, material, col, *, sides=16, amplitude=0.09):
    """Closed ring-loft hose with alternating outer corrugation rings (visual rework action only)."""
    pts = [Vector(p) for p in points]; verts=[]; faces=[]
    for i,p in enumerate(pts):
        tangent = (pts[1]-pts[0]) if i==0 else ((pts[-1]-pts[-2]) if i==len(pts)-1 else (pts[i+1]-pts[i-1]))
        tangent.normalize(); ref=Vector((0,0,1))
        if abs(tangent.dot(ref)) > .92: ref=Vector((0,1,0))
        n1=tangent.cross(ref).normalized(); n2=tangent.cross(n1).normalized()
        # Keep the crest close to nominal radius; alternating valleys create braid/corrugation light breaks.
        rr=radius*(1.0 - amplitude*.48 + amplitude*.48*math.cos(i*math.pi))
        for k in range(sides):
            ang=2*math.pi*k/sides; verts.append(tuple(p+rr*(math.cos(ang)*n1+math.sin(ang)*n2)))
    for i in range(len(pts)-1):
        for k in range(sides):
            a=i*sides+k; b=i*sides+(k+1)%sides; c=(i+1)*sides+(k+1)%sides; d=(i+1)*sides+k; faces.append((a,b,c,d))
    faces.append(tuple(reversed(range(sides)))); faces.append(tuple((len(pts)-1)*sides+k for k in range(sides)))
    obj=G.mesh_object(name,verts,faces,material,col,smooth=True); V1._mesh_recalc(obj)
    return obj


def build_piping_v2(inv, pal):
    """Clearance-controlled primary feed plus denser rubber/silicone/braided/copper harness, spin-on filters and auxiliary drum."""
    col = G.collection("MVP_MOD_EXTERNAL_PIPING")
    params = inv["inputs"]["params"]
    offset = float(params.get("clearance_offset_m", 0.0))
    if not 0.0 <= offset <= 0.5:
        raise ValueError("clearance_offset_m outside bounded range 0..0.5")
    route_profile = params.get("route_profile", "compact_nominal")
    visual_rework = params.get("visual_rework") or {}
    rework_actions = list(visual_rework.get("actions", [])) if isinstance(visual_rework, dict) else []
    harness_rework = "harness_integration_pass_v1" in rework_actions
    ribbed_names = {
        "MVP_PIPE_TopLoopA":.105,"MVP_PIPE_TopLoopB":.085,"MVP_PIPE_FilterLinkA":.075,"MVP_PIPE_FilterLinkB":.080,
        "MVP_PIPE_UpperRear":.095,"MVP_PIPE_UpperSmall":.080,
        "MVP_PIPE_BraidA":.095,"MVP_PIPE_BraidB":.085,"MVP_PIPE_AuxBraidedJumper":.090,
        "MVP_PIPE_SiliconeTopFeed":.047,"MVP_PIPE_SiliconeFrontDrop":.038,"MVP_PIPE_SiliconeRearLink":.044,"MVP_PIPE_SiliconeAuxReturn":.035,
    }
    objs=[]; routes=[]

    def put(ob):
        ob["ai3d_skill_module"] = inv["target"]["module_id"]
        objs.append(ob)
        return ob

    def add_route(name, ctrl_world, radius, material, monitored=False, role="surface_routed_harness", per_segment=8, sides=16):
        sampled = sample_catmull_rom(ctrl_world, per_segment)
        if harness_rework and name in ribbed_names:
            obj = _tube_mesh_ribbed(name, sampled, radius, material, col, sides=max(sides,18), amplitude=ribbed_names[name])
        else:
            obj = _tube_mesh(name, sampled, radius, material, col, sides=sides)
        obj["mvp_pipe_role"] = role
        obj["mvp_clearance_controlled"] = bool(monitored)
        put(obj)
        routes.append({"object":name,"tube_radius_m_design":radius,"clearance_monitored":bool(monitored),"routing_role":role,
                       "control_points":[[round(c,6) for c in p] for p in ctrl_world],"centerline":[[round(c,6) for c in p] for p in sampled]})
        return obj

    def shifted(pre_shift_points):
        return [(x,y,z+Z0) for x,y,z in pre_shift_points]

    # --- The bounded clearance-controlled primary feed remains the QA/defect-routing subject.
    feed_ctrl = radial_route([-2.92,-2.60,-2.10,-1.45,-.70,.10,.62], [1.40,1.38,1.40,1.44,1.51,1.60,1.68], [18,23,29,35,40,45,49])
    if offset > 0:
        feed_ctrl = offset_route_radially(feed_ctrl, offset)
    add_route("MVP_PIPE_FeedBraided", feed_ctrl, 0.060, pal["braid"], True, "external_clearance_controlled_feed", 8, 16)
    ret_ctrl = radial_route([-2.70,-2.45,-1.95,-1.35,-.65,.05], [1.66,1.63,1.64,1.68,1.75,1.83], [56,52,48,44,40,36])
    add_route("MVP_PIPE_ReturnOrange", ret_ctrl, 0.050, pal["orange"], True, "external_return_safe_by_design", 8, 16)
    man_ctrl = radial_route([-2.55,-2.15,-1.55,-.85,-.10,.55], [1.66,1.64,1.66,1.69,1.76,1.82], [9,13,18,24,29,32])
    add_route("MVP_PIPE_ManifoldCopper", man_ctrl, 0.038, pal["copper"], True, "upper_rigid_manifold_safe_by_design", 8, 16)

    # --- Thick EPDM charge/fuel lines, wrapping around filters and upper casing.
    add_route("MVP_PIPE_TopLoopA", shifted([(-2.88,-.25,.94),(-2.78,-.56,1.18),(-2.38,-.70,1.19),(-2.02,-.85,1.04),(-1.74,-.93,.89),(-1.36,-1.02,.75),(-.92,-1.00,.58)]), .068, pal["rubber"], False, "surface_routed_thick_epdm", 10, 18)
    add_route("MVP_PIPE_TopLoopB", shifted([(-2.64,-.02,1.05),(-2.37,.10,1.20),(-1.93,.11,1.17),(-1.46,-.04,1.15),(-1.02,-.10,1.08),(-.60,-.27,.97)]), .056, pal["rubber"], False, "upper_epdm_loop", 10, 16)
    add_route("MVP_PIPE_FilterLinkA", shifted([(-2.02,-1.13,.39),(-1.96,-1.02,.54),(-1.78,-.84,.67),(-1.50,-.76,.80)]), .040, pal["rubber"], False, "filter_port_jumper", 8, 14)
    add_route("MVP_PIPE_FilterLinkB", shifted([(-1.52,-1.18,.29),(-1.43,-1.01,.36),(-1.29,-.88,.43),(-1.12,-.78,.43)]), .042, pal["rubber"], False, "filter_port_jumper", 8, 14)
    add_route("MVP_PIPE_UpperRear", shifted([(.27,.08,1.12),(.55,.15,1.25),(.92,.13,1.27),(1.25,.04,1.20),(1.58,-.12,1.13),(1.92,-.28,1.04)]), .060, pal["rubber"], False, "upper_rear_return", 9, 16)
    add_route("MVP_PIPE_UpperSmall", shifted([(-1.72,.03,1.06),(-1.30,.02,1.19),(-.86,-.08,1.23),(-.42,-.31,1.17),(-.08,-.53,.99),(.24,-.68,.82)]), .035, pal["rubber"], False, "upper_small_bypass", 9, 14)

    # --- Orange silicone heat-sleeved bends at upper feed, front drop and lower equipment links.
    for nm, pts, rad in [
        ("MVP_PIPE_SiliconeTopFeed",[(-2.15,-.48,.92),(-2.02,-.50,1.09),(-1.80,-.43,1.22),(-1.58,-.23,1.29),(-1.24,-.09,1.27),(-.93,-.13,1.15)],.055),
        ("MVP_PIPE_SiliconeFrontDrop",[(-2.67,-.49,.80),(-2.52,-.76,.73),(-2.38,-.95,.56),(-2.20,-1.02,.30),(-1.91,-.98,.02),(-1.72,-.84,-.29)],.047),
        ("MVP_PIPE_SiliconeRearLink",[(.36,-1.06,.45),(.61,-1.10,.43),(.89,-1.04,.32),(1.14,-.93,.21),(1.32,-.85,.05)],.052),
        ("MVP_PIPE_SiliconeAuxReturn",[(-.18,-.78,-.39),(.12,-.83,-.46),(.42,-.76,-.47),(.72,-.66,-.45),(1.02,-.58,-.35)],.045),
    ]:
        add_route(nm, shifted(pts), rad, pal["orange"], False, "orange_silicone_thermal_section", 10, 16)

    # --- Braided-steel flexible lines and rigid swept top manifold give the harness industrial layering.
    add_route("MVP_PIPE_BraidA", shifted([(-2.38,-1.06,.66),(-2.18,-1.13,.58),(-2.03,-1.14,.38),(-1.88,-1.12,.17),(-1.68,-1.02,-.02),(-1.44,-.94,-.20)]), .042, pal["braid"], False, "braided_flexible_link", 10, 16)
    add_route("MVP_PIPE_BraidB", shifted([(.62,-1.17,-.17),(.88,-1.16,-.20),(1.08,-1.03,-.15),(1.32,-.93,.02),(1.60,-.80,.16),(1.86,-.58,.10)]), .050, pal["braid"], False, "braided_flexible_link", 10, 16)
    add_route("MVP_PIPE_AuxBraidedJumper", shifted([(-.16,-.74,-.66),(-.42,-.83,-.80),(-.78,-.86,-.87),(-1.05,-.82,-.85),(-1.24,-.69,-.78),(-1.38,-.61,-.66)]), .052, pal["braid"], False, "lower_auxiliary_jumper", 10, 16)
    add_route("MVP_PIPE_RigidTopManifold", shifted([(-2.84,-.23,1.00),(-2.55,-.29,1.15),(-2.10,-.31,1.25),(-1.58,-.34,1.25),(-1.10,-.43,1.22),(-.68,-.59,1.08),(-.24,-.69,.91)]), .070, pal["steel"], False, "rigid_surface_manifold_on_casing", 10, 18)
    for nm, pts, rad in [
        ("MVP_PIPE_CopperSensorA",[(-1.06,-1.01,.69),(-.82,-1.12,.79),(-.46,-1.18,.80),(-.08,-1.19,.67),(.30,-1.20,.49),(.72,-1.11,.41)],.020),
        ("MVP_PIPE_CopperSensorB",[(-2.32,-1.06,.49),(-1.98,-1.13,.55),(-1.64,-1.12,.54),(-1.42,-1.05,.48)],.017),
        ("MVP_PIPE_CopperSensorC",[(.24,-1.18,.60),(.42,-1.18,.68),(.68,-1.09,.68),(.85,-.96,.59),(1.02,-.82,.45)],.016),
    ]:
        add_route(nm, shifted(pts), rad, pal["copper"], False, "narrow_copper_sensor_line", 9, 12)

    coupling_log = []
    if harness_rework:
        # Visual-review return: visible union nuts/collars and casing saddle clamps make selected decorative runs read as installed.
        def coupling_on_route(route_name, point_indices, radius, material, segments=8, tag="Union"):
            route = next(r for r in routes if r["object"] == route_name)
            ctrl = [Vector(cp) for cp in route["control_points"]]
            for j,idx in enumerate(point_indices):
                p=ctrl[idx]; tangent=(ctrl[min(idx+1,len(ctrl)-1)]-ctrl[max(idx-1,0)]).normalized()
                rot=tuple(tangent.to_track_quat("X","Z").to_euler())
                r=float(radius); ln=r*1.05; ri=r*1.08; ro=r*1.48
                profile=[(-ln,ri),(-ln*.82,ro),(-ln*.40,ro),(-ln*.24,ro*.96),(ln*.24,ro*.96),(ln*.40,ro),(ln*.82,ro),(ln,ri)]
                nm=f"MVP_PIPE_ReworkCoupling_{route_name.split('_')[-1]}_{j}_{tag}"
                ob=G.lathe_solid(nm,profile,material,col,segments=segments,location=tuple(p),rotation=rot,smooth=False)
                ob["mvp_coupling_of"]=route_name; put(ob); coupling_log.append({"object":nm,"route":route_name,"control_index":idx})
        steel=pal["gunmetal"]; copper=pal["copper"]; dark=pal["dark"]
        coupling_on_route("MVP_PIPE_FeedBraided",[0,3,6],.060,steel,8,"HexNut")
        coupling_on_route("MVP_PIPE_TopLoopA",[0,3,6],.068,steel,8,"Ferrule")
        coupling_on_route("MVP_PIPE_TopLoopB",[0,2,5],.056,steel,8,"Ferrule")
        coupling_on_route("MVP_PIPE_FilterLinkA",[0,3],.040,copper,8,"HexNut")
        coupling_on_route("MVP_PIPE_FilterLinkB",[0,3],.042,copper,8,"HexNut")
        coupling_on_route("MVP_PIPE_SiliconeTopFeed",[0,2,5],.055,steel,8,"ClampCollar")
        coupling_on_route("MVP_PIPE_SiliconeFrontDrop",[0,3,5],.047,steel,8,"ClampCollar")
        coupling_on_route("MVP_PIPE_BraidA",[0,3,5],.042,copper,8,"HexNut")
        coupling_on_route("MVP_PIPE_BraidB",[0,2,5],.050,copper,8,"HexNut")
        coupling_on_route("MVP_PIPE_AuxBraidedJumper",[0,3,5],.052,steel,8,"Ferrule")
        coupling_on_route("MVP_PIPE_RigidTopManifold",[0,3,6],.070,steel,8,"Union")
        coupling_on_route("MVP_PIPE_UpperRear",[0,2,5],.060,dark,8,"ClampCollar")
        # Saddle clamps seating decorative upper hoses toward the barrel instead of leaving them visually isolated.
        for k,(p,rz) in enumerate([((-2.38,-.70,Z0+1.19),.62),((-1.36,-1.02,Z0+.75),.66),((-.92,-1.00,Z0+.58),.73),((-2.02,-.50,Z0+1.09),.30)]):
            x,y,z=p
            put(G.box(f"MVP_PIPE_ReworkHoseSaddle_{k}",(.16,.20,.095),(x,y,z-.075),dark,col,rotation=(rz,0,0),bevel=.026,bevel_segments=2))
        evidence_rework={"action":"harness_integration_pass_v1","ribbed_decorative_routes":sorted(ribbed_names),"rib_geometry":"outward crest at nominal radius, inward valleys up to 10.1% so primary monitored outer radius is not increased","couplings_added":len(coupling_log),"saddle_clamps":4}
    else:
        evidence_rework=None

    # --- Two vertical spin-on filters mounted on the camera-facing front shoulder.
    def vertical_can(name,x,y,zc,r,h,body_mat,label_mat,tag_mat):
        put(G.lathe_solid(name,[(-h*.50,r*.80),(-h*.48,r*.96),(-h*.42,r),(-h*.16,r*.98),(-h*.09,r*.91),(-h*.07,r),(h*.25,r),(h*.30,r*.93),(h*.39,r*.93),(h*.43,r*.82),(h*.50,r*.72)],body_mat,col,segments=64,location=(x,y,zc),rotation=(0,-math.pi/2,0)))
        for k,dz in enumerate((-.36,-.24,-.12,0,.12,.24,.36)):
            rr=r*(.82 if abs(dz)>=h*.36 else .94 if abs(dz)>.20 else 1.0)
            tor=G.torus_x(f"{name}_PressRidge_{k}",0,rr,.010,pal["steel"],col,segments=48,tube_segments=8,location=(x,y,zc+dz*h))
            tor.rotation_euler=(0,-math.pi/2,0); put(tor)
        put(G.lathe_solid(name+"_TopCap",[(-.11,.11),(-.08,.16),(0,.18),(.055,.17),(.08,.11)],pal["dark"],col,segments=40,location=(x,y,zc+h*.51),rotation=(0,-math.pi/2,0)))
        put(G.lathe_solid(name+"_BottomDrain",[(-.07,.085),(0,.10),(.08,.10),(.09,.068)],pal["steel"],col,segments=32,location=(x,y,zc-h*.53),rotation=(0,-math.pi/2,0)))
        put(G.box(name+"_Label",(.22,.022,.29),(x,y-r*.985,zc-.05),label_mat,col,bevel=.035,bevel_segments=2))
        put(G.box(name+"_AmberTag",(.09,.015,.07),(x+.03,y-r*1.020,zc-.11),tag_mat,col,bevel=.012,bevel_segments=1))
        # Raised dark top/bottom rim bands visually seat the canister on its bracket.
        put(G.box(name+"_MountingSaddle",(.31,.27,.095),(x,y+.035,zc-h*.455),pal["dark"],col,bevel=.032,bevel_segments=2))

    vertical_can("MVP_FILTER_MainSpinOn",-2.02,-1.13,Z0-.04,.225,.96,pal["spin"],pal["label"],pal["amberpaint"])
    vertical_can("MVP_FILTER_AuxSpinOn",-1.52,-1.18,Z0-.11,.205,.84,pal["cast"],pal["dark"],pal["amberpaint"])
    for i,x in enumerate((-2.02,-1.52)):
        put(G.box(f"MVP_FILTER_Bracket_{i}",(.13,.28,.13),(x,-1.0,Z0+.34),pal["dark"],col,bevel=.035,bevel_segments=2))

    # --- Large horizontal auxiliary/pressure vessel low on the camera-facing side.
    drum_y=-.56; drum_z=Z0-.91
    put(G.lathe_solid("MVP_AUX_HorizontalDrum",[(-1.85,.18),(-1.82,.30),(-1.73,.42),(-1.58,.48),(-1.39,.505),(-1.22,.51),(-1.05,.49),(-.93,.46),(-.84,.46),(-.74,.49),(-.36,.49),(-.27,.52),(-.08,.51),(.08,.47),(.19,.37),(.24,.30)],pal["paint"],col,segments=112,location=(0,drum_y,drum_z)))
    put(G.lathe_solid("MVP_AUX_FrontBell",[(-1.92,.19),(-1.88,.27),(-1.78,.35),(-1.67,.408),(-1.63,.42),(-1.63,.36),(-1.73,.29),(-1.85,.19)],pal["dark"],col,segments=88,location=(0,drum_y,drum_z)))
    for i,(x,w,ri,ro,mk) in enumerate([(-1.63,.12,.36,.535,"dark"),(-1.39,.10,.48,.548,"steel"),(-1.19,.075,.48,.526,"paint"),(-.78,.075,.455,.53,"dark"),(-.26,.105,.46,.553,"steel"),(.04,.10,.41,.535,"paint")]):
        ob=G.chamfer_ring(f"MVP_AUX_DrumBand_{i}",x,w,ri,ro,pal[mk],col,chamfer=.018,segments=104); ob.location=(0,drum_y,drum_z); put(ob)
    put(G.torus_x("MVP_AUX_DrumSealOrange",-.28,.537,.016,pal["orange"],col,segments=96,tube_segments=8,location=(0,drum_y,drum_z)))
    for i,(x,fz) in enumerate([(-1.04,-.40),(-.52,-.40),(-.24,.02)]):
        put(G.box(f"MVP_AUX_DrumLamp_{i}",(.23,.035,.085),(x,drum_y-.488,drum_z+fz),pal["amber"] if i!=2 else pal["amberpaint"],col,rotation=(.12,0,0),bevel=.024,bevel_segments=2))
    put(G.box("MVP_AUX_DrumHazardLabel",(.22,.028,.15),(-.59,drum_y-.492,drum_z+.07),pal["amberpaint"],col,rotation=(.09,0,0),bevel=.02,bevel_segments=1))
    for i in range(3):
        put(G.box(f"MVP_AUX_HazardSlash_{i}",(.052,.018,.13),(-.665+i*.07,drum_y-.510,drum_z+.07),pal["dark"],col,rotation=(.09,0,-.42),bevel=.01,bevel_segments=1))
    for i,x in enumerate((-1.55,-.05)):
        put(G.box(f"MVP_AUX_CradleSaddle_{i}",(.22,.54,.17),(x,drum_y-.02,drum_z-.51),pal["cast"],col,bevel=.045,bevel_segments=2))

    evidence={"route_profile":route_profile,"clearance_offset_applied_m":offset,"required_clearance_m":REQUIRED_PIPE_CLEARANCE,"housing_envelope_radius_m_design":HOUSING_ENVELOPE_RADIUS,
              "routes":routes,"clearance_rule_scope":"Only clearance_monitored=true surface-external lines are checked against the simplified housing envelope. Surface-routed/port-connected harness, spin-on filters and auxiliary vessel are outside that narrow rule and are not certified for interference.",
              "fluid_equipment":{"spin_on_filters":2,"auxiliary_pressure_vessels":1},"repair_feedback_applied":bool(params.get("repair_feedback")),"visual_rework":evidence_rework}
    attachments=[
        {"id":"FEED_ROUTE_START","kind":"external_hose_end_inferred_port","world_design_m":routes[0]["control_points"][0]},
        {"id":"FEED_ROUTE_END","kind":"external_hose_end_inferred_port","world_design_m":routes[0]["control_points"][-1]},
        {"id":"FILTER_A_AXIS","kind":"vertical_spin_on_canister","world_design_m":[-2.02,-1.13,Z0-.04],"radius_m_design":.225},
        {"id":"FILTER_B_AXIS","kind":"vertical_spin_on_canister","world_design_m":[-1.52,-1.18,Z0-.11],"radius_m_design":.205},
        {"id":"AUX_DRUM_AXIS","kind":"horizontal_pressure_vessel_hypothesis","world_design_m":[0,-.56,Z0-.91],"radius_m_design":.51},
    ]
    motion={"role":"fixed_external_fluid_harness_hypothesis","mode":"FIXED","elastic_flex_verified":False,"pressure_certified":False,"independent_dof":[],"state":"DESIGN_INTENT_FIXED_NOT_FLUID_OR_FLEX_SIMULATED"}
    extra={"qa_evidence":evidence,"optimization_pass":"v0.2 harness density, spin-on canisters, auxiliary drum and braid/elastomer/copper differentiation"}
    if evidence_rework:
        extra["optimization_pass"]="v0.3 DSH visual reviewer returned harness_integration_pass_v1: ribbed decorative lines, couplings and hose saddles"
    return {"collection":"MVP_MOD_EXTERNAL_PIPING","objects":objs,"attachments":attachments,"motion":motion,"extra":extra,"builder":("mvp.piping.v0_3_visual_rework_harness_integration" if evidence_rework else "mvp.piping.v0_2_fluid_systems_harness"),"qa_evidence":evidence}


def build_support_v2(inv, pal):
    """Heavy fabricated skid closely following the retained probe's silhouette and bracket rhythm."""
    col=G.collection("MVP_MOD_SUPPORT_SKID")
    objs=[]
    def put(ob):
        ob["ai3d_skill_module"]=inv["target"]["module_id"]; objs.append(ob); return ob
    put(G.box("MVP_SUPPORT_SkidMain",(7.15,1.86,.22),(-.08,0,.20),pal["paint"],col,bevel=.07,bevel_segments=3))
    put(G.box("MVP_SUPPORT_SkidTopPlate",(6.25,1.46,.085),(-.06,0,.337),pal["dark"],col,bevel=.04,bevel_segments=2))
    for i,y in enumerate((-.965,.965)):
        put(G.box(f"MVP_SUPPORT_SkidRail_{i}",(7.18,.15,.16),(-.08,y,.31),pal["cast"],col,bevel=.035,bevel_segments=2))
    for i,x in enumerate((-2.96,-1.68,.42,2.28,3.22)):
        put(G.box(f"MVP_SUPPORT_SkidCrossFoot_{i}",(.34,2.08,.16),(x,0,.105),pal["cast"],col,bevel=.035,bevel_segments=2))
    # Tall front/rear supports: foot, tapered-by-rotation cradle cap, bolts and diagonal gusset.
    pedestals=[(-2.28,.80,-1.06,.57),(-1.93,.57,-1.10,.48),(.47,.68,-1.15,.55),(1.47,.78,-.98,.63),(-2.28,.80,1.06,.57),(1.47,.78,.98,.63)]
    for i,(x,h,y,w) in enumerate(pedestals):
        sign=-1 if y<0 else 1
        put(G.box(f"MVP_SUPPORT_Pedestal_{i}",(w,.28,h),(x,y,.34+h*.5),pal["paint"],col,bevel=.055,bevel_segments=3))
        put(G.box(f"MVP_SUPPORT_PedestalFoot_{i}",(w+.18,.50,.12),(x,y,.394),pal["dark"],col,bevel=.04,bevel_segments=2))
        put(G.box(f"MVP_SUPPORT_PedestalCap_{i}",(w+.09,.35,.17),(x,y-sign*.105,.34+h+.03),pal["cast"],col,rotation=(sign*.23,0,0),bevel=.055,bevel_segments=3))
        for k,dx in enumerate((-w*.30,w*.30)):
            put(G.lathe_solid(f"MVP_SUPPORT_PedestalBolt_{i}_{k}",[(0,.035),(.02,.055),(.045,.055),(.060,.04)],pal["steel"],col,segments=6,location=(x+dx,y-.155,.404),rotation=(math.pi/2,0,0),smooth=False))
        if sign<0:
            put(G.box(f"MVP_SUPPORT_PedestalGusset_{i}",(.12,.13,h*.82),(x+(-.30 if i%2==0 else .30),y-.015,.34+h*.38),pal["cast"],col,rotation=(0,-.42 if i%2==0 else .42,0),bevel=.028,bevel_segments=2))
    for i,x in enumerate((-2.68,-1.32,.84,1.96,2.91)):
        put(G.box(f"MVP_SUPPORT_RaisedPad_{i}",(.32,.22,.07),(x,-.74,.38),pal["cast"],col,bevel=.022,bevel_segments=2))
    for i,x in enumerate((-2.76,-2.62,-2.48,-2.34)):
        put(G.box(f"MVP_SUPPORT_HazardSkid_{i}",(.075,.030,.15),(x,-.944,.20),pal["amberpaint"],col,rotation=(0,-.36,0),bevel=.012,bevel_segments=1))
    for i,(x,y,z) in enumerate([(-2.28,-1.205,.82),(.47,-1.30,.80),(1.47,-1.13,.93)]):
        put(G.box(f"MVP_SUPPORT_HazardPedestal_{i}",(.30,.026,.085),(x,y,z),pal["amberpaint"],col,bevel=.016,bevel_segments=2))
        put(G.box(f"MVP_SUPPORT_HazardPlate_{i}",(.38,.022,.14),(x,y+.003,z),pal["label"],col,bevel=.022,bevel_segments=2))
    # Camera-facing near-side foot clamps / lifting lugs for extra machined rhythm.
    for i,x in enumerate((-3.15,3.05)):
        put(G.box(f"MVP_SUPPORT_EndClamp_{i}",(.24,.34,.18),(x,-.80,.285),pal["cast"],col,bevel=.045,bevel_segments=2))
        put(G.box(f"MVP_SUPPORT_EndClampTop_{i}",(.19,.27,.085),(x,-.80,.405),pal["steel"],col,bevel=.03,bevel_segments=2))
    attachments=[{"id":"GROUND_PLANE","kind":"support_base","plane_z_m_design":0.0},{"id":"ENGINE_CRADLE","kind":"support_zones","x_stations_m_design":[-2.28,-1.93,.47,1.47],"note":"visual cradle placement only; notstructural certification"}]
    motion={"role":"fixed_support_structure","mode":"FIXED","independent_dof":[],"state":"DESIGN_INTENT_FIXED"}
    extra={"qa_evidence":{"pedestals":len(pedestals),"camera_side_pedestals":4,"gussets":3,"skid_base_length_m_design":7.15,"fastener_meshes":12,"hazard_stripes":4},"optimization_pass":"v0.2 multi-pedestal cradle silhouette, angled caps, gussets, bolts and labels"}
    return {"collection":"MVP_MOD_SUPPORT_SKID","objects":objs,"attachments":attachments,"motion":motion,"extra":extra,"builder":"mvp.support_skid.v0_2_fabricated_cradle_gussets_labels"}


BUILDERS = {
    "mvp.blade_master": build_blade_v2,
    "mvp.rotor_hub_spinner": build_rotor_v2,
    "mvp.housing_core": build_housing_v2,
    "mvp.piping": build_piping_v2,
    "mvp.support_skid": build_support_v2,
}
SKILL_VERSIONS = {k: "0.2.0" for k in BUILDERS}
WORKER_SCRIPTS = {
    "mvp.blade_master":"workers/worker_blade_master.py",
    "mvp.rotor_hub_spinner":"workers/worker_rotor_hub_spinner.py",
    "mvp.housing_core":"workers/worker_housing_core.py",
    "mvp.piping":"workers/worker_piping.py",
    "mvp.support_skid":"workers/worker_support_skid.py",
}


def run(skill_id):
    if skill_id not in BUILDERS:
        raise ValueError("unknown MVP worker skill: " + str(skill_id))
    t0=time.perf_counter()
    inv,out=WS.prepare_paths(); WS.validate_invocation_base(inv,skill_id)
    WS.reset_scene("MVP_V2_WORKER_"+skill_id.replace(".","_"))
    pal=palette()
    built=BUILDERS[skill_id](inv,pal)
    extra=dict(built.get("extra") or {})
    if "qa_evidence" in built:
        extra["qa_evidence"]=built["qa_evidence"]
    module=WS.write_module(out,invocation=inv,skill_id=skill_id,skill_version=SKILL_VERSIONS[skill_id],module_id=inv["target"]["module_id"],
        collection_name=built["collection"],objects=built["objects"],attachments=built["attachments"],motion_binding=built["motion"],
        assumptions=_assumptions_v2()+list(inv.get("constraints",{}).get("extra_assumptions",[])),builder_name=built["builder"],extra_fields=extra,
        worker_script=WORKER_SCRIPTS[skill_id])
    WS.report_done(out,module,t0)
