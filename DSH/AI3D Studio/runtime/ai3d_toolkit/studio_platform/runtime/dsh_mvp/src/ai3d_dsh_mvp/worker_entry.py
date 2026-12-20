"""Blender worker entry helper imported by the manifest worker_entry scripts."""
def run(skill_id):
    try:
        from .parts_v2 import run as _run
        return _run(skill_id)
    except Exception:
        import sys, traceback
        traceback.print_exc()
        raise SystemExit(1)

__all__ = ["run"]
