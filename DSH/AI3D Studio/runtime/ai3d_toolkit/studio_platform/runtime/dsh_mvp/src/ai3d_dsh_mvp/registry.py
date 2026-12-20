"""Strict local registry for the DSH AI3D Studio MVP experimental Skills."""
from __future__ import annotations
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
SKILL_ROOT = PACKAGE_ROOT / "skills"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class MvpRegistryError(ValueError):
    pass


class MvpSkillRegistry:
    REQUIRED = (
        "skill_id", "version", "category", "domain", "capabilities",
        "input_schema", "output_schema", "dependencies", "worker_entry",
        "qa_entry", "maturity", "dispatch_enabled", "known_limitations",
        "visual_status",
    )

    def __init__(self, root=None):
        self.root = Path(root or SKILL_ROOT).resolve()
        self._skills = {}
        self.errors = []
        self.loaded_utc = None
        self._lock = threading.RLock()
        self.refresh()

    def _validate(self, m, path):
        missing = [k for k in self.REQUIRED if k not in m]
        if missing:
            raise MvpRegistryError("missing required fields: " + ", ".join(missing))
        if not isinstance(m["skill_id"], str) or not m["skill_id"]:
            raise MvpRegistryError("skill_id must be non-empty string")
        for key in ("category", "maturity", "visual_status"):
            if not isinstance(m[key], str) or not m[key]:
                raise MvpRegistryError(key + " must be non-empty string")
        for key in ("domain", "capabilities", "dependencies", "known_limitations"):
            if not isinstance(m[key], list) or (key in ("domain", "capabilities") and not m[key]):
                raise MvpRegistryError(key + " must be a list (non-empty for domain/capabilities)")
        for key in ("input_schema", "output_schema", "worker_entry", "qa_entry", "version"):
            if not isinstance(m[key], str) or not m[key]:
                raise MvpRegistryError(key + " must be non-empty string")
        if not isinstance(m["dispatch_enabled"], bool):
            raise MvpRegistryError("dispatch_enabled must be bool")
        if m["maturity"] not in ("EXPERIMENTAL", "PILOT", "STABLE"):
            raise MvpRegistryError("unknown maturity " + m["maturity"])
        if m["visual_status"] not in ("NOT_REVIEWED", "WAITING_REVIEW", "PASS", "PASS_WITH_NOTES", "FAIL"):
            raise MvpRegistryError("unknown visual_status " + m["visual_status"])
        worker = m["worker_entry"].split("#", 1)[0]
        qa = m["qa_entry"].split("#", 1)[0]
        for entry in (worker, qa):
            if not (PACKAGE_ROOT / entry).is_file():
                raise MvpRegistryError("entry file does not exist: " + entry)
        return True

    def refresh(self):
        with self._lock:
            loaded = {}
            errors = []
            for path in sorted(self.root.glob("*.json")):
                try:
                    m = json.loads(path.read_text(encoding="utf-8"))
                    self._validate(m, path)
                    sid = m["skill_id"]
                    if sid in loaded:
                        raise MvpRegistryError("duplicate skill_id " + sid)
                    m = dict(m)
                    m["_manifest_path"] = str(path)
                    m["_manifest_sha256"] = __import__("hashlib").sha256(path.read_bytes()).hexdigest()
                    loaded[sid] = m
                except Exception as exc:
                    errors.append({"path": str(path), "error": str(exc)})
            self._skills = loaded
            self.errors = errors
            self.loaded_utc = utc_now()
            return {"loaded": sorted(loaded), "errors": list(errors), "loaded_utc": self.loaded_utc}

    def list_skills(self, category=None, dispatch_enabled=None):
        with self._lock:
            out = []
            for sid in sorted(self._skills):
                m = self._skills[sid]
                if category and m["category"] != category:
                    continue
                if dispatch_enabled is not None and m["dispatch_enabled"] is not dispatch_enabled:
                    continue
                out.append(dict(m))
            return out

    def get(self, skill_id):
        with self._lock:
            if skill_id not in self._skills:
                raise MvpRegistryError("unknown MVP Skill " + str(skill_id))
            return dict(self._skills[skill_id])

    def describe(self):
        return {
            "registry": "DSH-local AI3D Studio MVP",
            "root": str(self.root),
            "loaded_utc": self.loaded_utc,
            "count": len(self._skills),
            "skills": self.list_skills(),
            "errors": list(self.errors),
        }
