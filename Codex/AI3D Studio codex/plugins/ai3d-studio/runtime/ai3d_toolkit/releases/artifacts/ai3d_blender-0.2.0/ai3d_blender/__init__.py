"""AI3D Toolkit Blender runtime package. v0.2.0 is the P2 pilot hard-surface core."""
from .version import __version__, RELEASE_CHANNEL_CONTENT
from .contracts import (
    ArtifactRef, CheckpointRef, ErrorCode, JobRecord, OperationResult, OperationStatus,
    RESULT_PROTOCOL, CHECKPOINT_PROTOCOL, success, failure, indeterminate,
    classify_mcp_text, result_marker, parse_marked_result,
)
from .diagnostics import health_payload, health_line, HEALTH_PROTOCOL

__all__ = [
    "__version__", "RELEASE_CHANNEL_CONTENT", "ArtifactRef", "CheckpointRef", "ErrorCode",
    "JobRecord", "OperationResult", "OperationStatus", "RESULT_PROTOCOL", "CHECKPOINT_PROTOCOL",
    "success", "failure", "indeterminate", "classify_mcp_text", "result_marker",
    "parse_marked_result", "health_payload", "health_line", "HEALTH_PROTOCOL",
]
