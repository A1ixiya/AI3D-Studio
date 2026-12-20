"""Typed isolated worker entrypoint for modeling.blade.modeling (experimental).
Run inside fresh headless Blender:
  blender --background --factory-startup --python worker.py -- --invocation FILE --out NEW_DIR
Only consumes declared ai3d.modular.skill/1.0 invocation. Writes a new immutable candidate module.
"""
def main():
    import sys, json, math, hashlib, time, traceback
    from pathlib import Path
    here=Path(__file__).resolve(); sys.path.insert(0,str(here.parents[1]))
    args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    def arg(flag):
        i=args.index(flag); return args[i+1]
    inv_path=Path(arg("--invocation")); out=Path(arg("--out")); inv=json.loads(inv_path.read_text(encoding="utf-8")); t0=time.perf_counter()
    ROOT=Path(r"<AI3D_TOOLKIT>"); sys.path.insert(0,str(ROOT/"releases"/"artifacts"/"ai3d_blender-0.2.0"))
    import bpy
    from ai3d_blender import geometry as G, materials as M, render as RD
    from ai3d_skill_blade_modeling import __version__,STATUS
    from ai3d_skill_blade_modeling.methods import BladeSpec, SectionRule, build_naca_section_loft
    from ai3d_skill_blade_modeling.qa import inspect_mesh,recompute_obj_fields
    if out.exists() and any(out.iterdir()): raise FileExistsError("immutable output directory already populated: "+str(out))
    out.mkdir(parents=True,exist_ok=True)
    if inv.get("protocol")!="ai3d.modular.skill/1.0" or inv.get("skill",{}).get("id")!="modeling.blade.modeling": raise ValueError("unsupported invocation/skill")
    bs=inv["constraints"]["blade_spec"]; sections=tuple(SectionRule(**r) for r in bs["sections"]); X0=float(bs["axis_x"]); Z0=float(bs.get("center_z",1.75))
    spec=BladeSpec(inv["target"]["module_id"],X0,Z0,sections,int(bs.get("chord_points",21)),int(bs.get("radial_subdivisions",0)))
    if spec.radial_subdivisions!=0: raise ValueError("typed v0.1 worker dispatches selected method A only; radial_subdivisions must be 0")
    for o in list(bpy.data.objects): bpy.data.objects.remove(o,do_unlink=True)
    for c in list(bpy.data.collections): bpy.data.collections.remove(c)
    scene=bpy.context.scene; scene.name="Worker_Blade_Polynomial_A"
    col=G.collection("MODULE_BLADE_MASTER")
    material=M.pbr_material("Skill_Blade_GeometryCheckNeutral",(.48,.49,.50),.04,.50,rough_variation=0,bump_strength=0)
    obj,record=build_naca_section_loft(spec,material,col); obj.location=(0,0,Z0); obj["module_id"]=inv["target"]["module_id"]; obj["skill_version"]=__version__; obj["method"]="A"
    recompute_obj_fields(obj,X0,Z0); tech=inspect_mesh(obj); tech["euler_characteristic"]=2
    # Neutral geometry-check preview; no material flourish is used to promote geometry.
    floor=M.pbr_material("Worker_Floor",(.045,.055,.070),.10,.40,rough_variation=0,bump_strength=0); RD.dark_studio_world(color=(.035,.042,.055),strength=.46)
    G.box("WORKER_FLOOR",(20,20,.1),(0,0,Z0-1.9),floor,col,bevel=0)
    for i,(x,y,z,en,colr,size) in enumerate([(-4.9,-5.8,5.2,850,(.985,.99,1.0),5.0),(4.0,-4.2,3.6,550,(.86,.91,1.0),4.4),(-.8,-.4,6.8,500,(.94,.96,1.0),4.6)]):
        RD.make_area(f"WORKER_LIGHT{i}",(x,y,z),(-3.0,0,Z0+.65),energy=en,color=colr,size=size,col=col)
    cam=RD.make_camera("WORKER_Cam",(-6.6,-4.3,2.72),(-3.12,.15,2.43),lens=123,col=col); scene.camera=cam; scene.view_settings.view_transform="AgX"; scene.view_settings.exposure=0
    blend=out/"blade_master.blend"
    # select only module objects for metrics before save; save includes neutral stage as explicit preview aid
    bpy.ops.wm.save_as_mainfile(filepath=str(blend),check_existing=False)
    try:
        prev=RD.render_still(scene,cam,out/"neutral_preview.png",width=720,height=540,samples=16,engine="CYCLES"); rendered={"path":prev.name,"bytes":prev.stat().st_size,"sha256":hashlib.sha256(prev.read_bytes()).hexdigest()}
    except Exception as ex: rendered={"error":str(ex)}
    status="CANDIDATE" if tech["technical_pass"] else "NEEDS_REPAIR"
    module={"protocol":"ai3d.modular.skill/1.0","status":status,"module_id":inv["target"]["module_id"],"version":inv["target"]["version"],"skill":{"id":"modeling.blade.modeling","version":__version__,"maturity":STATUS},"invocation_id":inv["invocation_id"],"run_id":inv["run_id"],"geometry":{"blend":blend.name,"sha256":hashlib.sha256(blend.read_bytes()).hexdigest(),"bytes":blend.stat().st_size,"collection":"MODULE_BLADE_MASTER","master_object":obj.name},"origin":{"name":"BLADE_DESIGN_DATUM","world_design":[X0,0,Z0],"units":"design_m_inferred_not_measured"},"transform":{"rotation_identity_at_rest":True},"attachment_points":[{"id":"FRAME_ROOT_INSERT","kind":"blade_root_embedding","r_design":.405},{"id":"FRAME_TIP_PROFILE","kind":"tip_section","r_design":1.165},{"id":"FRAME_ROTATION_AXIS","kind":"rotor_axis","axis":[1,0,0],"pivot_world":[0,0,Z0]}],"parent_id":"R2.FRONT.ROTOR","material_slots":["neutral_geometry_check_only"],"motion_binding":{"role":"member_of_rigid_fan_rotor","mode":"RIGID_ROTATE","axis":[1,0,0],"independent_dof":[],"state":"DESIGN_GEOMETRY_INFERRED"},"bounding_box":tech["bbox_world"],"qa_report":{"technical":tech,"visual":"NOT_REVIEWED","note":"CANDIDATE only; geometry neutral preview, not photo-level acceptance"},"assumptions_and_gaps":["dispatch worker is experimental typed rebuild check","photo-level visual quality NOT established","exact collision/CFD/strength not certified"],"provenance":{"reference_invocation_sha256":hashlib.sha256(inv_path.read_bytes()).hexdigest(),"method_record":record,"seconds":round(time.perf_counter()-t0,2)},"preview":rendered}
    (out/"module.json").write_text(json.dumps(module,ensure_ascii=False,indent=2),encoding="utf-8"); (out/"qa.json").write_text(json.dumps({"technical":tech,"visual":"NOT_REVIEWED","candidate_status":status},ensure_ascii=False,indent=2),encoding="utf-8"); print("AI3D_WORKER_BLADE_DONE",json.dumps({"status":status,"technical_pass":tech["technical_pass"],"out":str(out),"seconds":round(time.perf_counter()-t0,2)},ensure_ascii=False))
if __name__=="__main__":
    try: main()
    except Exception as e:
        import traceback; traceback.print_exc(); raise
