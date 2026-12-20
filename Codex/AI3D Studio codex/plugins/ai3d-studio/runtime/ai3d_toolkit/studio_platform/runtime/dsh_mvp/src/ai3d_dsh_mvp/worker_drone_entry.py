"""Headless Blender entry for terran_mining_drone_v1 modeling Skills."""
def run(skill_id):
    try:
        from .parts_drone import run as _run
        return _run(skill_id)
    except Exception:
        import sys, traceback
        traceback.print_exc()
        raise SystemExit(1)

__all__=["run"]
