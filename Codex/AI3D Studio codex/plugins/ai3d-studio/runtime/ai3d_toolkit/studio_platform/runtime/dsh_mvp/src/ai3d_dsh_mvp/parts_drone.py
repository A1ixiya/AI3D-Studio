"""DSH MVP terran_mining_drone_v1: procedural hard-surface builders for the supplied EVE-style concept sheet.

All coordinates are inferred design-relative metres on a longitudinal +X axis through world (y=0,z=1.75).
No game assets, scanned meshes, logos or external textures are used. Each modeling Skill writes an immutable candidate.
"""
from __future__ import annotations
import json, math, time
from . import worker_support as WS
from . import parts as V1
from .worker_support import G, bpy, bmesh, Vector, Matrix
from ai3d_blender import materials as M

DZ=1.75


def palette_drone():
    def get(name,base,metal,rough,**kw):
        mat=bpy.data.materials.get(name)
        if mat is None: mat=M.pbr_material(name,base,metal,rough,**kw)
        return mat
    return {
        "ivory":get("DRONE_WarmIvoryArmor",(0.52,0.50,0.455),0.28,0.37,rough_variation=.13,noise_scale=25,bump_strength=.105,bump_distance=.0055),
        "ivory_alt":get("DRONE_WarmIvoryShaded",(0.36,0.355,0.335),0.34,0.39,rough_variation=.14,noise_scale=28,bump_strength=.10,bump_distance=.005),
        "red":get("DRONE_OxideRedPaint",(0.185,0.024,0.019),0.34,0.37,rough_variation=.14,noise_scale=27,bump_strength=.11,bump_distance=.005),
        "red_dark":get("DRONE_DeepOxideRed",(0.145,0.020,0.016),0.28,0.42,rough_variation=.15,noise_scale=26,bump_strength=.14,bump_distance=.006),
        "gunmetal":get("DRONE_Gunmetal",(0.042,0.049,0.059),0.78,0.34,rough_variation=.16,noise_scale=32,bump_strength=.17,bump_distance=.0055),
        "dark":get("DRONE_BlackenedSteel",(0.018,0.022,0.028),0.70,0.38,rough_variation=.16,noise_scale=36,bump_strength=.19,bump_distance=.005),
        "steel":get("DRONE_SatinSteel",(0.32,0.34,0.365),0.94,0.255,rough_variation=.11,noise_scale=34,bump_strength=.085,bump_distance=.004),
        "silver":get("DRONE_PaleCageMetal",(0.44,0.435,0.40),0.62,0.31,rough_variation=.12,noise_scale=30,bump_strength=.09,bump_distance=.0045),
        "bronze":get("DRONE_AgedBronzeHatch",(0.085,0.048,0.030),0.80,0.335,rough_variation=.18,noise_scale=29,bump_strength=.19,bump_distance=.006),
        "bronze_light":get("DRONE_WornBronzeEdges",(0.175,0.102,0.058),0.84,0.30,rough_variation=.15,noise_scale=32,bump_strength=.13,bump_distance=.0045),
        "cargo_a":get("DRONE_CargoRustBrown",(0.100,0.047,0.032),0.50,0.405,rough_variation=.19,noise_scale=27,bump_strength=.25,bump_distance=.009),
        "cargo_b":get("DRONE_CargoWarmUmber",(0.128,0.062,0.043),0.46,0.415,rough_variation=.19,noise_scale=30,bump_strength=.25,bump_distance=.0085),
        "cargo_dark":get("DRONE_CargoDarkSeams",(0.047,0.026,0.020),0.55,0.40,rough_variation=.17,noise_scale=32,bump_strength=.20,bump_distance=.006),
        "rubber":get("DRONE_RibbedBlackCable",(0.010,0.013,0.018),0.06,0.50,rough_variation=.14,noise_scale=45,bump_strength=.29,bump_distance=.006),
        "copper":get("DRONE_CopperHardware",(0.235,0.122,0.060),0.90,0.285,rough_variation=.13,noise_scale=29,bump_strength=.12,bump_distance=.005),
        "amber":get("DRONE_AmberLensEmissive",(0.50,0.20,0.022),0.05,0.21,rough_variation=0,bump_strength=0,emission=(1.0,0.43,0.055),emission_strength=7.0,coat=.35),
        "amberpaint":get("DRONE_AmberStatusPaint",(0.64,0.235,0.028),0.08,0.36,rough_variation=0,bump_strength=0,emission=(1.0,0.38,0.045),emission_strength=1.8),
        "violet":get("DRONE_MiningLaserVioletGlass",(0.055,0.045,0.24),0.16,0.16,rough_variation=0,bump_strength=0,emission=(0.28,0.23,1.0),emission_strength=5.5,coat=.65),
        "engine":get("DRONE_EngineHotOrange",(0.58,0.105,0.014),0.05,0.24,rough_variation=0,bump_strength=0,emission=(1.0,0.20,0.025),emission_strength=6.5,coat=.15),
        "glass_dark":get("DRONE_DarkInstrumentGlass",(0.018,0.027,0.050),0.42,0.17,rough_variation=.04,noise_scale=40,bump_strength=.03,bump_distance=.002,coat=.55),
        "floor":get("DRONE_StageFloor",(0.030,0.035,0.045),0.42,0.285,rough_variation=.13,noise_scale=3,bump_strength=.12,bump_distance=.015),
        "wall":get("DRONE_StageBackground",(0.060,0.067,0.080),0.08,0.48,rough_variation=.09,noise_scale=4,bump_strength=.08,bump_distance=.012),
        "cool":get("DRONE_StageCoolStrip",(0.36,0.54,0.74),0.05,0.26,rough_variation=0,bump_strength=0,emission=(.48,.72,1.0),emission_strength=4.5),
    }


def _assumptions():
    return [
        "DSH-local Terran Mining Drone v1 EXPERIMENTAL hard-surface interpretation from one concept-art sheet; all dimensions inferred, not game-rip/CAD/scan.",
        "Hero, back and orthographic insets treated as alternate views of one fictional drone; EVE/Rockfish logos and tiny sheet typography are intentionally not copied.",
        "Armor, cargo panels, hatch rings, sensor/tool housings and booms are procedural closed solids with preliminary PBR materials; microtext, random scratches, decals and production topology are simplified.",
        "Emissive colors and labelled mining laser/engine/sensor/cargo functions are visual interpretation cues only; no laser, thrust, power, pressure or sensor output is simulated or certified.",
        "Rigging/kinematics are unconfirmed; delivered pose is static. mvp.visual_review requires explicit DSH multimodal findings and never auto-approves photo fidelity.",
    ]


def _put_collector(inv):
    col_objects=[]
    def put(ob):
        ob["ai3d_skill_module"]=inv["target"]["module_id"]
        col_objects.append(ob)
        return ob
    return put,col_objects


def _world(theta_deg,r,x):
    a=math.radians(theta_deg)
    return (float(x),-float(r)*math.sin(a),DZ+float(r)*math.cos(a))


def _radial_local(theta_deg,dy=0.0,dz=0.0):
    a=math.radians(theta_deg)
    return (0.0,dy*math.cos(a)-dz*math.sin(a),dy*math.sin(a)+dz*math.cos(a))


def _rod(name,p1,p2,r1,r2,material,col,segments=14,mid_bulge=0.0):
    a=Vector(p1); b=Vector(p2); d=b-a; L=d.length
    if L<=1e-6: raise ValueError("zero rod")
    rot=tuple(d.to_track_quat("X","Z").to_euler()); mid=(a+b)*.5
    profile=[(-L*.5,r1*.78),(-L*.5+.035,r1)]
    if mid_bulge>0: profile.append((0.0,(r1+r2)*.5+mid_bulge))
    profile += [(L*.5-.035,r2),(L*.5,r2*.72)]
    return G.lathe_solid(name,profile,material,col,segments=segments,location=tuple(mid),rotation=rot,smooth=True)


def build_cargo_drone(inv,pal):
    col=G.collection("MVP_DRONE_MOD_CARGO"); put,objs=_put_collector(inv)
    actions=list((inv.get("inputs",{}).get("params",{}).get("visual_rework") or {}).get("actions",[]))
    patina="drone_cargo_patina_pass_v1" in actions
    if patina:
        for key,base,metal in [("cargo_a",(.055,.023,.017),.58),("cargo_b",(.078,.034,.024),.55),("cargo_dark",(.028,.015,.012),.62)]:
            bs=next(n for n in pal[key].node_tree.nodes if n.type=="BSDF_PRINCIPLED"); bs.inputs["Base Color"].default_value=(*base,1.0); bs.inputs["Metallic"].default_value=metal
    # Dark inner drum and faceted rust-brown outer pressure container.
    put(G.lathe_solid("DRONE_CARGO_InnerDrum",[(.25,.76),(.32,.91),(.52,.945),(2.36,.945),(2.54,.89),(2.68,.72),(2.73,.43),(2.74,.07)],pal["cargo_dark"],col,segments=72,location=(0,0,DZ)))
    put(G.lathe_solid("DRONE_CARGO_FacetedShell",[(.40,.83),(.50,1.003),(2.36,1.003),(2.53,.905),(2.58,.70),(2.58,.47)],pal["cargo_a"],col,segments=16,location=(0,0,DZ),smooth=False))
    # Individually beveled brown armor petal panels; slightly different umber tones create visible facets and seams.
    for i in range(12):
        deg=i*30.0; a=math.radians(deg); r=1.004; mk="cargo_b" if i%3 in (0,1) else "cargo_a"
        if i in (7,8,9): mk="cargo_b"
        ob=G.box(f"DRONE_CARGO_PetalPanel_{i:02d}",(1.72,.425,.078),(-0.0+1.455,-r*math.sin(a),DZ+r*math.cos(a)),pal[mk],col,rotation=(a,0,0),bevel=.030,bevel_segments=2)
        ob["panel_angle_deg"]=deg; put(ob)
    # Dark expansion seams and warm bronze middle bands.
    for i,(x,major,minor,mk) in enumerate([(.58,1.010,.024,"cargo_dark"),(1.45,1.010,.022,"cargo_dark"),(2.30,1.012,.025,"cargo_dark")]):
        put(G.torus_x(f"DRONE_CARGO_SeamBand_{i}",x,major,minor,pal[mk],col,segments=112,tube_segments=8,location=(0,0,DZ)))
    # Warm ivory / satin-metal truss cage: longitudinal rails.
    rail_angles=[-15.0,45.0,105.0,165.0,225.0,285.0]
    for i,deg in enumerate(rail_angles):
        a=math.radians(deg); r=1.084; mk="silver" if i in (0,1,2) else "ivory_alt"
        put(G.box(f"DRONE_CARGO_CageRail_{i}",(2.03,.108,.082),(1.46,-r*math.sin(a),DZ+r*math.cos(a)),pal[mk],col,rotation=(a,0,0),bevel=.032,bevel_segments=2))
    # Pale circular hoops, steel mid rings and clasp blocks at cage intersections.
    for i,(x,w,ri,ro,mk,ch) in enumerate([(.41,.165,1.035,1.118,"ivory",.027),(2.47,.16,1.025,1.117,"silver",.026)]):
        ob=G.chamfer_ring(f"DRONE_CARGO_CageHoop_{i}",x,w,ri,ro,pal[mk],col,chamfer=ch,segments=112); ob.location=(0,0,DZ); put(ob)
    for i,x in enumerate((1.00,1.92)):
        put(G.torus_x(f"DRONE_CARGO_SteelMidRing_{i}",x,1.062,.032,pal["gunmetal"] if i else pal["steel"],col,segments=112,tube_segments=8,location=(0,0,DZ)))
    for i,deg in enumerate(rail_angles):
        for k,x in enumerate((.41,2.47)):
            a=math.radians(deg); r=1.105
            put(G.box(f"DRONE_CARGO_CageClasp_{i}_{k}",(.205,.145,.105),(x,-r*math.sin(a),DZ+r*math.cos(a)),pal["gunmetal"] if (i+k)%2 else pal["steel"],col,rotation=(a,0,0),bevel=.028,bevel_segments=2))
    # Front coupling and closed layered rear hub.
    put(G.chamfer_ring("DRONE_CARGO_FrontCoupler",.285,.13,.79,.905,pal["gunmetal"],col,chamfer=.026,segments=96)).location=(0,0,DZ)
    put(G.chamfer_ring("DRONE_CARGO_RearOuterRing",2.54,.14,.56,.93,pal["bronze_light"],col,chamfer=.028,segments=96)).location=(0,0,DZ)
    put(G.lathe_solid("DRONE_CARGO_RearTailHub",[(2.52,.18),(2.60,.38),(2.69,.42),(2.77,.36),(2.82,.24),(2.84,.08)],pal["gunmetal"],col,segments=64,location=(0,0,DZ)))
    put(G.torus_x("DRONE_CARGO_RearCopperSeal",2.65,.43,.028,pal["copper"],col,segments=80,tube_segments=8,location=(0,0,DZ)))
    # Small lifting lugs at visible rail/hoop joints.
    for i,deg in enumerate((-15.0,45.0,105.0)):
        a=math.radians(deg)
        p=_world(deg,1.125,1.14)
        put(G.box(f"DRONE_CARGO_LiftingLug_{i}",(.22,.10,.095),p,pal["gunmetal"],col,rotation=(a,0,0),bevel=.026,bevel_segments=2))
    att=[{"id":"CARGO_AXIS","kind":"longitudinal_axis","origin_world_m":[0,0,DZ],"axis":[1,0,0]},{"id":"CARGO_FRONT_COUPLING","kind":"cargo_chassis_interface_inferred","world_design_m":[.285,0,DZ]},{"id":"CARGO_REAR_HUB","kind":"closed_rear_cap","world_design_m":[2.84,0,DZ]}]
    motion={"role":"fixed_cargo_container_hypothesis","mode":"FIXED","cargo_door_kinematics":"NOT_MODELLED","independent_dof":[],"state":"RIGID_STATIC"}
    extra={"qa_evidence":{"cargo_panel_count":12,"cage_rails":6,"cage_hoops":2,"stylized_rust_brown":"panels alternate warm umber/rust procedural PBR"}}
    if patina:
        extra["qa_evidence"]["visual_rework"]={"action":"drone_cargo_patina_pass_v1","change":"deeper chocolate/rust PBR on existing petal panels; topology unchanged"}
    return {"collection":"MVP_DRONE_MOD_CARGO","objects":objs,"attachments":att,"motion":motion,"extra":extra,"builder":("mvp.drone_cargo.v1.1_visual_rework_dark_patina" if patina else "mvp.drone_cargo.v1_faceted_rust_drum_ivory_cage")}


def build_frame_drone(inv,pal):
    col=G.collection("MVP_DRONE_MOD_FRAME"); put,objs=_put_collector(inv)
    # Blackened structural barrel under the ivory shells.
    put(G.lathe_solid("DRONE_FRAME_ChassisBarrel",[(-2.27,.92),(-2.23,1.10),(-2.10,1.175),(-1.74,1.18),(-1.58,1.13),(-1.08,1.12),(-.92,1.18),(-.15,1.18),(.04,1.10),(.25,1.02),(.37,.91),(.42,.72)],pal["gunmetal"],col,segments=112,location=(0,0,DZ)))
    # Internal structural beads / heavy ribs remain visible in gaps between armor modules.
    for i,(x,w,ri,ro,mk,ch) in enumerate([(-1.90,.105,1.09,1.235,"dark",.022),(-1.31,.10,1.09,1.225,"gunmetal",.022),(-.71,.105,1.085,1.225,"dark",.022),(-.16,.10,1.075,1.215,"gunmetal",.022),(.18,.095,1.02,1.14,"red_dark",.022)]):
        ob=G.chamfer_ring(f"DRONE_FRAME_BarrelBand_{i}",x,w,ri,ro,pal[mk],col,chamfer=ch,segments=112); ob.location=(0,0,DZ); put(ob)
    # Hero-defining brick-red outer collar with ivory lip and blackened inner seat.
    put(G.revolve_closed("DRONE_FRAME_RedOuterCollar",[(-2.43,1.19),(-2.43,1.32),(-2.365,1.395),(-2.17,1.412),(-2.035,1.375),(-1.96,1.30),(-1.975,1.18),(-2.095,1.122),(-2.30,1.135)],pal["red"],col,segments=144,location=(0,0,DZ)))
    lip=G.chamfer_ring("DRONE_FRAME_CollarIvoryFrontLip",-2.265,.105,1.332,1.426,pal["ivory"],col,chamfer=.027,segments=144); lip.location=(0,0,DZ); put(lip)
    inner=G.chamfer_ring("DRONE_FRAME_CollarDarkBoreLip",-2.345,.115,1.092,1.205,pal["gunmetal"],col,chamfer=.023,segments=128); inner.location=(0,0,DZ); put(inner)
    rear_hoop=G.chamfer_ring("DRONE_FRAME_RearCouplingHoop",.245,.155,.955,1.095,pal["silver"],col,chamfer=.03,segments=112); rear_hoop.location=(0,0,DZ); put(rear_hoop)
    # Large beveled ivory armor shells arranged around the dark chassis, with dark gaps and red painted stripes.
    shells=[
        ("FarTopShoulder",-28.0,-.78,1.30,.56,.205,1.247,"ivory"),
        ("NearTopShoulder",28.0,-.66,1.34,.55,.208,1.252,"ivory"),
        ("FarSideShell",-76.0,-.82,1.04,.505,.175,1.237,"ivory_alt"),
        ("NearSideShell",76.0,-.72,1.10,.52,.182,1.241,"ivory"),
        ("FarLowerShell",-128.0,-.55,.86,.49,.155,1.229,"gunmetal"),
        ("NearLowerShell",128.0,-.57,.86,.49,.155,1.229,"ivory_alt"),
    ]
    for i,(nm,deg,xc,length,width,thick,r,mk) in enumerate(shells):
        a=math.radians(deg); y=-r*math.sin(a); z=DZ+r*math.cos(a)
        ob=G.box(f"DRONE_FRAME_Armor_{i}_{nm}",(length,width,thick),(xc,y,z),pal[mk],col,rotation=(a,0,0),bevel=.088,bevel_segments=3); ob["shell_angle_deg"]=deg; put(ob)
        if mk.startswith("ivory"):
            # Red witness stripes on the outer cap, plus a dark narrow service-gap strip.
            r2=r+thick*.5+.014
            dy=width*.345*(-1 if i%2==0 else 1); off=_radial_local(deg,dy=dy,dz=0)
            # Center radial at slightly larger radius; dy is folded into world offset.
            rp=_world(deg,r2,xc+length*.08); put(G.box(f"DRONE_FRAME_RedStripe_{i}",(length*.38,.098,.028),(rp[0],rp[1]+off[1],rp[2]+off[2]),pal["red"],col,rotation=(a,0,0),bevel=.014,bevel_segments=2))
            rp2=_world(deg,r2,xc-length*.12); put(G.box(f"DRONE_FRAME_DarkServiceInset_{i}",(length*.22,.060,.022),(rp2[0],rp2[1]-off[1]*.55,rp2[2]-off[2]*.55),pal["dark"],col,rotation=(a,0,0),bevel=.012,bevel_segments=1))
    # Small raised ivory shoulder covers bridge the chassis toward the red collar.
    for i,(deg,xc,w) in enumerate([(-13.0,-1.62,.34),(13.0,-1.64,.33)]):
        a=math.radians(deg); r=1.224
        put(G.box(f"DRONE_FRAME_CollarShoulder_{i}",(.37,w,.15),(xc,-r*math.sin(a),DZ+r*math.cos(a)),pal["ivory"],col,rotation=(a,0,0),bevel=.060,bevel_segments=3))
        rp=_world(deg,r+.083,xc+.05); put(G.box(f"DRONE_FRAME_CollarShoulderAccent_{i}",(.16,.22,.022),(rp[0],rp[1]+_radial_local(deg,dy=.045)[1],rp[2]+_radial_local(deg,dy=.045)[2]),pal["gunmetal"],col,rotation=(a,0,0),bevel=.010,bevel_segments=1))
    # Sensor and tool-pod saddle mounts owned here; the other Skills supply housings.
    for i,deg in enumerate((-32.0,32.0)):
        a=math.radians(deg); r=1.34
        put(G.box(f"DRONE_FRAME_SensorSaddle_{i}",(.54,.36,.18),(-1.42,-r*math.sin(a),DZ+r*math.cos(a)),pal["gunmetal"],col,rotation=(a,0,0),bevel=.055,bevel_segments=2))
        put(G.box(f"DRONE_FRAME_SensorSaddleTrim_{i}",(.40,.25,.075),(-1.42,-(r+.10)*math.sin(a),DZ+(r+.10)*math.cos(a)),pal["steel"],col,rotation=(a,0,0),bevel=.032,bevel_segments=2))
    for i,(deg,xc) in enumerate([(-112.0,-1.68),(82.0,-.42)]):
        a=math.radians(deg); r=1.38
        put(G.box(f"DRONE_FRAME_ToolSaddle_{i}",(.66,.34,.17),(xc,-r*math.sin(a),DZ+r*math.cos(a)),pal["gunmetal"],col,rotation=(a,0,0),bevel=.055,bevel_segments=2))
    # Dark cable bundles running from top shoulders into mid-frame.
    for i,deg in enumerate((-42.0,38.0)):
        pts=[]
        for x,r,dd in [(-1.18,1.34,0),(-.98,1.365,deg*.002),(-.76,1.32,deg*.004),(-.53,1.265,deg*.006),(-.29,1.205,deg*.010)]:
            p=_world(deg+math.degrees(dd),r,x); pts.append(p)
        put(V1._tube_mesh(f"DRONE_FRAME_CableHarness_{i}",pts,.035,pal["rubber"],col,sides=12))
    att=[{"id":"FRAME_AXIS","kind":"longitudinal_axis","origin_world_m":[0,0,DZ],"axis":[1,0,0]},{"id":"FRAME_COLLAR_BORE","kind":"front_hatch_seat","world_design_m":[-2.345,0,DZ],"inner_radius_m_design":1.095},{"id":"FRAME_SENSOR_SADDLES","kind":"twin_upper_hardpoints","angles_deg":[-32,32]},{"id":"FRAME_TOOL_SADDLES","kind":"port_laser_and_starboard_engine_hardpoints","angles_deg":[-112,82]}]
    motion={"role":"fixed_chassis_with_red_collar","mode":"FIXED","independent_dof":[],"state":"RIGID_STATIC"}
    extra={"qa_evidence":{"ivory_armor_shells":6,"red_outer_collar":True,"dark_chassis_barrel":True,"sensor_saddles":2,"tool_saddles":2,"cable_bundles":2}}
    return {"collection":"MVP_DRONE_MOD_FRAME","objects":objs,"attachments":att,"motion":motion,"extra":extra,"builder":"mvp.drone_frame.v1_red_collar_ivory_shells_chassis"}


def build_hatch_drone(inv,pal):
    col=G.collection("MVP_DRONE_MOD_HATCH"); put,objs=_put_collector(inv)
    # Deep bronze pressure door and concentric machined rings.
    put(G.lathe_solid("DRONE_HATCH_BronzeDoorDisc",[(-2.575,.14),(-2.568,.44),(-2.545,.68),(-2.49,.884),(-2.39,.995),(-2.26,1.055),(-2.145,1.035),(-2.10,.965)],pal["bronze"],col,segments=128,location=(0,0,DZ)))
    rings=[
        ("OuterGunmetalRing",-2.485,.943,.054,"gunmetal"),("WornBronzeRaisedRing",-2.528,.792,.040,"bronze_light"),
        ("InnerDarkPressureRing",-2.549,.625,.036,"dark"),("InnerSteelWitnessRing",-2.554,.485,.023,"steel"),
        ("InnerBronzeCoilSeal",-2.526,.345,.020,"copper"),
    ]
    for i,(nm,x,r,minor,mk) in enumerate(rings):
        put(G.torus_x("DRONE_HATCH_"+nm,x,r,minor,pal[mk],col,segments=128 if r>.6 else 96,tube_segments=10 if r>.5 else 8,location=(0,0,DZ)))
    # Stepped central lock hub, forward nose and radial iris bars.
    put(G.lathe_solid("DRONE_HATCH_LockHub",[(-2.735,.035),(-2.72,.135),(-2.675,.225),(-2.61,.278),(-2.545,.29),(-2.50,.24),(-2.47,.15)],pal["gunmetal"],col,segments=72,location=(0,0,DZ)))
    put(G.lathe_solid("DRONE_HATCH_HubCap",[(-2.765,.020),(-2.754,.085),(-2.728,.105),(-2.705,.092),(-2.698,.065)],pal["bronze_light"],col,segments=48,location=(0,0,DZ)))
    put(G.torus_x("DRONE_HATCH_HubCopperCollar",-2.66,.245,.018,pal["copper"],col,segments=80,tube_segments=8,location=(0,0,DZ)))
    for i in range(6):
        deg=i*60.0+30.0; a=math.radians(deg); r=.418
        put(G.box(f"DRONE_HATCH_IrisBar_{i}",(.105,.072,.275),(-2.574,-r*math.sin(a),DZ+r*math.cos(a)),pal["steel"] if i%2 else pal["gunmetal"],col,rotation=(a,0,0),bevel=.022,bevel_segments=2))
        put(G.box(f"DRONE_HATCH_IrisPad_{i}",(.072,.12,.085),(-2.59,-.61*math.sin(a),DZ+.61*math.cos(a)),pal["dark"],col,rotation=(a,0,0),bevel=.020,bevel_segments=2))
    # Fastener circle on aged bronze face.
    for i in range(16):
        deg=i*22.5+11.25; a=math.radians(deg); r=1.035
        put(G.lathe_solid(f"DRONE_HATCH_FaceBolt_{i:02d}",[(-.055,.038),(-.028,.055),(.020,.055),(.050,.036)],pal["steel"] if i%3 else pal["bronze_light"],col,segments=10,location=(-2.425,-r*math.sin(a),DZ+r*math.cos(a)),rotation=(0,0,0),smooth=False))
    # Four chunky radial clamps: gunmetal jaw underbody, warm ivory armor cover, red stripe and steel jaw block.
    for i,deg in enumerate((0.0,90.0,180.0,270.0)):
        a=math.radians(deg); prefix=f"DRONE_HATCH_Clamp_{i}"
        def at(r): return (-r*math.sin(a), DZ+r*math.cos(a))
        y,z=at(.98)
        put(G.box(prefix+"_GunmetalUnderjaw",(.27,.39,.66),(-2.565,y,z),pal["gunmetal"],col,rotation=(a,0,0),bevel=.090,bevel_segments=3))
        y,z=at(1.155)
        put(G.box(prefix+"_IvoryArmorCover",(.30,.345,.34),(-2.60,y,z),pal["ivory"],col,rotation=(a,0,0),bevel=.082,bevel_segments=3))
        y,z=at(1.315)
        put(G.box(prefix+"_OxideRedBand",(.285,.30,.065),(-2.63,y,z),pal["red"],col,rotation=(a,0,0),bevel=.032,bevel_segments=2))
        y,z=at(.715)
        put(G.box(prefix+"_SteelInnerJaw",(.235,.265,.215),(-2.62,y,z),pal["bronze_light"] if i in (0,1) else pal["gunmetal"],col,rotation=(a,0,0),bevel=.060,bevel_segments=2))
        y,z=at(.87)
        put(G.box(prefix+"_DarkGroove",(.31,.365,.065),(-2.64,y,z),pal["dark"],col,rotation=(a,0,0),bevel=.024,bevel_segments=2))
        y,z=at(1.173)
        put(G.box(prefix+"_AmberStatus",(.105,.15,.025),(-2.786,y,z),pal["amberpaint"],col,rotation=(a,0,0),bevel=.012,bevel_segments=1))
        # Pivot bosses on outer shell.
        for k,dx in enumerate((-.185,.185)):
            y,z=at(1.166); dy=.145 if k==0 else -.145; oz=_radial_local(deg,dy=dy)
            put(G.lathe_solid(prefix+f"_PivotBolt_{k}",[(-.045,.040),(-.020,.060),(.030,.060),(.055,.035)],pal["steel"],col,segments=12,location=(-2.585+dx,y+oz[1],z+oz[2]),rotation=(0,math.pi/2,0),smooth=False))
    att=[{"id":"HATCH_AXIS","kind":"front_door_axis_inferred","origin_world_m":[0,0,DZ],"axis":[1,0,0],"frontmost_x_m_design":-2.79},{"id":"HATCH_LOCK_HUB","kind":"central_mechanism","world_design_m":[-2.73,0,DZ]},{"id":"HATCH_CLAMP_ANGLES","kind":"four_radial_clamps","degrees_from_top_toward_negative_y":[0,90,180,270]}]
    motion={"role":"inferred_front_hatch_and_clamp_hardware","mode":"FIXED_STATIC_DISPLAY","hatch_opening_simulated":False,"clamp_articulation_simulated":False,"independent_dof":[],"state":"RIGID_HYPOTHESIS_NOT_RIGGED"}
    extra={"qa_evidence":{"concentric_torus_rings":len(rings),"radial_clamps":4,"face_fasteners":16,"iris_bars":6,"central_hub":True,"frontmost_x_m_design":-2.79}}
    return {"collection":"MVP_DRONE_MOD_HATCH","objects":objs,"attachments":att,"motion":motion,"extra":extra,"builder":"mvp.drone_hatch.v1_bronze_door_concentric_rings_four_clamps"}


def build_sensors_drone(inv,pal):
    col=G.collection("MVP_DRONE_MOD_SENSORS"); put,objs=_put_collector(inv)
    lens_centres=[]; amb_strips=0
    actions=list((inv.get("inputs",{}).get("params",{}).get("visual_rework") or {}).get("actions",[]))
    rich="drone_sensors_lens_richness_pass_v1" in actions
    if rich:
        bs=next(n for n in pal["amber"].node_tree.nodes if n.type=="BSDF_PRINCIPLED"); bs.inputs["Base Color"].default_value=(.43,.155,.016,1.0); bs.inputs["Emission Color"].default_value=(1.0,.32,.022,1.0); bs.inputs["Emission Strength"].default_value=4.3
        bs=next(n for n in pal["amberpaint"].node_tree.nodes if n.type=="BSDF_PRINCIPLED"); bs.inputs["Emission Color"].default_value=(1.0,.30,.022,1.0); bs.inputs["Emission Strength"].default_value=1.25
    for pi,deg in enumerate((-32.0,32.0)):
        prefix=f"DRONE_SENSOR_{'Far' if pi==0 else 'Near'}_TriLens"
        a=math.radians(deg); xc=-1.42; r=1.48
        def at(rr,x=xc): return (-rr*math.sin(a),DZ+rr*math.cos(a))
        # Black mounting neck and gunmetal underbody behind the ivory armor cap.
        y,z=at(1.365); put(G.box(prefix+"_MountNeck",(.52,.39,.26),(xc,y,z),pal["gunmetal"],col,rotation=(a,0,0),bevel=.070,bevel_segments=3))
        y,z=at(1.470); put(G.box(prefix+"_GunmetalUnderbody",(.865,.715,.400),(xc,y,z),pal["gunmetal"],col,rotation=(a,0,0),bevel=.115,bevel_segments=3))
        y,z=at(1.550); put(G.box(prefix+"_IvoryCap",(.795,.655,.400),(xc,y,z),pal["ivory"],col,rotation=(a,0,0),bevel=.105,bevel_segments=3))
        # Forward dark bezel plate, red rear collar band and dark cooling ribs.
        y,z=at(1.55); put(G.box(prefix+"_FrontBezel",(.108,.585,.300),(xc-.405,y,z),pal["gunmetal"],col,rotation=(a,0,0),bevel=.060,bevel_segments=3))
        y,z=at(1.565); put(G.box(prefix+"_RearRedBand",(.105,.59,.380),(xc+.33,y,z),pal["red"],col,rotation=(a,0,0),bevel=.040,bevel_segments=2))
        for k,dx in enumerate((-.245,-.12,.035)):
            y,z=at(1.757)
            put(G.box(prefix+f"_TopDarkRib_{k}",(.075,.405,.027),(xc+dx,y,z),pal["dark"],col,rotation=(a,0,0),bevel=.017,bevel_segments=1))
        # Three round warm-amber lenses per pod, each with layered dark bezel and emissive glass.
        for li,(dy,dz) in enumerate([(-.185,-.050),(.185,-.050),(0.0,.095)]):
            y,z=at(1.550)
            y+=dy*math.cos(a)-dz*math.sin(a); z+=dy*math.sin(a)+dz*math.cos(a)
            put(G.lathe_solid(prefix+f"_LensBezel_{li}",[(-.070,.062),(-.050,.100),(.030,.100),(.060,.078)],pal["dark"] if li!=1 else pal["gunmetal"],col,segments=28,location=(xc-.412,y,z),rotation=(0,0,0)))
            put(G.torus_x(prefix+f"_LensTrim_{li}",xc-.477,.078,.012,pal["steel"],col,segments=28,tube_segments=8,location=(0,y,z)))
            put(G.lathe_solid(prefix+f"_AmberLens_{li}",[(-.092,.038),(-.082,.065),(-.052,.072),(-.030,.059)],pal["amber"],col,segments=28,location=(xc-.426,y,z),rotation=(0,0,0)))
            lens_centres.append([round(xc-.492,5),round(y,5),round(z,5)])
        # Warm status strips on top surface and small red indicator at rear outer corner.
        for si,dx in enumerate((-.245,.035)):
            y,z=at(1.768); dy=-.235 if si==0 else .245; oz=_radial_local(deg,dy=dy)
            put(G.box(prefix+f"_AmberStatusStrip_{si}",(.185,.064,.023),(xc+dx,y+oz[1],z+oz[2]),pal["amberpaint"],col,rotation=(a,0,0),bevel=.018,bevel_segments=2)); amb_strips+=1
        # Two black ribbed cable loops dropping from the outer/rear pod into the mid-frame.
        for ci in range(2):
            pts=[]
            for j,(dx,rr,off) in enumerate([(.34,1.47,.035), (.48,1.405,.042), (.62,1.34,.035), (.79,1.29,.025), (.96,1.20,.018)]):
                ox=dx+(ci*.045); p=_world(deg,rr,xc+ox); tang=_radial_local(deg,dy=(ci*2-1)*(.11+.012*j))
                pts.append((p[0],p[1]+tang[1],p[2]+tang[2]))
            put(V1._tube_mesh(prefix+f"_CableLoop_{ci}",pts,.032 if ci==0 else .024,pal["rubber"],col,sides=12))
    att=[]
    for i,p in enumerate(lens_centres): att.append({"id":f"AMBER_LENS_{i:02d}","kind":"warm_amber_round_sensor_lens","world_design_m":p,"purpose":"observed three-lens cluster per pod"})
    motion={"role":"inferred_gimballed_sensor_pod_hypothesis","mode":"FIXED_STATIC_DISPLAY","gimbal_simulated":False,"independent_dof":[],"state":"RIGID_NOT_RIGGED"}
    extra={"qa_evidence":{"sensor_pods":2,"amber_lenses":len(lens_centres),"amber_status_strips":amb_strips,"pod_angles_deg":[-32,32],"cable_loops":4}}
    if rich:
        extra["qa_evidence"]["visual_rework"]={"action":"drone_sensors_lens_richness_pass_v1","change":"richer golden-amber emission color and lower clipping; six lenses retained"}
    return {"collection":"MVP_DRONE_MOD_SENSORS","objects":objs,"attachments":att,"motion":motion,"extra":extra,"builder":("mvp.drone_sensors.v1.1_visual_rework_rich_golden_lenses" if rich else "mvp.drone_sensors.v1_twin_ivory_triple_amber_lens_pods")}


def build_emitters_drone(inv,pal):
    col=G.collection("MVP_DRONE_MOD_EMITTERS"); put,objs=_put_collector(inv)
    attachments=[]; stats={"tool_pods":2,"laser_apertures":1,"engine_glow_vents":0}
    actions=list((inv.get("inputs",{}).get("params",{}).get("visual_rework") or {}).get("actions",[]))
    rich="drone_tool_emissive_pass_v1" in actions
    if rich:
        bs=next(n for n in pal["engine"].node_tree.nodes if n.type=="BSDF_PRINCIPLED"); bs.inputs["Base Color"].default_value=(.42,.065,.007,1.0); bs.inputs["Emission Color"].default_value=(1.0,.12,.012,1.0); bs.inputs["Emission Strength"].default_value=3.8
        bs=next(n for n in pal["violet"].node_tree.nodes if n.type=="BSDF_PRINCIPLED"); bs.inputs["Base Color"].default_value=(.028,.020,.17,1.0); bs.inputs["Emission Color"].default_value=(.18,.11,1.0,1.0); bs.inputs["Emission Strength"].default_value=3.7
        bs=next(n for n in pal["amberpaint"].node_tree.nodes if n.type=="BSDF_PRINCIPLED"); bs.inputs["Base Color"].default_value=(.52,.17,.018,1.0); bs.inputs["Emission Color"].default_value=(1.0,.28,.018,1.0); bs.inputs["Emission Strength"].default_value=1.3
    specs=[("LaserPort",-112.0,-1.68,.82,.50,.34,"laser"),("EngineStarboard",82.0,-.42,.98,.66,.355,"engine")]
    for pi,(nm,deg,xc,xlen,width,thick,kind) in enumerate(specs):
        a=math.radians(deg); prefix="DRONE_TOOL_"+nm
        def at(rr,x=xc): return (-rr*math.sin(a),DZ+rr*math.cos(a))
        # Blackened chassis saddle below the ivory shell.
        y,z=at(1.485); put(G.box(prefix+"_Underbody",(xlen+.075,width+.068,.405),(xc,y,z),pal["gunmetal"],col,rotation=(a,0,0),bevel=.095,bevel_segments=3))
        y,z=at(1.635); put(G.box(prefix+"_IvoryArmorShell",(xlen,width,thick),(xc,y,z),pal["ivory"],col,rotation=(a,0,0),bevel=.092,bevel_segments=3))
        # Rear/reduced grey cover plate and red belt stripes.
        y,z=at(1.64); put(G.box(prefix+"_RearCoverPlate",(xlen*.29,width*.92,thick*.92),(xc+xlen*.325,y,z),pal["ivory_alt"],col,rotation=(a,0,0),bevel=.070,bevel_segments=3))
        for si,dx in enumerate((xlen*.145, xlen*.34)):
            y,z=at(1.639+thick*.5+.012)
            put(G.box(prefix+f"_OxideRedTrim_{si}",(.105,width*.885,.030),(xc+dx,y,z),pal["red"],col,rotation=(a,0,0),bevel=.023,bevel_segments=2))
        # Outer-surface dark cooling ribs + warm amber status markers.
        for k,dx in enumerate((-xlen*.31,-xlen*.205,-xlen*.10)):
            y,z=at(1.639+thick*.5+.018)
            put(G.box(prefix+f"_DarkVentRib_{k}",(.072,width*.48,.030),(xc+dx,y,z),pal["gunmetal"],col,rotation=(a,0,0),bevel=.018,bevel_segments=1))
        for k,(dx,dy) in enumerate([(-xlen*.285,width*.34),(xlen*.04,-width*.34)]):
            y,z=at(1.639+thick*.5+.020)
            oz=_radial_local(deg,dy=dy)
            put(G.box(prefix+f"_AmberStatusBar_{k}",(.20,.070,.026),(xc+dx,y+oz[1],z+oz[2]),pal["amberpaint"],col,rotation=(a,0,0),bevel=.020,bevel_segments=2)); stats["amber_status_bars"]=stats.get("amber_status_bars",0)+1
        xfront=xc-xlen*.5
        if kind=="laser":
            # Layered round gunmetal barrel behind a square dark instrument bezel, with cool violet glass and steel trim.
            y,z=at(1.635)
            put(G.lathe_solid(prefix+"_LaserBarrel",[(-.010,.17),(-.085,.19),(-.135,.19),(-.205,.165),(-.245,.145),(-.265,.125)],pal["gunmetal"],col,segments=48,location=(xfront+.025,y,z),rotation=(0,0,0)))
            put(G.torus_x(prefix+"_LaserBarrelRing",xfront-.17,.184,.020,pal["steel"],col,segments=48,tube_segments=8,location=(0,y,z)))
            put(G.box(prefix+"_LaserInstrumentBezel",(.085,.39,.315),(xfront-.245,y,z),pal["dark"],col,rotation=(a,0,0),bevel=.060,bevel_segments=3))
            y,z=at(1.635); put(G.box(prefix+"_MiningLaserVioletGlass",(.038,.265,.178),(xfront-.298,y,z),pal["violet"],col,rotation=(a,0,0),bevel=.050,bevel_segments=3))
            put(G.box(prefix+"_LaserGlassSlit",(.022,.150,.032),(xfront-.321,y,z),pal["glass_dark"],col,rotation=(a,0,0),bevel=.015,bevel_segments=2))
            # Amber bars flanking mining-laser bezel like status strips in the labelled hero pod.
            for k,dy in enumerate((-.215,.215)):
                y,z=at(1.635); oz=_radial_local(deg,dy=dy,dz=.075)
                put(G.box(prefix+f"_LaserAmberBar_{k}",(.030,.058,.106),(xfront-.225,y+oz[1],z+oz[2]),pal["amber"],col,rotation=(a,0,0),bevel=.014,bevel_segments=2))
            attachments.append({"id":"MINING_LASER_APERTURE","kind":"cool_blue_violet_emissive_lens","world_design_m":[xfront-.298,y,z],"note":"visual design cue; no beam or weapon simulation"})
        else:
            # Larger engine-side housing with orange hot vents and rear glow ring.
            y,z=at(1.64)
            for k,(dx,dy,w,h) in enumerate([(-.075,-.145,.245,.086),(.155,.145,.265,.096),(.25,-.11,.085,.165)]):
                y,z=at(1.64+thick*.5+.024); oz=_radial_local(deg,dy=dy)
                put(G.box(prefix+f"_EngineDarkVentFrame_{k}",(w+.060,h+.060,.034),(xc+dx,y+oz[1],z+oz[2]),pal["dark"],col,rotation=(a,0,0),bevel=.026,bevel_segments=2))
                put(G.box(prefix+f"_EngineOrangeGlow_{k}",(w,h,.024),(xc+dx,y+oz[1]+_radial_local(deg,dz=.025)[1],z+oz[2]+_radial_local(deg,dz=.025)[2]),pal["engine"],col,rotation=(a,0,0),bevel=.022,bevel_segments=2)); stats["engine_glow_vents"]+=1
            rear=xc+xlen*.5
            y,z=at(1.635)
            put(G.lathe_solid(prefix+"_EngineNozzleHardware",[(-.02,.145),(.055,.172),(.14,.178),(.205,.205),(.235,.20)],pal["gunmetal"],col,segments=48,location=(rear,y,z),rotation=(0,0,0)))
            put(G.torus_x(prefix+"_EngineOrangeGlowRing",rear+.235,.192,.036,pal["engine"],col,segments=56,tube_segments=10,location=(0,y,z)))
            attachments.append({"id":"ENGINE_HOT_VENT_SIDE","kind":"hot_orange_emissive_vents","world_design_m":[xc,y,z],"note":"visual design cue; no thrust/thermal simulation"})
    motion={"role":"fixed_vision_shape_tool_pod_housings","mode":"FIXED_STATIC_DISPLAY","laser_or_engine_simulated":False,"independent_dof":[],"state":"RIGID_STATIC"}
    extra={"qa_evidence":stats,"functional_interpretation":"port blue-violet aperture = labelled mining laser; starboard larger ivory housing + orange vents/nozzle = labelled engine; visual only"}
    if rich:
        extra["qa_evidence"]["visual_rework"]={"action":"drone_tool_emissive_pass_v1","change":"richer saturated violet laser glass, hot-orange engine glow and amber status strips; no topology change"}
    return {"collection":"MVP_DRONE_MOD_EMITTERS","objects":objs,"attachments":attachments,"motion":motion,"extra":extra,"builder":("mvp.drone_emitters.v1.1_visual_rework_rich_color_emissives" if rich else "mvp.drone_emitters.v1_port_violet_laser_starboard_orange_engine")}


def build_antennae_drone(inv,pal):
    col=G.collection("MVP_DRONE_MOD_ANTENNAE"); put,objs=_put_collector(inv)
    tips=[]; roots=[]
    for i,deg in enumerate((45.0,135.0,225.0,315.0)):
        a=math.radians(deg); prefix=f"DRONE_ANTENNA_Boom_{i}"
        # Root gimbal housing sits slightly outside armor, behind the red front lip.
        xroot=-.92; rroot=1.285
        py=-rroot*math.sin(a); pz=DZ+rroot*math.cos(a)
        radial=Vector((0.0,-math.sin(a),math.cos(a))); rakar=Vector((.22,0,0))
        # Forward sweep on the far-lower boom keeps its amber tip visible beyond the ring silhouette in the hero view.
        if abs(deg-225.0)<.01: rakar=Vector((-.32,0,0))
        direction=(radial+rakar).normalized()
        root_center=Vector((xroot,py,pz)); roots.append(list(root_center))
        # Stacked stepped bronze/gunmetal gimbal drums oriented along boom direction.
        rrot=tuple(direction.to_track_quat("X","Z").to_euler())
        put(G.lathe_solid(prefix+"_GimbalBase",[(-.14,.070),(-.13,.108),(-.045,.118),(.025,.108),(.09,.082),(.145,.058),(.19,.045)],pal["gunmetal"],col,segments=32,location=tuple(root_center+direction*.045),rotation=rrot))
        # Torus orientation helper cannot accept rotation, use a small closed lathed bronze collar along the boom instead.
        put(G.lathe_solid(prefix+"_GimbalBronzeCollar",[(-.155,.092),(-.145,.118),(-.095,.118),(-.082,.103)],pal["bronze_light"],col,segments=32,location=tuple(root_center+direction*.04),rotation=rrot))
        put(G.lathe_solid(prefix+"_GimbalSteelPin",[(.185,.036),(.215,.045),(.245,.037),(.265,.025)],pal["steel"],col,segments=20,location=tuple(root_center+direction*.04),rotation=rrot))
        # Long tapered dark bronze/gunmetal rod with a subtle mid stiffener.
        start=root_center+direction*.205; end=root_center+direction*1.98
        put(_rod(prefix+"_TaperedRod",start,end,.026,.014,pal["gunmetal"],col,segments=14,mid_bulge=.0035))
        put(_rod(prefix+"_DarkBronzeTipSleeve",start+direction*1.60,start+direction*1.86,.034,.027,pal["bronze_light"],col,segments=16))
        # Small amber emissive capsule at the far tip, with a dark retaining ring.
        tip_start=start+direction*1.875; tip_end=start+direction*2.045
        put(_rod(prefix+"_AmberTip",tip_start,tip_end,.047,.036,pal["amber"],col,segments=20,mid_bulge=.012))
        put(_rod(prefix+"_TipRetainer",start+direction*1.845,start+direction*1.905,.054,.048,pal["dark"],col,segments=18))
        tips.append([round(v,6) for v in tip_end])
    att=[{"id":f"ANTENNA_ROOT_{i}","kind":"inferred_gimbal_mount","world_design_m":[round(v,5) for v in roots[i]]} for i in range(4)]
    att += [{"id":f"AMBER_BOOM_TIP_{i}","kind":"warm_amber_emissive_tip","world_design_m":tips[i]} for i in range(4)]
    motion={"role":"inferred_four_radial_sensor_booms","mode":"FIXED_STATIC_DISPLAY","gimbal_or_antenna_deployment_simulated":False,"independent_dof":[],"state":"RIGID_NOT_RIGGED"}
    extra={"qa_evidence":{"antenna_booms":4,"amber_emissive_tips":4,"pattern_degrees_from_top_toward_negative_y":[45,135,225,315],"root_radius_m_design":1.285,"boom_design_length_m":2.095,"tip_centres":tips}}
    return {"collection":"MVP_DRONE_MOD_ANTENNAE","objects":objs,"attachments":att,"motion":motion,"extra":extra,"builder":"mvp.drone_antennae.v1_four_staggered_dark_booms_amber_tips"}


BUILDERS={
    "mvp.drone_cargo":build_cargo_drone,
    "mvp.drone_frame":build_frame_drone,
    "mvp.drone_hatch":build_hatch_drone,
    "mvp.drone_sensors":build_sensors_drone,
    "mvp.drone_emitters":build_emitters_drone,
    "mvp.drone_antennae":build_antennae_drone,
}
SKILL_VERSIONS={k:"1.0.0" for k in BUILDERS}
WORKER_SCRIPTS={k:"workers/worker_"+k.split(".")[-1]+".py" for k in BUILDERS}


def run(skill_id):
    if skill_id not in BUILDERS: raise ValueError("unknown drone modeling worker "+str(skill_id))
    t0=time.perf_counter(); inv,out=WS.prepare_paths(); WS.validate_invocation_base(inv,skill_id)
    WS.reset_scene("MVP_DRONE_WORKER_"+skill_id.replace(".","_"))
    pal=palette_drone(); built=BUILDERS[skill_id](inv,pal)
    extra=dict(built.get("extra") or {})
    module=WS.write_module(out,invocation=inv,skill_id=skill_id,skill_version=SKILL_VERSIONS[skill_id],module_id=inv["target"]["module_id"],
        collection_name=built["collection"],objects=built["objects"],attachments=built["attachments"],motion_binding=built["motion"],
        assumptions=_assumptions(),builder_name=built["builder"],extra_fields=extra,worker_script=WORKER_SCRIPTS[skill_id])
    WS.report_done(out,module,t0)
