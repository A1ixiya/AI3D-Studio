"""Read-only runtime handshake used to verify a shared stable release."""
from __future__ import annotations

import json
import os
import platform
import sys

from .version import __version__, RELEASE_CHANNEL_CONTENT

HEALTH_PROTOCOL = "ai3d.health.v1"


def health_payload() -> dict[str, object]:
    payload: dict[str, object] = {
        "protocol": HEALTH_PROTOCOL,
        "toolkit_version": __version__,
        "content_scope": RELEASE_CHANNEL_CONTENT,
        "pid": os.getpid(),
        "python_version": platform.python_version(),
        "python_executable": sys.executable,
        "read_only": True,
    }
    try:
        import bpy  # type: ignore
        payload.update({
            "blender_version": bpy.app.version_string,
            "blender_binary_path": bpy.app.binary_path,
            "background": bool(bpy.app.background),
        })
    except ImportError:
        payload["blender_version"] = None
    return payload


def health_line() -> str:
    return "AI3D_HEALTH " + json.dumps(health_payload(), ensure_ascii=False, sort_keys=True)
