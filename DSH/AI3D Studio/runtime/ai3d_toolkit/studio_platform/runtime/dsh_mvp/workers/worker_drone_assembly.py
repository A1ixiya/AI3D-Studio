"""GPU-authored assembly/render worker for terran_mining_drone_v1.

Consumes only accepted drone modules. Configures Cycles on the NVIDIA RTX/OptiX device, renders
the final hero and cumulative process frames from the actual assembled scene, and records GPU evidence.
"""
from pathlib import Path
import argparse, datetime, hashlib, json, math, os, subprocess, sys, threading, time
HERE=Path(__file__).resolve(); sys.path.insert(0,str(HERE.parents[1]/"src"))
from ai3d_dsh_mvp.parts_drone import palette_drone, DZ
from ai3d_dsh_mvp.worker_support import G, bpy, Vector
from ai3d_blender import render as RD


def sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for b in iter(lambda:f.read(1<<20),b""): h.update(b)
    return h.hexdigest()


def smi_static():
    try:
        out=subprocess.check_output(["nvidia-smi","--query-gpu=name,driver_version,memory.total","--format=csv,noheader,nounits"],text=True,timeout=8,encoding="utf-8",errors="replace").strip()
        return {"raw":out}
    except Exception as e: return {"error":repr(e)}


class GpuMonitor(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True); self.stop_event=threading.Event(); self.samples=[]; self.errors=[]
    def run(self):
        while not self.stop_event.is_set():
            try:
                txt=subprocess.check_output(["nvidia-smi","--query-gpu=utilization.gpu,memory.used,power.draw","--format=csv,noheader,nounits"],text=True,timeout=3,encoding="utf-8",errors="replace").strip()
                parts=[p.strip() for p in txt.splitlines()[0].split(",")]
                def num(s):
                    try: return float(s)
                    except Exception: return None
                self.samples.append({"utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"utilization_gpu_pct":num(parts[0]) if len(parts)>0 else None,"memory_used_mib":num(parts[1]) if len(parts)>1 else None,"power_draw_w":num(parts[2]) if len(parts)>2 else None})
            except Exception as e:
                if len(self.errors)<6: self.errors.append(repr(e))
            self.stop_event.wait(.18)
    def summary(self):
        def mx(k):
            vals=[s[k] for s in self.samples if isinstance(s.get(k),(int,float))]
            return max(vals) if vals else None
        return {"samples":len(self.samples),"max_utilization_gpu_pct":mx("utilization_gpu_pct"),"max_memory_used_mib":mx("memory_used_mib"),"max_power_draw_w":mx("power_draw_w"),"errors":self.errors,"note":"nvidia-smi polled during actual Cycles render calls from this worker process"}


def configure_gpu(scene,backend="OPTIX",width=1440,height=900,samples=80):
    prefs=bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type=backend; prefs.get_devices()
    chosen=[]
    for d in prefs.devices:
        use=bool(d.type==backend and "NVIDIA" in d.name.upper())
        d.use=use
        if use: chosen.append({"name":d.name,"type":d.type,"use":bool(d.use)})
    if not chosen: raise RuntimeError("no Cycles GPU device for backend "+backend)
    scene.render.engine="CYCLES"; scene.cycles.device="GPU"; scene.cycles.samples=samples; scene.cycles.use_denoising=True
    try: scene.cycles.denoiser="OPTIX"
    except Exception: pass
    scene.cycles.max_bounces=8; scene.cycles.glossy_bounces=5; scene.cycles.diffuse_bounces=4; scene.cycles.transmission_bounces=4
    scene.cycles.use_adaptive_sampling=True; scene.cycles.adaptive_threshold=.02
    scene.render.resolution_x=width; scene.render.resolution_y=height; scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"; scene.render.image_settings.color_mode="RGB"; scene.render.film_transparent=False
    info={"engine":scene.render.engine,"cycles_device":scene.cycles.device,"backend":backend,"selected_devices":chosen,"all_devices":[{"name":d.name,"type":d.type,"use":bool(d.use)} for d in prefs.devices],"blender_version":bpy.app.version_string,"binary_path":bpy.app.binary_path,"width":width,"height":height,"samples":samples,"denoising":bool(scene.cycles.use_denoising),"used_gpu":True}
    print("AI3D_GPU_RENDER_CONFIG "+json.dumps(info,ensure_ascii=False),flush=True)
    return info


def render_frame(scene,path,width,height,samples,label):
    t0=time.perf_counter(); scene.cycles.samples=samples; scene.render.resolution_x=width; scene.render.resolution_y=height; scene.render.filepath=str(path)
    bpy.ops.render.render(write_still=True)
    dt=round(time.perf_counter()-t0,3)
    if not path.is_file(): raise RuntimeError("Cycles GPU render produced no file: "+str(path))
    rec={"label":label,"path":path.name,"file":path.name,"bytes":path.stat().st_size,"sha256":sha(path),"width":width,"height":height,"samples":samples,"seconds":dt}
    print("AI3D_DRONE_PROCESS_FRAME "+json.dumps(rec,ensure_ascii=False),flush=True); return rec


def main():
    t_start=time.perf_counter(); args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    ap=argparse.ArgumentParser(); ap.add_argument("--request",required=True); ap.add_argument("--out",required=True); a=ap.parse_args(args)
    out=Path(a.out)
    if out.exists() and any(p.name!="assembly_request.json" for p in out.iterdir()): raise FileExistsError("drone assembly output already populated")
    out.mkdir(parents=True,exist_ok=True); proc_dir=out/"process"; proc_dir.mkdir(exist_ok=True)
    req=json.loads(Path(a.request).read_text(encoding="utf-8"))
    for obj in list(bpy.data.objects): bpy.data.objects.remove(obj,do_unlink=True)
    for col in list(bpy.data.collections): bpy.data.collections.remove(col)
    scene=bpy.context.scene; scene.name="AI3D_DRONE_V1_GPU_Assembly"; scene.unit_settings.system="METRIC"; scene.unit_settings.scale_length=1.0
    loaded=[]; module_objects={}; records=[]; module_by_id={m["module_id"]:m for m in req["modules"]}
    for item in req["modules"]:
        mp=Path(item["manifest_path"]); manifest=json.loads(mp.read_text(encoding="utf-8")); blend=mp.parent/manifest["geometry"]["blend"]
        if sha(blend)!=manifest["geometry"]["sha256"]: raise ValueError("accepted module hash mismatch before append: "+item["module_id"])
        mid=manifest["module_id"]; skill=manifest["skill"]["id"]; ver=manifest["version"]; col=G.collection("MODULE_"+mid.upper().replace(".","_"))
        with bpy.data.libraries.load(str(blend),link=False) as (df,dt): dt.objects=list(df.objects)
        mobjs=[]
        for ob in dt.objects:
            if ob is None: continue
            if ob.name not in col.objects: col.objects.link(ob)
            ob["ai3d_source_module"]=mid; ob["ai3d_source_skill"]=skill; ob["ai3d_source_version"]=ver; ob["ai3d_source_sha256"]=manifest["geometry"]["sha256"]
            loaded.append(ob); mobjs.append(ob)
        module_objects[mid]=mobjs
        records.append({"module_id":mid,"skill_id":skill,"version":ver,"blend":str(blend),"blend_sha256":manifest["geometry"]["sha256"],"module_json_sha256":sha(mp),"appended_objects":len(mobjs),"qa_report_artifact":item.get("qa_report_artifact")})
        del dt,df
    root_col=G.collection("DRONE_MASTER_ROOT"); root=bpy.data.objects.new("DRONE_MASTER_ROOT",None); root_col.objects.link(root); root.empty_display_type="PLAIN_AXES"; root.empty_display_size=.5; root["profile"]="terran_mining_drone_v1"; root["pose"]="RIGID_STATIC_HERO_DISPLAY"
    bpy.context.view_layer.update()
    for ob in loaded:
        mw=ob.matrix_world.copy(); ob.parent=root; ob.matrix_world=mw
    bpy.context.view_layer.update()
    # Studio stage: dark neutral slate floor/backdrop, soft key, cool fill, warm rim and restrained orange bounce.
    pal=palette_drone(); stage=G.collection("STAGE_REVIEW")
    G.box("DRONE_STAGE_Floor",(46,42,.12),(0,0,-1.08),pal["floor"],stage,bevel=0)
    G.box("DRONE_STAGE_BackWall",(36,.24,12),(0,6.25,3.65),pal["wall"],stage,bevel=.04)
    # Subtle wide dark-blue-gray panels behind the object; no logos or text, just restrained studio depth.
    for i,(x,z,w,h,mk) in enumerate([(-5.0,3.2,4.8,5.2,"wall"),(0.2,3.1,4.9,5.4,"wall"),(5.25,3.3,4.7,5.1,"wall")]):
        G.box(f"DRONE_STAGE_WallPanel_{i}",(w,.10,h),(x,6.05,z),pal["wall"] if i!=1 else pal["floor"],stage,bevel=.04,bevel_segments=2)
    RD.dark_studio_world(color=(.032,.038,.050),strength=.27)
    lights=[(-4.3,-6.2,6.2,1080,(.94,.96,1.0),5.6), (4.7,-4.8,4.2,640,(.64,.78,1.0),4.6), (2.3,3.4,6.3,680,(1.0,.72,.48),3.8), (-1.0,-.3,7.6,420,(.90,.94,1.0),5.0), (-2.1,-6.8,1.8,190,(.86,.91,1.0),3.2), (-3.4,1.6,2.4,150,(1.0,.56,.30),2.4)]
    for i,(x,y,z,en,c,size) in enumerate(lights): RD.make_area(f"DRONE_STAGE_Key_{i}",(x,y,z),(0,0,1.78),energy=en,color=c,size=size,col=stage)
    cam=RD.make_camera("DRONE_CAM_HERO",(-8.05,-10.55,4.55),(.0,-.01,1.62),lens=50.0,col=stage); cam.data.dof.use_dof=True; cam.data.dof.focus_distance=13.5; cam.data.dof.aperture_fstop=7.8
    cam2=RD.make_camera("DRONE_CAM_CARGO_DETAIL",(-4.6,-9.8,4.8),(1.0,-.05,2.05),lens=67,col=stage)
    scene.camera=cam; scene.view_settings.view_transform="AgX"; scene.view_settings.exposure=.12
    # Configure and persist actual GPU renderer.
    gpu=configure_gpu(scene,backend=os.environ.get("AI3D_DRONE_GPU_BACKEND","OPTIX"),width=1440,height=900,samples=80)
    gpu["nvidia_smi_static_before"]=smi_static()
    final_blend=out/"AI3D_DRONE_V1_GPU_ASSEMBLY.blend"; bpy.ops.wm.save_as_mainfile(filepath=str(final_blend),check_existing=False)
    # Start hardware polling around all actual renders.
    mon=GpuMonitor(); mon.start()
    try:
        final_render=render_frame(scene,out/"preview.png",1440,900,80,"final_gpu_hero")
        order=req.get("process_order") or [m["module_id"] for m in req["modules"]]
        cumulative=set(); frames=[]
        skill_short={m["module_id"]:m["skill_id"].split(".")[-1] for m in req["modules"]}
        for idx,mid in enumerate(order):
            if mid not in module_objects: raise RuntimeError("process_order module missing: "+mid)
            cumulative.update(ob.name for ob in module_objects[mid])
            for ob in loaded: ob.hide_render=(ob.name not in cumulative)
            fn=f"{idx+1:02d}_{skill_short[mid]}.png"; fr=render_frame(scene,proc_dir/fn,640,410,20,f"stage_{idx+1:02d}_{skill_short[mid]}")
            r=next(x for x in records if x["module_id"]==mid)
            fr.update({"stage_index":idx+1,"module_id":mid,"skill_id":r["skill_id"],"module_version":r["version"],"cumulative_modules":len(cumulative), "cumulative_model_objects":len(cumulative)}); frames.append(fr)
        for ob in loaded: ob.hide_render=False
    finally:
        mon.stop_event.set(); mon.join(timeout=5)
    bpy.context.view_layer.update(); gpu["nvidia_smi_poll_summary"]=mon.summary(); gpu["nvidia_smi_static_after"]=smi_static(); gpu["gpu_render_process_image_count"]=len(frames); gpu["final_render_seconds"]=final_render["seconds"]
    process={"schema_version":"ai3d.dsh_mvp.gpu_process_recording.v1","created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"profile":"terran_mining_drone_v1","description":"Actual final Cycles GPU hero plus cumulative stage frames rendered from the really assembled scene by temporarily hiding modules not yet added. Frames are renderer outputs, not fabricated illustrations.","gpu":gpu,"frames":frames,"final_preview":final_render,"total_worker_seconds":round(time.perf_counter()-t_start,3),"viewer_note":"Stage order follows Planner build_order. Each frame shows only modules accepted so far; all lighting/review stage visible throughout. Lower-resolution thumbnails use real OptiX GPU as final."}
    (proc_dir/"record.json").write_text(json.dumps(process,ensure_ascii=False,indent=2),encoding="utf-8"); (proc_dir/"gpu_render_evidence.json").write_text(json.dumps(gpu,ensure_ascii=False,indent=2),encoding="utf-8")
    materials=[]
    for ob in loaded:
        if ob.data and hasattr(ob.data,"materials"):
            for m in ob.data.materials:
                if m and m.name not in materials: materials.append(m.name)
    doc={"schema_version":"ai3d.dsh_mvp.assembly.v1","profile":"terran_mining_drone_v1","created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"project_id":req["project_id"],"status":"TECHNICAL_CANDIDATE_GPU_RENDERED_PENDING_VISUAL_REVIEW","visual_status":"PENDING_DSH_VISUAL_REVIEW","modules":records,"model_object_count":len(loaded),"model_objects":[o.name for o in loaded],"root_control":{"name":root.name,"type":"EMPTY_PLAIN_AXES","children":len(loaded),"pose":"RIGID_STATIC"},"fixed_module_ids":[m["module_id"] for m in req["modules"]],"motion_smoke":{"test":"static display rig; no deployed mechanism kinematics simulated","probe_object":root.name,"moved_m":0.0,"reset_error_m":0.0,"operational_validation":False},"materials_used":materials,"stage":{"review_only":True,"environment":"dark neutral slate studio with soft key/cool fill/warm rim; no logos","lights":len(lights),"cameras":[cam.name,cam2.name],"review_stage_objects":len(stage.objects)},"gpu_render":gpu,"process_recording":{"dir":"process","record":"process/record.json","stage_frames":len(frames),"final_preview":"preview.png"},"geometry":{"blend":final_blend.name,"bytes":final_blend.stat().st_size,"sha256":sha(final_blend)},"preview":final_render,"warnings":[],"known_limitations":["Experimental stylized procedural hard-surface drone reconstruction; not EVE/Rockfish game asset, scan, CAD or photo-level replica.","Logos/typography omitted; unseen kinematics/internal mechanisms not modeled.","GPU process frames are cumulative actual renders for review, not a screen-captured human UI session.","Emissive lenses/vents are design cues; no weapons/thrust/sensor behavior simulated."]}
    (out/"assembly.json").write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding="utf-8")
    print("AI3D_DRONE_GPU_ASSEMBLY_DONE "+json.dumps({"status":doc["status"],"modules":len(records),"model_objects":len(loaded),"gpu_backend":gpu["backend"],"selected_devices":gpu["selected_devices"],"final_seconds":final_render["seconds"],"stage_frames":len(frames),"max_gpu_utilization_pct":gpu["nvidia_smi_poll_summary"]["max_utilization_gpu_pct"],"max_memory_used_mib":gpu["nvidia_smi_poll_summary"]["max_memory_used_mib"]},ensure_ascii=False),flush=True)


if __name__=="__main__":
    try: main()
    except Exception:
        import traceback; traceback.print_exc(); sys.exit(1)
