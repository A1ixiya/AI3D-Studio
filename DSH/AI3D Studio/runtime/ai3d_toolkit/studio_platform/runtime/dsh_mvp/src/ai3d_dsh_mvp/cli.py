"""CLI for the DSH AI3D Studio experimental MVP workflow (same engine called by mvp_* MCP tools)."""
from __future__ import annotations
import argparse
import json
import sys
import traceback
from pathlib import Path
from .workflow import MvpWorkflow, DEFAULT_PROJECTS, WORKSPACE_ROOT


def _print_summary(run):
    print("AI3D_DSH_MVP_RESULT " + json.dumps({
        "run_id": run["run_id"], "status": run["status"],
        "project_id": run.get("project_id"), "reference": run.get("reference", {}).get("sha256"),
        "module_attempts": {k: [a["version"] + ":" + a["status"] for a in v["attempts"]] for k, v in run.get("modules", {}).items()},
        "defects": [{"id": d["defect_id"], "status": d["status"], "skill": d["responsible_skill"], "version": d.get("detected_in_version"), "repaired_in": d.get("repaired_in_version")} for d in run.get("defects", [])],
        "overall": run.get("overall_qa"), "visual_review": run.get("visual_review"), "delivery": run.get("delivery"),
        "checkpoints": len(run.get("checkpoints", [])),
    }, ensure_ascii=False))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ai3d_dsh_mvp")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--reference", required=True); r.add_argument("--project-id", required=True); r.add_argument("--description", default=""); r.add_argument("--profile", default=None)
    r.add_argument("--home", default=None); r.add_argument("--deliver-root", default=str(DEFAULT_PROJECTS)); r.add_argument("--run-id", default=None); r.add_argument("--blender", default=None)
    q = sub.add_parser("resume"); q.add_argument("--run-id", required=True); q.add_argument("--home", default=None); q.add_argument("--deliver-root", default=None); q.add_argument("--blender", default=None)
    s = sub.add_parser("status"); s.add_argument("--run-id", required=True); s.add_argument("--home", default=None)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "status":
            home = Path(a.home or (WORKSPACE_ROOT / "studio_platform" / "runtime_instances" / "dsh_mvp")).resolve()
            data = json.loads((home / "runs" / a.run_id / "state" / "run.json").read_text(encoding="utf-8"))
            _print_summary(data); return 0
        if a.cmd == "run":
            runner = MvpWorkflow(home=a.home, deliver_root=a.deliver_root, blender_exe=a.blender, run_id=a.run_id, verbose=True)
            run = runner.run_workflow(a.reference, a.project_id, a.description, a.profile)
        else:
            probe = MvpWorkflow(home=a.home, deliver_root=a.deliver_root, blender_exe=a.blender, run_id=a.run_id)
            deliver = a.deliver_root or probe.run.get("deliver_root") or str(DEFAULT_PROJECTS)
            runner = MvpWorkflow(home=a.home, deliver_root=deliver, blender_exe=a.blender, run_id=a.run_id, verbose=True)
            run = runner.run_workflow(None, resume=True)
        _print_summary(run); return 0
    except Exception as exc:
        print("AI3D_DSH_MVP_ERROR " + repr(exc), file=sys.stderr)
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
