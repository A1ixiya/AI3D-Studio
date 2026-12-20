"""Bounded vocabulary shared by the visual-review Skill, MCP service and rework workers."""
from __future__ import annotations
import uuid

VISUAL_REVIEW_SCHEMA = "ai3d.dsh_mvp.visual_review.v1"

# Hard delivery policy: a run may be accepted or exported only after this many completed
# reference-render comparison -> bounded rework -> re-QA -> re-assembly -> re-render iterations.
# This is a floor, not a target: persisted run state cannot lower it.
MIN_REWORK_ROUNDS_BEFORE_DELIVERY = 3
# Total rework budget. The first MIN_REWORK_ROUNDS_BEFORE_DELIVERY iterations are mandatory;
# the remaining budget lets the reviewer keep requesting bounded improvements before the limit.
DEFAULT_MAX_REWORK_ROUNDS = 5


def completed_rework_rounds(visual_review):
    """Completed rework iterations recorded in run.visual_review (0 when absent or unusable)."""
    try:
        return max(0, int((visual_review or {}).get("rework_rounds_completed", 0) or 0))
    except (TypeError, ValueError):
        return 0


def rework_gate(visual_review):
    """Evaluate the hard minimum-rework gate against persisted visual-review state."""
    completed = completed_rework_rounds(visual_review)
    required = MIN_REWORK_ROUNDS_BEFORE_DELIVERY
    return {
        "min_rework_rounds": required,
        "rework_rounds_completed": completed,
        "rework_rounds_remaining": max(0, required - completed),
        "acceptance_allowed": completed >= required,
    }


# Each action is deliberately narrow, deterministic and testable. Unknown visual requests are rejected,
# not translated into arbitrary code or unrestricted geometry parameters.
ALLOWED_VISUAL_ACTIONS = {
    "blade_presence_pass_v1": {
        "target_skill": "mvp.blade_master",
        "intent": "Make the dark forged fan read as distinct broad gray steel blades instead of a near-black cavity; keep the cool-neutral forged response and closed master topology.",
    },
    "cast_detail_pass_v1": {
        "target_skill": "mvp.housing_core",
        "intent": "Break up the smooth camera-facing cast barrel with raised longitudinal stiffening ribs, bolted service covers and dark ventilation/label insets; keep all geometry as closed beveled solids.",
    },
    "harness_integration_pass_v1": {
        "target_skill": "mvp.piping",
        "intent": "Make the upper harness read as installed industrial hoses rather than smooth floating rods: corrugated/braided surface rhythm, visible collars/couplings and attachment clamps on selected decorative lines.",
    },
    "spinner_presence_pass_v1": {
        "target_skill": "mvp.rotor_hub_spinner",
        "intent": "Lift the spinner from black-chrome contrast to a readable satin forged steel midtone with sharper soft highlight separation while keeping hub darker.",
    },
    "lighting_contrast_pass_v1": {
        "target_skill": "mvp.assembly",
        "intent": "Raise the actual Cycles preview's tonal range and mechanical detail readability: stronger large cool key and rear rim, a clean low cool fan fill, slightly brighter warm practicals, and a modest exposure lift. Geometry and module topology stay unchanged; no tan/warm cast is allowed on the fan blades.",
    },
    "drone_cargo_patina_pass_v1": {
        "target_skill": "mvp.drone_cargo",
        "intent": "Deepen the cargo container from light tan toward dark aged rust-brown/chocolate panels with stronger contrast against the pale cage; keep beveled petals, rails, hoops and all topology unchanged.",
    },
    "drone_sensors_lens_richness_pass_v1": {
        "target_skill": "mvp.drone_sensors",
        "intent": "Give the six warm sensor lenses richer golden-amber color instead of pale cream, with a deeper dark bezel contrast; geometry and lens count stay unchanged.",
    },
    "drone_tool_emissive_pass_v1": {
        "target_skill": "mvp.drone_emitters",
        "intent": "Deepen mining-laser blue-violet glass, make engine vents richer hot orange instead of pale peach, and saturate amber status strips while keeping the ivory shells neutral and all topology unchanged.",
    },
}

TARGET_TO_ACTION = {v["target_skill"]: k for k, v in ALLOWED_VISUAL_ACTIONS.items()}


def validate_submission(reviewer, assessment, summary, findings):
    if not str(reviewer or "").strip():
        raise ValueError("reviewer is required")
    if assessment not in ("rework", "accept"):
        raise ValueError("assessment must be 'rework' or 'accept'")
    if not isinstance(findings, list):
        raise ValueError("findings must be a list")
    if assessment == "accept" and findings:
        raise ValueError("accept assessment cannot carry open rework findings")
    if assessment == "rework" and not findings:
        raise ValueError("rework assessment needs at least one bounded finding")
    out = []
    for i, raw in enumerate(findings):
        if not isinstance(raw, dict):
            raise ValueError("finding must be an object")
        action = str(raw.get("action", "")).strip()
        if action not in ALLOWED_VISUAL_ACTIONS:
            raise ValueError(f"finding {i}: unsupported bounded visual action {action!r}")
        target = str(raw.get("target_skill", "")).strip()
        expected = ALLOWED_VISUAL_ACTIONS[action]["target_skill"]
        if target != expected:
            raise ValueError(f"finding {i}: action {action} targets {expected}, not {target!r}")
        area = str(raw.get("area", "")).strip()
        observation = str(raw.get("observation", "")).strip()
        requested = str(raw.get("requested_change", "")).strip()
        if not area or not observation or not requested:
            raise ValueError(f"finding {i}: area, observation and requested_change are required")
        priority = str(raw.get("priority", "high"))
        if priority not in ("blocker", "high", "medium", "low"):
            raise ValueError(f"finding {i}: invalid priority {priority!r}")
        out.append({
            "finding_id": f"VR-R{int(raw.get('_round', 0)):02d}-{i+1:02d}",
            "target_skill": target, "action": action, "area": area, "priority": priority,
            "observation": observation, "requested_change": requested,
            "evidence_regions": [str(x) for x in raw.get("evidence_regions", [])],
            "bounded_action_intent": ALLOWED_VISUAL_ACTIONS[action]["intent"],
            "status": "OPEN",
        })
    return {"reviewer": str(reviewer).strip(), "assessment": assessment, "summary": str(summary or ""), "findings": out}
