"""Assembly Skill worker: consumes accepted immutable module .blends, creates final .blend + preview."""
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import math
import sys
import time

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "src"))
from ai3d_dsh_mvp.worker_support import G, ROOT, Z0, bpy, Vector, palette as mvp_palette
from ai3d_blender import render as RD, materials as M


def sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for b in iter(lambda:f.read(1<<20), b""): h.update(b)
    return h.hexdigest()


def main():
    t0=time.perf_counter()
    args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    ap=argparse.ArgumentParser(); ap.add_argument("--request",required=True); ap.add_argument("--out",required=True); a=ap.parse_args(args)
    out=Path(a.out)
    if out.exists() and any(p.name != "assembly_request.json" for p in out.iterdir()): raise FileExistsError("assembly output dir already populated")
    out.mkdir(parents=True,exist_ok=True)
    req=json.loads(Path(a.request).read_text(encoding="utf-8"))
    rework_actions=list(req.get("visual_rework_actions") or [])
    contrast_pass="lighting_contrast_pass_v1" in rework_actions
    for obj in list(bpy.data.objects): bpy.data.objects.remove(obj,do_unlink=True)
    for col in list(bpy.data.collections): bpy.data.collections.remove(col)
    scene=bpy.context.scene; scene.name="AI3D_DSH_MVP_Assembly"
    scene.unit_settings.system="METRIC"; scene.unit_settings.scale_length=1.0
    loaded=[]; rotor_members=[]; records=[]; blade_template=None; blade_col=None; blade_count=0
    for item in req["modules"]:
        manifest_path=Path(item["manifest_path"]); manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
        blend=manifest_path.parent/manifest["geometry"]["blend"]
        if not blend.is_file(): raise FileNotFoundError(str(blend))
        if sha(blend)!=manifest["geometry"]["sha256"]: raise ValueError("accepted module hash mismatch before append: "+item["module_id"])
        module_id=manifest["module_id"]; skill_id=manifest["skill"]["id"]; version=manifest["version"]
        col=G.collection("MODULE_"+module_id.upper().replace(".","_"))
        with bpy.data.libraries.load(str(blend),link=False) as (data_from,data_to):
            data_to.objects=list(data_from.objects)
        mod_objs=[]
        for obj in data_to.objects:
            if obj is None: continue
            if obj.name not in col.objects: col.objects.link(obj)
            obj["ai3d_source_module"]=module_id; obj["ai3d_source_skill"]=skill_id; obj["ai3d_source_version"]=version; obj["ai3d_source_sha256"]=manifest["geometry"]["sha256"]
            loaded.append(obj); mod_objs.append(obj)
            if manifest["motion_binding"].get("mode")=="RIGID_ROTATE": rotor_members.append(obj)
            if skill_id=="mvp.blade_master":
                blade_template=obj; blade_col=col; blade_count=1
        records.append({"module_id":module_id,"skill_id":skill_id,"version":version,"blend":str(blend),"blend_sha256":manifest["geometry"]["sha256"],"module_json_sha256":sha(manifest_path),"appended_objects":len(mod_objs),"qa_report_artifact":item.get("qa_report_artifact")})
        del data_to, data_from
    if blade_template is None: raise ValueError("binding mvp.blade_master module missing from assembly request")
    nominal=30
    for i in range(1,nominal):
        ang=2*math.pi*i/nominal
        inst=bpy.data.objects.new(f"MVP_BLADE_INSTANCE_{i:02d}",blade_template.data)
        blade_col.objects.link(inst)
        inst.location=blade_template.location.copy()
        inst.rotation_mode="XYZ"; inst.rotation_euler=(ang,0.0,0.0)
        inst["ai3d_source_module"]="r2.front.rotor.blade.master"; inst["ai3d_source_skill"]="mvp.blade_master"; inst["ai3d_source_version"]=blade_template["ai3d_source_version"]; inst["ai3d_source_sha256"]=blade_template["ai3d_source_sha256"]; inst["ai3d_instance_index"]=i
        loaded.append(inst); rotor_members.append(inst); blade_count+=1
    bpy.context.view_layer.update()
    ctrl_col=G.collection("ASSEMBLY_ROTOR_CONTROL")
    ctrl=bpy.data.objects.new("CTRL_R2_FRONT_ROTOR_MAIN_X",None); ctrl_col.objects.link(ctrl); ctrl.empty_display_type="ARROWS"; ctrl.empty_display_size=.72; ctrl.location=(0.0,0.0,Z0); ctrl.rotation_mode="XYZ"
    ctrl["motion_role"]="RIGID_ROTOR_HYPOTHESIS"; ctrl["axis_local"]="X"; ctrl["state"]="INFERRED_NEEDS_REVIEW_NOT_OPERATIONALLY_CERTIFIED"
    bpy.context.view_layer.update()
    for obj in rotor_members:
        mw=obj.matrix_world.copy(); obj.parent=ctrl; obj.matrix_world=mw
    bpy.context.view_layer.update()
    # Optional geometric rotation smoke on actual hierarchy; reset to rest.
    probe_obj=next((o for o in rotor_members if o.name.startswith("MVP_ROTOR_HubBody")),rotor_members[0])
    before=(probe_obj.matrix_world @ Vector((0.0,0.45,0.0))).copy()
    ctrl.rotation_euler=(math.radians(12),0.0,0.0); bpy.context.view_layer.update()
    after=probe_obj.matrix_world @ Vector((0.0,0.45,0.0)); moved_m=float((after-before).length)
    ctrl.rotation_euler=(0.0,0.0,0.0); bpy.context.view_layer.update()
    reset_err=float(((probe_obj.matrix_world @ Vector((0.0,0.45,0.0)))-before).length)
    # Review stage is not part of model modules. It recreates the cool workshop palette and warm practical accents.
    stage=G.collection("STAGE_REVIEW")
    pal=mvp_palette()
    G.box("STAGE_Floor",(42,38,.10),(0,0,-.055),pal["floor"],stage,bevel=0)
    G.box("STAGE_BackWall",(34,.24,9.5),(0,6.0,3.4),pal["wall"],stage,bevel=.03)
    # Deep background pilasters and overhead gantry beams give the dark-blue industrial hall structure.
    for i,(x,y,z,sx,sy,sz,mk) in enumerate([
        (-8.2,4.7,2.6,.38,.44,5.3,"wall"),(-4.4,5.15,2.65,.30,.36,5.4,"cast"),(-.6,5.20,2.65,.30,.36,5.4,"wall"),(3.3,5.05,2.65,.32,.38,5.4,"cast"),(7.4,4.5,2.6,.42,.46,5.3,"wall"),
        (-5.8,4.85,5.08,7.8,.36,.25,"dark"),(1.6,4.9,5.15,6.8,.38,.24,"dark"),(7.0,4.4,5.05,3.8,.42,.24,"dark"),
        (-6.9,5.75,1.35,2.1,.16,2.55,"paint"),(5.8,5.75,1.42,2.7,.16,2.7,"paint"),
    ]):
        G.box(f"STAGE_Gantry_{i}",(sx,sy,sz),(x,y,z),pal[mk],stage,bevel=.04,bevel_segments=2)
    # Cool emissive overhead luminaires are visible in the upper background like the reference's factory ceiling.
    for i,(x,y,z,w,l,rz,rx) in enumerate([(-3.1,2.25,4.43,4.3,.24,-.08,-.08),(1.9,2.7,4.56,3.4,.22,.04,-.06),(5.55,2.25,4.38,2.8,.18,.12,-.08)]):
        G.box(f"STAGE_CoolCeilingLuminaire_{i}",(w,l,.065),(x,y,z),pal["cool"],stage,rotation=(rx,0,rz),bevel=.025,bevel_segments=2)
        G.box(f"STAGE_LuminaireHousing_{i}",(w+.16,l+.16,.075),(x,y+.025,z+.070),pal["dark"],stage,rotation=(rx,0,rz),bevel=.025,bevel_segments=2)
    # Small warm practicals low in the background create amber contrast/bokeh without changing model materials.
    G.box("STAGE_WarmPractice_Left",(.76,.10,.105),(-6.4,4.95,1.30),pal["amber"],stage,rotation=(0,0,.10),bevel=.035,bevel_segments=2)
    G.box("STAGE_WarmPractice_Right",(.92,.09,.11),(5.35,4.85,1.62),pal["amber"],stage,rotation=(0,0,-.16),bevel=.035,bevel_segments=2)
    G.box("STAGE_WarmPractice_Back",(.52,.08,.085),(-2.15,5.55,2.65),pal["amberpaint"],stage,rotation=(0,0,.05),bevel=.03,bevel_segments=2)
    RD.dark_studio_world(color=(.010,.018,.032),strength=(.155 if contrast_pass else .14))
    light_specs=[
        (-4.6,-5.8,5.35,750,(.78,.89,1.0),5.2),   # large cool key from front upper left
        (5.0,-4.0,3.9,500,(.58,.77,1.0),4.2),     # blue rim on rear drum / right harness
        (1.6,3.0,6.0,470,(.56,.76,1.0),3.6),      # top rear separator
        (-1.2,-.2,7.0,300,(.83,.91,1.0),4.8),     # soft top fill
        (-3.1,1.2,2.5,75,(.55,.72,1.0),2.2),      # cool-blue side kicker; amber practicals are emissive fixtures only
        (-8.8,-5.0,2.5,360,(.78,.88,1.0),3.4),    # low cool front fill to reveal dark fan blades
        (1.8,-6.3,1.0,65,(.88,.92,1.0),2.0),      # neutral-cool low bounce keeps dark fan blades neutral instead of tan
    ]
    if contrast_pass:
        # Bounded mvp.assembly visual-rework action: lift highlight headroom and detail readability without warming the fan.
        light_specs=[
            (-4.6,-5.8,5.35,930,(.80,.90,1.0),5.0),   # stronger large cool key
            (5.0,-4.0,3.9,720,(.56,.76,1.0),3.8),     # stronger blue rim on drum and harness
            (1.6,3.0,6.0,590,(.54,.75,1.0),3.3),      # brighter top rear separation
            (-1.2,-.2,7.0,390,(.85,.92,1.0),4.5),     # broader soft top fill
            (-3.1,1.2,2.5,100,(.50,.70,1.0),2.0),     # cooler side kicker
            (-8.8,-5.0,2.5,540,(.82,.90,1.0),3.0),    # low cool fan fill reveals forged blade faces
            (1.8,-6.3,1.0,100,(.93,.96,1.0),2.0),     # neutral low fill on skid and vessel
        ]
        for key,strength,color in [("amber",3.55,(1.0,.29,.038)),("cool",11.5,(.55,.78,1.0))]:
            mat=pal.get(key)
            if mat is not None:
                bs=next((n for n in mat.node_tree.nodes if n.type=="BSDF_PRINCIPLED"),None)
                if bs is not None:
                    bs.inputs["Emission Strength"].default_value=strength; bs.inputs["Emission Color"].default_value=(*color,1.0)
    for i,(x,y,z,en,colr,size) in enumerate(light_specs):
        RD.make_area(f"STAGE_Light_{i}",(x,y,z),(-.25,-.05,1.56),energy=en,color=colr,size=size,col=stage)
    cam_hero=RD.make_camera("MVP_CAM_HERO",(-9.62,-11.40,4.62),(-.10,-.15,1.62),lens=51.5,col=stage)
    cam_hero.data.dof.use_dof=True; cam_hero.data.dof.focus_distance=15.0; cam_hero.data.dof.aperture_fstop=6.6
    cam_detail=RD.make_camera("MVP_CAM_FRONT_DETAIL",(-7.3,-8.3,3.0),(-1.45,-.70,1.50),lens=68,col=stage)
    scene.camera=cam_hero; scene.view_settings.view_transform="AgX"; scene.view_settings.exposure=(.115 if contrast_pass else .0)
    # Persist review render settings in the deliverable so reopening and rendering reproduces the preview intent.
    scene.render.engine="CYCLES"; scene.cycles.samples=32; scene.cycles.use_denoising=True
    scene.render.resolution_x=1200; scene.render.resolution_y=675; scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    model_names=[o.name for o in loaded]
    blend=out/"AI3D_DSH_MVP_ASSEMBLY.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend),check_existing=False)
    render_error=None
    try:
        preview=RD.render_still(scene,cam_hero,out/"preview.png",width=1200,height=675,samples=32,engine="CYCLES")
        render={"path":preview.name,"bytes":preview.stat().st_size,"sha256":sha(preview),"camera":cam_hero.name,"width":1200,"height":675,"samples":32}
    except Exception as exc:
        render_error=repr(exc); render={"error":render_error}
    materials=[]
    for obj in loaded:
        if obj.data and hasattr(obj.data,"materials"):
            for m in obj.data.materials:
                if m and m.name not in materials: materials.append(m.name)
    doc={
        "schema_version":"ai3d.dsh_mvp.assembly.v1","created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"project_id":req["project_id"],
        "status":"TECHNICAL_CANDIDATE","visual_status":"NOT_REVIEWED","modules":records,"blade_master_instances":blade_count,"blade_instancing":"30 instances sharing one validated master mesh; angles 2*pi*i/30 around main X",
        "model_object_count":len(loaded),"model_objects":model_names,"control":{"name":ctrl.name,"pivot_world_m":[0,0,Z0],"axis_local":[1,0,0],"rotor_member_count":len(rotor_members)},"fixed_module_ids":["r2.front.housing_core","r2.external.piping","r2.support.skid"],
        "motion_smoke":{"test":"12 degree rotation of accepted hierarchy only; reset to rest","probe_object":probe_obj.name,"moved_m":round(moved_m,6),"reset_error_m":round(reset_err,9),"operational_validation":False},
        "materials_used":materials,"stage":{"review_only":True,"environment":"cool industrial workshop review backdrop with gantry, cool luminaires and warm practicals","lights":len(light_specs),"cameras":[cam_hero.name,cam_detail.name],"review_stage_objects":len(stage.objects),"visual_rework_actions":rework_actions,"exposure":(.115 if contrast_pass else .0)},
        "geometry":{"blend":blend.name,"bytes":blend.stat().st_size,"sha256":sha(blend)},"preview":render,"warnings":(["preview render failed"] if render_error else []),
        "known_limitations":["Experimental DSH MVP v0.2 visual-density candidate: richer procedural detail, still not a photo-level or pixel-identical reconstruction of the reference.","No automatic visual PASS; preview must be reviewed by DSH/user.","Rotor smoke is a rigid hierarchy test only; no bearing kinematics, drive, speed, strength, CFD or manufacturability validation.","Fine cast markings, real braided weave geometry, fasteners hidden from view, fluid/pressure function and internal engine stages remain simplified or omitted."]
    }
    (out/"assembly.json").write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding="utf-8")
    print("AI3D_MVP_ASSEMBLY_DONE "+json.dumps({"status":doc["status"],"modules":len(records),"model_objects":len(loaded),"blades":blade_count,"render_ok":render_error is None,"seconds":round(time.perf_counter()-t0,2)},ensure_ascii=False))


if __name__=="__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
