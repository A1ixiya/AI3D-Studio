"""Agent-neutral technical contracts for AI3D Toolkit operations.

This is an interface/contracts release only. It contains no modeling generators.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
import hashlib
import json
from typing import Any

RESULT_PROTOCOL = "ai3d.result.v1"
CHECKPOINT_PROTOCOL = "ai3d.checkpoint.v1"


class ErrorCode(str, Enum):
    OK = "OK"
    INVALID_INPUT = "INVALID_INPUT"
    MCP_UNAVAILABLE = "MCP_UNAVAILABLE"
    BLENDER_UNAVAILABLE = "BLENDER_UNAVAILABLE"
    EXECUTION_ERROR = "EXECUTION_ERROR"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    UNCERTAIN_OUTCOME = "UNCERTAIN_OUTCOME"
    CANCELLED = "CANCELLED"


class OperationStatus(str, Enum):
    OK = "ok"
    ERROR = "error"
    INDETERMINATE = "indeterminate"


@dataclass(frozen=True)
class ArtifactRef:
    path: str
    sha256: str
    size_bytes: int
    role: str = "output"


@dataclass(frozen=True)
class OperationResult:
    operation_id: str
    status: OperationStatus
    code: ErrorCode
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    artifacts: tuple[ArtifactRef, ...] = ()
    owned_objects: tuple[str, ...] = ()
    checkpoint: str | None = None
    protocol: str = RESULT_PROTOCOL

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["status"] = self.status.value
        result["code"] = self.code.value
        return result

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)


def success(operation_id: str, data: dict[str, Any] | None = None, **kwargs: Any) -> OperationResult:
    return OperationResult(operation_id, OperationStatus.OK, ErrorCode.OK, data=data or {}, **kwargs)


def failure(operation_id: str, code: ErrorCode, message: str, **kwargs: Any) -> OperationResult:
    return OperationResult(operation_id, OperationStatus.ERROR, code, message, **kwargs)


def indeterminate(operation_id: str, message: str, **kwargs: Any) -> OperationResult:
    """The call may have reached Blender: inspect checkpoint/state before retrying."""
    return OperationResult(operation_id, OperationStatus.INDETERMINATE, ErrorCode.UNCERTAIN_OUTCOME, message, **kwargs)


def classify_mcp_text(text: str) -> tuple[OperationStatus, ErrorCode]:
    """P0 lesson: MCP isError=false does not prove script success."""
    if not isinstance(text, str) or not text.strip():
        return OperationStatus.ERROR, ErrorCode.VERIFICATION_FAILED
    if "Error executing code:" in text or "Communication error with Blender:" in text:
        return OperationStatus.ERROR, ErrorCode.EXECUTION_ERROR
    low = text.lower()
    if ("didn't answer within" in low or "work may still complete" in low or
            "connection to blender lost" in low or
            ("timeout" in low and "blender" in low)):
        return OperationStatus.INDETERMINATE, ErrorCode.UNCERTAIN_OUTCOME
    return OperationStatus.OK, ErrorCode.OK


def result_marker(result: OperationResult, prefix: str = "AI3D_RESULT ") -> str:
    """Stable single-line marker for stdout captured by a runner."""
    return prefix + result.to_json()


def parse_marked_result(text: str, prefix: str = "AI3D_RESULT ") -> dict[str, Any] | None:
    """Extract the last marked JSON object; do not `eval` captured stdout."""
    if not isinstance(text, str):
        return None
    for line in reversed(text.splitlines()):
        at = line.find(prefix)
        if at >= 0:
            try:
                value = json.loads(line[at + len(prefix):])
                return value if isinstance(value, dict) and value.get("protocol") == RESULT_PROTOCOL else None
            except (ValueError, TypeError):
                return None
    return None


@dataclass(frozen=True)
class CheckpointRef:
    checkpoint_id: str
    path: str
    sha256: str
    protocol: str = CHECKPOINT_PROTOCOL


@dataclass(frozen=True)
class JobRecord:
    job_id: str
    state: str
    operation_id: str
    checkpoint_before: str | None = None
    checkpoint_after: str | None = None
    worker_pid: int | None = None
    message: str = ""
    artifacts: tuple[ArtifactRef, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
