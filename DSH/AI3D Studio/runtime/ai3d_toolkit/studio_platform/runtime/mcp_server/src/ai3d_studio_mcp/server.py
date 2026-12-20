"""AI3D Studio shared A2 MCP facade. Identical code for Codex/DSH, separate stdio process/profile/home.
Exact controlled tools: health, list_skills, validate_invocation, create_job, get_job, get_artifact,
get_qa_report, list_checkpoints, cancel_job, refresh_registry. No arbitrary code/shell/command tools.
"""
from __future__ import annotations
import sys,argparse,json,hashlib,sysconfig
from pathlib import Path
SERVER_VERSION="1.0.0"; PLATFORM=Path(__file__).resolve().parents[4]; sys.path.insert(0,str(PLATFORM/"core"/"src"))
from ai3d_agent_core import __version__ as CORE_VERSION,CORE_API_VERSION,SharedSkillRegistry,JobManager,ContractError,RegistryError,ArtifactError,JobError
from ai3d_agent_core.locks import collect_runtime_dependencies,runtime_adapter_identity,skill_lock_entries
from ai3d_agent_core.contracts import default_schemas
from ai3d_dsh_mvp import MVP_VERSION
from ai3d_dsh_mvp.service import MvpService,MvpServiceError
from ai3d_dsh_mvp.procedural import ProceduralRuntime,ProceduralError
from ai3d_dsh_mvp.visual_rules import DEFAULT_MAX_REWORK_ROUNDS,MIN_REWORK_ROUNDS_BEFORE_DELIVERY
from mcp.server.fastmcp import FastMCP
LEGACY_TOOLS=["health","list_skills","validate_invocation","create_job","get_job","get_artifact","get_qa_report","list_checkpoints","cancel_job","refresh_registry"]
MVP_TOOLS=["mvp_list_skills","mvp_start_workflow","mvp_workflow_status","mvp_resume_workflow","mvp_list_workflow_artifacts","mvp_get_workflow_artifact","mvp_record_visual_review","mvp_submit_visual_review"]
PROC_TOOLS=["proc_skill_search","proc_skill_get","proc_run_start","proc_run_plan","proc_record_build","proc_record_gate","proc_begin_review","proc_submit_review","proc_complete_rework","proc_deliver","proc_run_status"]
TOOLS=LEGACY_TOOLS+MVP_TOOLS+PROC_TOOLS
DIAG=PLATFORM/"runtime"/"workers"/"diagnostic"/"worker.py"
class Context:
    def __init__(self,profile,home):
        if profile not in ("codex","dsh","test"): raise ValueError("profile must be codex,dsh,test")
        self.profile=profile; self.home=Path(home).resolve(); self.home.mkdir(parents=True,exist_ok=True); self.schemas=default_schemas(); self.registry=SharedSkillRegistry([PLATFORM/"skills_shared"],self.schemas); self.load=self.registry.load()
        # A2 uses the Python interpreter running this reviewed facade only for the fixed diagnostic worker.
        exe=Path(sys.executable).resolve()
        if not exe.exists(): exe=Path(sysconfig.executable).resolve()
        self.jobs=JobManager(self.home,profile,self.registry,exe,DIAG,self.schemas)
        self.lock_path=self.home/"state"/"runtime.lock.json"
        self.runtime_dependencies=collect_runtime_dependencies()
        self.mvp=MvpService(self.home/"mvp")
        self.procedural=ProceduralRuntime(self.home/"procedural",profile)
        self.refresh_lock()
    def refresh_lock(self):
        return self.jobs.store.write_runtime_lock(self.lock_path,agent_profile=("shared" if self.profile=="test" else self.profile),channel="experimental",adapter=runtime_adapter_identity(PLATFORM,self.profile),runtime_dependencies=self.runtime_dependencies,skills=skill_lock_entries(self.registry))
    def lock_status(self):
        if not self.lock_path.is_file(): return {"present":False,"path":str(self.lock_path)}
        raw=self.lock_path.read_bytes(); data=json.loads(raw)
        return {"present":True,"path":str(self.lock_path),"sha256":hashlib.sha256(raw).hexdigest(),"schema_version":data["schema_version"],"artifacts":len(data["artifacts"]),"created_utc":data["created_utc"]}
    def health(self):
        return {"schema":"ai3d.studio.health.v1","ok":True,"server":{"name":"ai3d-studio-mcp","version":SERVER_VERSION},"core":{"version":CORE_VERSION,"api":CORE_API_VERSION},"mvp":{"version":MVP_VERSION,"enabled":True,"scope":"AI3D Studio — independent modeling of split parts (DSH-local experimental workflow)","visual_review_policy":{"min_rework_rounds_before_delivery":MIN_REWORK_ROUNDS_BEFORE_DELIVERY,"max_rework_rounds":DEFAULT_MAX_REWORK_ROUNDS,"early_acceptance_allowed":False},"tools":MVP_TOOLS,"registry_count":len(self.mvp.registry.list_skills()),"registry_errors":self.mvp.registry.errors},"agent_profile":self.profile,"runtime_home":str(self.home),"pid":__import__("os").getpid(),"mode":"A2_CONTRACT_REGISTRY_PLUS_DSH_EXPERIMENTAL_MVP","tools":TOOLS,"modeling_execution_enabled":True,"modeling_execution_note":"Only through bounded mvp_start_workflow experimental Skills in fresh headless Blender workers; legacy diagnostic tools still do not model.","blender_modeling_connected":False,"blender_live_bridge_note":"No persistent live Blender scene is claimed; MVP workers launch fresh background Blender processes.","artifact_store":str(self.home/"artifacts"),"isolated_by_profile_home":True,"registered_skills":len(self.registry.query()),"registry_errors":self.registry.errors,"events":self.jobs.events.verify(),"runtime_lock":self.lock_status(),"note":"Legacy diagnostic jobs plus DSH-local experimental mvp_* workflow; visual PASS is never automatic. Hard gate: at least "+str(MIN_REWORK_ROUNDS_BEFORE_DELIVERY)+" completed reference-comparison rework iterations are required before acceptance or delivery."}
ctx:Context|None=None
mcp=FastMCP("AI3D Studio",instructions="AI3D Studio V1 MCP facade. For a new complex reference-image modeling task, load the native ai3d-studio Skill, then use proc_skill_search/proc_skill_get to retrieve one on-demand specialist Skill at a time. The outer multimodal LLM is the builder: operate the user's dedicated Windows Blender through its Blender MCP execute/look/scene-info tools, never a generative 3D model. Persist the workflow with proc_run_start -> proc_run_plan -> proc_record_build/proc_record_gate -> proc_begin_review -> proc_submit_review -> proc_complete_rework -> proc_deliver. At least 3 completed real reference-comparison rework rounds are mandatory; early accept and delivery are rejected. mvp_* tools are the retained fixed engine/drone flows; legacy diagnostic tools do not model.")
@mcp.tool(name="health",description="Check shared AI3D MCP/core versions, Agent profile, isolated runtime home, registry and event-chain health. Read-only.")
def health()->dict: return ctx.health()
@mcp.tool(name="list_skills",description="List shared registered Skill manifests with maturity, dispatchable flag, versions and limits. Optional type/domain filters. Registration never means verified or photo-quality.")
def list_skills(skill_type:str|None=None,domain:str|None=None)->dict:
    ids=ctx.registry.query(skill_type=skill_type,domain=domain); return {"schema":"ai3d.studio.skill_list.v1","profile":ctx.profile,"count":len(ids),"skills":[ctx.registry.public_entry(i) for i in ids],"registry_errors":ctx.registry.errors,"note":"Only utility.runtime.probe is an A2 diagnostic; modeling.blade.modeling remains non-dispatchable experimental."}
@mcp.tool(name="validate_invocation",description="Validate an ai3d.modular.skill/1.0 invocation against formal schema and registered Skill dispatch policy. Does not execute or enqueue anything.")
def validate_invocation(invocation:dict)->dict:
    try:
        ctx.schemas.validate("skill-invocation-v1",invocation); sid=invocation["skill"]["id"]
        try: skill=ctx.registry.get(sid); registered=True
        except RegistryError: return {"valid":False,"errors":["SKILL_NOT_REGISTERED"],"skill_id":sid,"registered":False,"dispatchable":False}
        disp=bool(skill.get("dispatchable") and skill.get("dispatch",{}).get("enabled")); errors=[]
        if not disp: errors.append("SKILL_NOT_DISPATCHABLE")
        if sid=="utility.runtime.probe":
            p=invocation.get("inputs",{}).get("params",{}); extra=set(p)-{"mode","delay_sec","marker"}
            if extra: errors.append("UNEXPECTED_PARAMS:"+",".join(sorted(extra)))
            if p.get("mode","echo") not in ("echo","sleep","fail"): errors.append("INVALID_DIAGNOSTIC_MODE")
            d=p.get("delay_sec",0)
            if isinstance(d,bool) or not isinstance(d,(int,float)) or not 0<=d<=30: errors.append("INVALID_DELAY")
            m=p.get("marker","")
            if not isinstance(m,str) or len(m)>256: errors.append("INVALID_MARKER")
            t=invocation.get("timeout_sec",skill.get("dispatch",{}).get("timeout_default_sec",8))
            if isinstance(t,bool) or not isinstance(t,(int,float)) or not 0.05<=t<=60: errors.append("INVALID_TIMEOUT")
        raw=json.dumps(invocation,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()
        return {"valid":len(errors)==0,"errors":errors,"skill_id":sid,"registered":registered,"dispatchable":disp,"maturity":skill["maturity"],"invocation_sha256":hashlib.sha256(raw).hexdigest()}
    except ContractError as e: return {"valid":False,"errors":["SCHEMA_INVALID",str(e)],"registered":False,"dispatchable":False}
@mcp.tool(name="create_job",description="Validate and enqueue a controlled diagnostic job only. Modeling/Blade is rejected as SKILL_NOT_DISPATCHABLE in A2. No arbitrary script or command parameter is accepted.")
def create_job(invocation:dict,timeout_sec:float|None=None)->dict:
    v=validate_invocation(invocation)
    if not v.get("valid"): return {"ok":False,"status":"REJECTED","error":{"code":"VALIDATION_FAILED","details":v.get("errors",[])}}
    try:
        rec=ctx.jobs.create(invocation,timeout_sec); started=rec if rec["status"]=="REJECTED" else ctx.jobs.start(rec["job_id"]); ctx.refresh_lock(); return {"ok":True,"job":started}
    except (ContractError,JobError,RegistryError,ArtifactError) as e: return {"ok":False,"status":"REJECTED","error":{"code":getattr(e,"code","VALIDATION_FAILED"),"message":str(e)}}
@mcp.tool(name="get_job",description="Reconcile and return typed JobRecord state for a job owned by this Agent profile runtime. Timeout/cancellation/disconnect are explicit; does not blind-retry writes.")
def get_job(job_id:str)->dict:
    try:
        rec=ctx.jobs.get(job_id); ctx.refresh_lock(); return {"ok":True,"job":rec}
    except (JobError,ContractError) as e: return {"ok":False,"error":{"code":getattr(e,"code","JOB_ERROR"),"message":str(e)}}
@mcp.tool(name="get_artifact",description="Read immutable Artifact manifest and optional bounded text preview from this Agent profile's private ArtifactStore. Unknown or cross-profile artifacts are not readable.")
def get_artifact(artifact_id:str,version:str|None=None,include_text:bool=False,max_chars:int=4000)->dict:
    try: return {"ok":True,**ctx.jobs.get_artifact(artifact_id,version,include_text,max_chars)}
    except (ArtifactError,JobError,ContractError) as e: return {"ok":False,"error":{"code":getattr(e,"code","ARTIFACT_ERROR"),"message":str(e)}}
@mcp.tool(name="get_qa_report",description="Read a stored QAReport artifact by artifact_id, or the QA artifact linked to a job_id. Diagnostic QA is explicitly not modeling/visual approval.")
def get_qa_report(artifact_id:str|None=None,job_id:str|None=None)->dict:
    try:
        if artifact_id is None:
            if not job_id: return {"ok":False,"error":{"code":"MISSING_SELECTOR","message":"artifact_id or job_id required"}}
            rec=ctx.jobs.get(job_id); artifact_id=rec.get("qa_artifact_id")
            if not artifact_id: return {"ok":False,"error":{"code":"QA_NOT_AVAILABLE","message":"no QAReport artifact linked"}}
        m=ctx.jobs.store.get(artifact_id); 
        if m["kind"]!="qa-report": return {"ok":False,"error":{"code":"NOT_QA_REPORT","message":"artifact kind is "+m["kind"]}}
        report=json.loads(ctx.jobs.store.read_bytes(artifact_id,m["version"]).decode("utf-8")); ctx.schemas.validate("qa-report-v1",report); return {"ok":True,"profile":ctx.profile,"manifest":m,"report":report}
    except (ArtifactError,JobError,ContractError) as e: return {"ok":False,"error":{"code":getattr(e,"code","QA_ERROR"),"message":str(e)}}
@mcp.tool(name="list_checkpoints",description="List immutable checkpoint artifacts produced by a job in this profile's runtime. Checkpoints are progress/recovery records, not proof of model quality.")
def list_checkpoints(job_id:str)->dict:
    try: return {"ok":True,**ctx.jobs.checkpoints(job_id)}
    except (JobError,ArtifactError,ContractError) as e: return {"ok":False,"error":{"code":getattr(e,"code","CHECKPOINT_ERROR"),"message":str(e)}}
@mcp.tool(name="cancel_job",description="Cancel a queued/running diagnostic job in this profile; termination is explicit and state becomes CANCELLED or reconciliation-required, never silently retried.")
def cancel_job(job_id:str)->dict:
    try:
        rec=ctx.jobs.cancel(job_id); ctx.refresh_lock(); return {"ok":True,"job":rec}
    except (JobError,ArtifactError,ContractError) as e: return {"ok":False,"error":{"code":getattr(e,"code","CANCEL_ERROR"),"message":str(e)}}
@mcp.tool(name="refresh_registry",description="Reload shared canonical Skill manifests from read-only package directory; invalid manifests are rejected and reported without registering.")
def refresh_registry()->dict:
    r=ctx.registry.load(); ctx.refresh_lock(); return {"schema":"ai3d.studio.registry_refresh.v1","profile":ctx.profile,"loaded":r["loaded"],"errors":r["errors"],"skills":[ctx.registry.public_entry(i) for i in r["loaded"]]}
@mcp.tool(name="mvp_list_skills",description="List the DSH-local experimental AI3D Studio MVP Skill manifests: category, domain, capabilities, schemas, dependencies, worker/qa entries, maturity, dispatch flag, limitations, visual status.")
def mvp_list_skills(category:str|None=None)->dict:
    try:
        skills=ctx.mvp.registry.list_skills(category=category)
        return {"ok":True,"registry":ctx.mvp.registry.describe()["registry"],"count":len(skills),"skills":skills,"errors":ctx.mvp.registry.errors,"visual_status_default":"NOT_REVIEWED"}
    except Exception as e: return {"ok":False,"error":{"code":"MVP_REGISTRY_ERROR","message":str(e)}}
@mcp.tool(name="mvp_start_workflow",description="Start the bounded DSH-only experimental AI3D Studio workflow for independent modeling of split parts asynchronously: reference analysis, recursive structure, plan, independent Blender modeling workers per part, component QA, defect-routed repair, assembly, final reference-image visual review with bounded rework, overall QA, checkpointed delivery. Hard gate: at least 3 completed reference-comparison rework iterations are required before the run can be accepted or delivered: review rounds 0-2 each trigger a rework and acceptance first becomes possible at review round 3. Does not claim photo-level visual PASS.")
def mvp_start_workflow(reference_path:str,project_id:str,description:str="",profile:str|None=None,deliver_root:str|None=None,run_id:str|None=None)->dict:
    try: return ctx.mvp.start_workflow(reference_path,project_id,description,profile,deliver_root,run_id)
    except Exception as e: return {"ok":False,"error":{"code":"MVP_START_ERROR","message":str(e)}}
@mcp.tool(name="mvp_workflow_status",description="Read checkpointed DSH MVP run status, module attempts/versions, defects, QA gates, visual review state and delivery paths.")
def mvp_workflow_status(run_id:str)->dict:
    try: return {"ok":True,"run":ctx.mvp.status(run_id)}
    except Exception as e: return {"ok":False,"error":{"code":"MVP_STATUS_ERROR","message":str(e)}}
@mcp.tool(name="mvp_resume_workflow",description="Resume an incomplete DSH MVP run from persisted checkpoints; completed runs return reused checkpoints without rerunning workers.")
def mvp_resume_workflow(run_id:str)->dict:
    try: return ctx.mvp.resume_workflow(run_id)
    except Exception as e: return {"ok":False,"error":{"code":"MVP_RESUME_ERROR","message":str(e)}}
@mcp.tool(name="mvp_list_workflow_artifacts",description="List immutable artifacts in one DSH MVP run's private ArtifactStore; optional kind filter.")
def mvp_list_workflow_artifacts(run_id:str,kind:str|None=None)->dict:
    try: return ctx.mvp.list_artifacts(run_id,kind)
    except Exception as e: return {"ok":False,"error":{"code":"MVP_ARTIFACT_ERROR","message":str(e)}}
@mcp.tool(name="mvp_get_workflow_artifact",description="Read one immutable artifact manifest from a DSH MVP run, optionally a bounded text preview. Binary .blend/.png returns manifest/path only.")
def mvp_get_workflow_artifact(run_id:str,artifact_id:str,version:str|None=None,include_text:bool=False,max_chars:int=4000)->dict:
    try: return ctx.mvp.get_artifact(run_id,artifact_id,version,include_text,max_chars)
    except Exception as e: return {"ok":False,"error":{"code":"MVP_ARTIFACT_ERROR","message":str(e)}}
@mcp.tool(name="mvp_record_visual_review",description="Explicitly record a human/DSH reviewer's visual status; never called automatically by the pipeline and never converts technical QA into a visual PASS. It merges status fields without erasing rework counts, and refuses PASS/PASS_WITH_NOTES until the hard minimum of 3 completed reference-comparison rework iterations is met.")
def mvp_record_visual_review(run_id:str,status:str,reviewer:str,notes:str="")->dict:
    try: return ctx.mvp.record_visual_review(run_id,status,reviewer,notes)
    except Exception as e: return {"ok":False,"error":{"code":"MVP_VISUAL_REVIEW_ERROR","message":str(e)}}
@mcp.tool(name="mvp_submit_visual_review",description="Submit DSH's explicit structured findings for the render/reference comparison currently awaiting mvp.visual_review. Each finding must name a responsible Skill and a bounded pre-reviewed action; findings are routed to new module versions, re-QA, re-assembly, re-render and re-review. HARD POLICY: acceptance is rejected until at least 3 reference-comparison rework iterations have completed. For review rounds before that minimum, submit assessment='rework' with at least one concrete bounded improvement finding (do not submit accept); after 3 completed reworks, the next round may be accepted or reworked further up to the budget. Does not auto-approve.")
def mvp_submit_visual_review(run_id:str,reviewer:str,assessment:str,summary:str,findings:list[dict])->dict:
    try: return ctx.mvp.submit_visual_review(run_id,reviewer,assessment,summary,findings)
    except Exception as e: return {"ok":False,"error":{"code":"MVP_VISUAL_SUBMISSION_ERROR","message":str(e)}}

# ---------------------------------------------------------------------------------------------
# AI3D Studio V1 generic procedural modeling runtime (LLM + Blender MCP, no generative 3D).
# ---------------------------------------------------------------------------------------------
def _proc(fn):
    try: return fn()
    except ProceduralError as e: return {"ok":False,"error":{"code":e.code,"message":str(e),"details":e.details}}
    except Exception as e: return {"ok":False,"error":{"code":"PROCEDURAL_ERROR","message":str(e)}}

@mcp.tool(name="proc_skill_search",description="AI3D V1 Skill Retriever. Call once per modeling subtask with its actual stage/object/reference/tags. Deterministic hard filters and cost-aware scoring return at most one primary specialist card (top_k=1) from pinned local cc-blender-skill and Xliu production skills. This does not load all prompts or execute code. Next call proc_skill_get only for the returned primary.")
def proc_skill_search(stage:str,tags:list[str]|None=None,object_types:list[str]|None=None,reference_type:str="any",complexity:str="C2",preferred_latency:str="standard",top_k:int=1)->dict:
    return _proc(lambda:{"ok":True,**ctx.procedural.skill_search(stage,tags,object_types,reference_type,complexity,preferred_latency,top_k)})

@mcp.tool(name="proc_skill_get",description="Load a bounded section of the one primary Skill selected by proc_skill_search. Only registered cards are addressable. Use offset with next_offset for long skills; do not request multiple unrelated skills or dump all cards into context. Returns real imported SKILL.md content plus local path.")
def proc_skill_get(skill_id:str,offset:int=0,max_chars:int=16000)->dict:
    return _proc(lambda:ctx.procedural.skill_get(skill_id,offset,max_chars))

@mcp.tool(name="proc_run_start",description="Start a generic AI3D V1 procedural modeling run. Creates isolated persistent state/evidence; does not launch a generator. reference_mode='reference_guided' (default) lets the LLM exercise design judgment guided by the reference; 'reference_locked' for explicit faithful orthographic/template matching; 'expressive_scene' for landscapes/atmosphere where composition/mood outrank physical assembly. physical_assembly=True is task-scoped only for objects the user wants assembled (machines/spacecraft); it makes connectivity/assembly readability a top review priority. Landscapes/abstract art should leave it False. Record actual reference understanding and plan with proc_run_plan.")
def proc_run_start(reference_path:str,project_id:str,description:str="",run_id:str|None=None,deliver_root:str|None=None,reference_mode:str="reference_guided",physical_assembly:bool=False)->dict:
    return _proc(lambda:ctx.procedural.start(reference_path,project_id,description,run_id,deliver_root,reference_mode,physical_assembly))

@mcp.tool(name="proc_run_plan",description="Validate and persist the generic ReferenceBrief and PartGraph/RoutePlan (strict local JSON Schemas, unique acyclic parts, known build order). Call only after real multimodal reference inspection. Transitions understanding -> blockout and records G0/G1 as planner-declared evidence. For C3/C4 reference_guided or physical_assembly, preserve macro topology/scale/subsystem diversity rather than simplifying to a neat low-complexity design. For expressive scenes prioritize composition/mood instead.")
def proc_run_plan(run_id:str,reference_brief:dict,part_graph:dict,planner:str="")->dict:
    return _proc(lambda:ctx.procedural.plan(run_id,reference_brief,part_graph,planner))

@mcp.tool(name="proc_record_build",description="Record a part modeling attempt/version after actual Blender MCP work. part_id must exist in PartGraph. Optional script path is hashed as provenance. Use for per-part building; complete rework rounds are counted separately.")
def proc_record_build(run_id:str,part_id:str,version:str,summary:str,script_path:str|None=None,qa:dict|None=None)->dict:
    return _proc(lambda:ctx.procedural.record_build(run_id,part_id,version,summary,script_path,qa))

@mcp.tool(name="proc_record_gate",description="Persist a technical stage gate with real evidence files. Allowed gates: G2_BLOCKOUT (actual gray/blockout render evidence), G3_ASSEMBLY (assembled scene evidence), TECH_QA. G0/G1 belong to proc_run_plan. Visual approval is never inferred from these gates.")
def proc_record_gate(run_id:str,gate:str,passed:bool,evidence:list[str]|None=None,notes:str="")->dict:
    return _proc(lambda:ctx.procedural.record_gate(run_id,gate,passed,evidence,notes))

@mcp.tool(name="proc_begin_review",description="Freeze an actual final assembled render as the evidence packet for round N and set AWAITING_VISUAL_REVIEW. Requires passed G2_BLOCKOUT, G3_ASSEMBLY and TECH_QA. The outer multimodal agent must actually view this render against the reference.")
def proc_begin_review(run_id:str,render_path:str)->dict:
    return _proc(lambda:ctx.procedural.begin_review(run_id,render_path))

@mcp.tool(name="proc_submit_review",description="Submit structured visual findings for the frozen render. Before 3 completed rework rounds assessment='accept' is rejected with EARLY_ACCEPTANCE_BLOCKED. Choose assessment='rework' with at least one open evidence-based finding. Previously opened findings stay tracked until explicitly resubmitted as resolved with evidence; accept is rejected with OPEN_FINDINGS_REMAIN otherwise. For reference_guided C3/C4 do not sacrifice reference design grammar/complexity for tidy symmetry; in physical_assembly mode darkening/shrinking a support is not closure unless real attachment is validated. Does not itself edit geometry.")
def proc_submit_review(run_id:str,reviewer:str,assessment:str,summary:str,findings:list[dict])->dict:
    return _proc(lambda:ctx.procedural.submit_review(run_id,reviewer,assessment,summary,findings))

@mcp.tool(name="proc_complete_rework",description="After actually applying the requested Blender changes and re-running technical QA, close the current rework round. Requires summary, qa={passed:true,...}, and changed_paths including at least one real changed .blend/.py/geometry artifact whose content hash differs. Increments completed rounds; then produce and inspect a NEW final render with proc_begin_review. Merely changing a render/image does not count.")
def proc_complete_rework(run_id:str,summary:str,changed_paths:list[str],qa:dict)->dict:
    return _proc(lambda:ctx.procedural.complete_rework(run_id,summary,changed_paths,qa))

@mcp.tool(name="proc_deliver",description="Finalize a generic procedural run only after final visual acceptance and >=3 completed real rework rounds. Requires final existing files including editable .blend. Writes immutable delivery manifest with hashes and review history; incomplete QA/visual gates remain blocking.")
def proc_deliver(run_id:str,summary:str,deliverables:list[str])->dict:
    return _proc(lambda:ctx.procedural.deliver(run_id,summary,deliverables))

@mcp.tool(name="proc_run_status",description="Read the AI3D V1 generic procedural run: stage, parts/build counts, gates, pending findings, completed/remaining rework rounds, event hash head and delivery. Read-only.")
def proc_run_status(run_id:str)->dict:
    return _proc(lambda:ctx.procedural.status(run_id))

# Preserve the legacy health contract while exposing the new integrated runtime and exact tool list.
_legacy_health=Context.health
def _v1_health(self):
    d=_legacy_health(self)
    d["product"]="AI3D Studio"; d["version"]="V1"; d["server"]["version"]=SERVER_VERSION
    d["mode"]="AI3D_STUDIO_V1_PROCEDURAL_PLUS_LEGACY_MVP"
    d["tools"]=TOOLS; d["mvp"]["tools"]=MVP_TOOLS; d["procedural"]=self.procedural.info()
    d["modeling_execution_enabled"]=True
    d["modeling_execution_note"]="New generic modeling uses proc_* state + on-demand Skills + outer LLM through Blender MCP. Retained mvp_* runs fresh headless engine/drone Workers. No generative 3D model is called."
    return d
Context.health=_v1_health

def main(argv=None):
    global ctx
    ap=argparse.ArgumentParser(); ap.add_argument("--profile",choices=["codex","dsh","test"],required=True); ap.add_argument("--home",required=True); a=ap.parse_args(argv); home=__import__("os").environ.get("AI3D_RUNTIME_HOME") or a.home; ctx=Context(a.profile,home); mcp.run(transport="stdio")
if __name__=="__main__": main()
