#!/usr/bin/env python3
"""Deterministic AI3D Skill Retriever prototype. Standard library only; never executes a skill."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

STAGES = {"understanding","planning","blockout","modeling","detail","assembly","surfacing","lighting","systems","render","review","rework","validation","export","delivery"}
COST_PENALTY={"low":0,"medium":2,"high":6}


def normalize(values):
    return {str(x).strip().lower().replace("-","_").replace(" ","_") for x in (values or []) if str(x).strip()}


def route(query,catalog,top_k=1):
    if top_k<1 or top_k>2: raise ValueError("top_k must be 1 or 2")
    stage=str(query.get("stage","")).strip().lower()
    if stage not in STAGES: raise ValueError("query.stage must be one of "+", ".join(sorted(STAGES)))
    qtags=normalize(query.get("tags",[])); qtypes=normalize(query.get("object_types",[])); qtools=normalize(query.get("available_tools",[]))
    ref=str(query.get("reference_type","any")).strip().lower(); complexity=str(query.get("complexity","C2")).upper(); latency=str(query.get("preferred_latency","standard")).lower()
    excluded=[]; ranked=[]
    for c in catalog["cards"]:
        cid=c["id"]
        if stage not in c.get("stages",[]): excluded.append({"id":cid,"reason":"stage_mismatch"}); continue
        if qtools and not normalize(c.get("requires_tools",[])).issubset(qtools): excluded.append({"id":cid,"reason":"missing_required_tools"}); continue
        modes=c.get("input_modes",[])
        # "reference_locked" is a general capability (honor the user's supplied reference),
        # not one specific modality. Specialized format locks (orthographic, atlas, wireframe)
        # still have to match explicitly.
        reference_ok=(ref=="any" or ref in modes or ("reference_locked" in modes and ref not in ("none","")))
        if not reference_ok: excluded.append({"id":cid,"reason":"reference_type_incompatible:"+ref}); continue
        if c.get("availability") not in ("available","pending_import"): excluded.append({"id":cid,"reason":"backend_unavailable"}); continue
        ctags=normalize(c.get("tags",[])); ctypes=normalize(c.get("object_types",[])); cost=c.get("cost","medium")
        tag_hits=sorted(qtags & ctags); type_hits=sorted(qtypes & ctypes)
        score=50.0 + 12.0*len(tag_hits) + 4.0*len(type_hits) - COST_PENALTY.get(cost,2)
        if complexity in ("C1","C2"):
            score += {"low":4,"medium":1,"high":-10}.get(cost,0)
        elif complexity in ("C3","C4"):
            score += {"low":0,"medium":1,"high":4}.get(cost,0)
        if latency=="fast": score += {"low":4,"medium":0,"high":-10}.get(cost,0)
        elif latency=="thorough": score += {"low":-4,"medium":0,"high":4}.get(cost,0)
        if query.get("preferred_sources"):
            pref=normalize(query["preferred_sources"])
            if normalize([c.get("source","")]) & pref or normalize([c.get("source","").split("/")[-1]]) & pref: score += 3
        ranked.append({"id":cid,"score":round(score,1),"matched_stage":stage,"matched_tags":tag_hits,"matched_object_types":type_hits,"cost":cost,"availability":c.get("availability"),"path":c["path"],"source_module":c["source"],"summary":c["summary"],"role":"primary" if False else "candidate"})
    ranked.sort(key=lambda x:(-x["score"],x["id"]))
    selected=ranked[:top_k]
    if selected:
        selected[0]["role"]="primary"
        for x in selected[1:]: x["role"]="allowed_secondary_only_if_complementary"
        top=selected[0]
        if top["score"]<50: warnings=["low_confidence_match: prefer AI3D native methods and record skill gap"]
        elif top["availability"]!="available": warnings=["external skill body is pending_import; route is planning evidence only until pinned source is installed"]
        else: warnings=[]
    else: warnings=["no_confident_match: use AI3D core methods or add a new bounded helper; do not force an unrelated skill"]
    return {"schema":"ai3d.skill_route.v1","stage":stage,"query_tags":sorted(qtags),"selected":selected,"excluded_count":len(excluded),"excluded_sample":excluded[:8],"never_auto_load":[x["id"] for x in catalog["never_auto_load"]],"warnings":warnings,"instruction":"Load only selected primary body/relevant sections. Never concatenate both external orchestrators or all registry cards. AI3D core owns state, findings and >=3 rework rounds."}


def main(argv=None):
    try: sys.stdout.reconfigure(encoding="utf-8")
    except Exception: pass
    ap=argparse.ArgumentParser(description=__doc__); g=ap.add_mutually_exclusive_group(required=True); g.add_argument("--query",help="JSON query string"); g.add_argument("--query-file",type=Path,help="UTF-8 JSON file"); ap.add_argument("--registry",type=Path,default=Path(__file__).resolve().parents[1]/"registry"/"skill_cards.json"); ap.add_argument("--top-k",type=int,default=1); ap.add_argument("--pretty",action="store_true"); a=ap.parse_args(argv)
    q=json.loads(a.query) if a.query else json.loads(a.query_file.read_text(encoding="utf-8-sig")); catalog=json.loads(a.registry.read_text(encoding="utf-8")); result=route(q,catalog,a.top_k); print(json.dumps(result,ensure_ascii=False,indent=2 if a.pretty else None))


if __name__=="__main__": main()
