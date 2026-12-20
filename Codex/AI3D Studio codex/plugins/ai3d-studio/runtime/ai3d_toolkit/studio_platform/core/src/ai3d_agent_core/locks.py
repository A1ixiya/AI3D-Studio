"""Version, dependency, adapter, Skill and license metadata for immutable runtime locks."""
from importlib import metadata as importlib_metadata
import hashlib
import json
import platform
import re
from pathlib import Path

from .contracts import ContractError
from .version import __version__ as CORE_VERSION, CORE_API_VERSION, CORE_LICENSE


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _license_label(meta):
    value = meta.get("License-Expression") or meta.get("License") or ""
    value = " ".join(value.split())
    if value and value.upper() != "UNKNOWN" and len(value) <= 180:
        return value
    labels = [c.rsplit(" :: ", 1)[-1] for c in (meta.get_all("Classifier") or []) if c.startswith("License ::")]
    return "; ".join(dict.fromkeys(labels)) or "UNSPECIFIED"


def _source_label(meta, name):
    home = (meta.get("Home-page") or "").strip()
    if home:
        return home
    for item in meta.get_all("Project-URL") or []:
        if "," in item:
            label, url = item.split(",", 1)
            if label.strip().lower() in ("homepage", "source", "repository", "documentation"):
                return url.strip()
    return "installed-python-distribution:" + name


def collect_runtime_dependencies(seed_distributions=("mcp", "jsonschema")):
    """Lock the installed non-extra dependency closure for the actual host interpreter.

    Versions and licenses are read from installed distribution metadata. A missing direct
    dependency is a hard error; platform/marker-conditional transitive packages that are not
    installed are simply absent from this Windows lock.
    """
    queue = list(seed_distributions)
    direct = {re.sub(r"[-_.]+", "-", s).lower() for s in seed_distributions}
    seen = set()
    items = []
    while queue:
        requested = queue.pop(0)
        canonical = re.sub(r"[-_.]+", "-", requested).lower()
        if canonical in seen:
            continue
        seen.add(canonical)
        try:
            dist = importlib_metadata.distribution(requested)
        except importlib_metadata.PackageNotFoundError as exc:
            if canonical in direct:
                raise ContractError("required runtime distribution is not installed: " + requested) from exc
            continue
        meta = dist.metadata
        display_name = meta.get("Name") or requested
        items.append({
            "name": display_name,
            "version": dist.version,
            "license": _license_label(meta),
            "source": _source_label(meta, display_name),
        })
        for requirement in dist.requires or []:
            if re.search(r";\s*extra\s*==", requirement):
                continue
            match = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement)
            if match:
                queue.append(match.group(1))
    items.sort(key=lambda d: (d["name"].lower(), d["version"]))
    python = {
        "name": "CPython",
        "version": platform.python_version(),
        "license": "PSF-2.0",
        "source": "https://www.python.org/",
    }
    return [python] + items


def runtime_adapter_identity(platform_root, profile):
    """Return the manifest identity actually loaded for this MCP host profile."""
    platform_root = Path(platform_root).resolve()
    if profile == "dsh":
        manifest = platform_root / "adapters" / "dsh" / "ai3d-studio-dsh" / "package.json"
    elif profile == "codex":
        manifest = platform_root / "adapters" / "codex" / "marketplace" / "plugins" / "ai3d-studio" / ".codex-plugin" / "plugin.json"
    elif profile == "test":
        token = ("ai3d-test-harness:" + CORE_VERSION).encode("utf-8")
        return {
            "name": "ai3d-test-harness",
            "version": CORE_VERSION,
            "license": CORE_LICENSE,
            "manifest_sha256": hashlib.sha256(token).hexdigest(),
        }
    else:
        raise ContractError("unknown adapter profile: " + str(profile))
    if not manifest.is_file():
        raise ContractError("adapter manifest missing: " + str(manifest))
    data = json.loads(manifest.read_text(encoding="utf-8"))
    result = {
        "name": data["name"],
        "version": data["version"],
        "license": data["license"],
        "manifest_sha256": sha256_file(manifest),
        "manifest_path": str(manifest),
    }
    return result


def skill_lock_entries(registry):
    """Capture immutable manifest identity, maturity, dispatch state, license and source."""
    entries = []
    for skill_id in registry.query():
        m = registry.get(skill_id)
        dispatchable = bool(m.get("dispatchable") and m.get("dispatch", {}).get("enabled"))
        entries.append({
            "id": m["id"],
            "version": m["version"],
            "manifest_sha256": m["_manifest_sha256"],
            "maturity": m["maturity"],
            "channel": "experimental",
            "dispatchable": dispatchable,
            "license": m["license"],
            "source": m["source"],
        })
    return entries


def release_lock_document(store, *, agent_profile, channel, adapter, runtime_dependencies, skills):
    if agent_profile not in ("codex", "dsh", "shared"):
        raise ContractError("lock agent_profile must be codex, dsh or shared")
    artifacts = []
    for m in store.list():
        artifacts.append({
            "artifact_id": m["artifact_id"],
            "version": m["version"],
            "kind": m["kind"],
            "sha256": m["sha256"],
            "bytes": m["bytes"],
        })
    artifacts.sort(key=lambda a: (a["artifact_id"], a["version"]))
    lock = {
        "schema_version": "1.0",
        "created_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "agent_profile": agent_profile,
        "channel": channel,
        "core": {
            "version": CORE_VERSION,
            "api": CORE_API_VERSION,
            "license": CORE_LICENSE,
            "producer": "ai3d_agent_core",
        },
        "adapter": dict(adapter),
        "runtime_dependencies": list(runtime_dependencies),
        "skills": list(skills),
        "artifacts": artifacts,
    }
    store.schemas.validate("release-lock-v1", lock)
    return lock
