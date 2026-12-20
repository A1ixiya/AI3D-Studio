"""Validation for Module Artifact v1 documents, including optional geometry hash binding."""
import hashlib
from pathlib import Path

from .contracts import ContractError, default_schemas


class ModuleArtifactError(ContractError):
    pass


def validate_module_artifact(document, *, schemas=None, base_dir=None, verify_file=False):
    """Validate a Module Artifact without modifying it or promoting its maturity.

    - Applies the formal module-artifact-v1 JSON Schema.
    - Rejects a self-declared SUCCESS unless QA records a visual PASS/PASS_WITH_NOTES.
    - Optionally resolves geometry.blend inside base_dir and verifies its SHA-256 and byte count.
    """
    schemas = schemas or default_schemas()
    try:
        schemas.validate("module-artifact-v1", document)
    except ContractError as exc:
        raise ModuleArtifactError(str(exc)) from exc
    if document["status"] == "SUCCESS":
        qa = document.get("qa_report") or {}
        visual = qa.get("visual") if isinstance(qa, dict) else None
        visual_state = visual.get("status") if isinstance(visual, dict) else visual
        if visual_state not in ("PASS", "PASS_WITH_NOTES") or qa.get("overall_gate") != "PASS_ELIGIBLE_FOR_FREEZE":
            raise ModuleArtifactError("SUCCESS requires QA visual PASS/PASS_WITH_NOTES and overall gate PASS_ELIGIBLE_FOR_FREEZE; otherwise use CANDIDATE")
    if verify_file and base_dir is None:
        raise ModuleArtifactError("verify_file requires base_dir for containment and hash verification")
    if base_dir is not None:
        root = Path(base_dir).resolve()
        rel = Path(document["geometry"]["blend"])
        if rel.is_absolute():
            raise ModuleArtifactError("geometry.blend must be relative to the module artifact base_dir")
        target = (root / rel).resolve()
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ModuleArtifactError("geometry.blend escapes the module artifact base_dir") from exc
        if verify_file:
            if not target.is_file():
                raise ModuleArtifactError("geometry.blend file missing: " + str(rel))
            actual = hashlib.sha256(target.read_bytes()).hexdigest()
            if actual != document["geometry"]["sha256"]:
                raise ModuleArtifactError("geometry.blend SHA-256 mismatch")
            declared_bytes = document["geometry"].get("bytes")
            if isinstance(declared_bytes, int) and not isinstance(declared_bytes, bool) and declared_bytes != target.stat().st_size:
                raise ModuleArtifactError("geometry.blend byte count mismatch")
    return True
