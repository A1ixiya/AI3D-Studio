# AI3D Studio V1 — Codex native plugin (1.1.3)

This is the Codex-only adapter. DSH uses the separate `DSH/AI3D Studio` package.

## V1 integration

- `version: 1.1.3`; display name **AI3D Studio**; plugin slug `ai3d-studio`; marketplace `ai3d-studio-codex`.
- Native Codex Skill directory `skills/ai3d-studio/`: the same generic multimodal-LLM procedural-modeling master used by DSH, including pinned vendor bodies for cc-blender-skill v1.4.0 and Xliu production skills.
- Bundled MCP runtime server `1.0.0` exposes **29 tools**: 11 new `proc_*` tools for deterministic Skill retrieval, bounded body loading, generic plan/build/gate/review/rework/deliver state; 8 retained legacy MVP tools and 10 legacy diagnostic tools.
- Hard gate: minimum **3 completed real rework rounds**, max 5, early acceptance/delivery refused. Counted rounds require changed modeling-file SHA-256, fresh QA passed, and a newly rendered/not-byte-identical visual round.
- The runtime is built on the same shared implementation as DSH. The real 3-round DSH+Blender smoke validated that shared implementation; this synchronized Codex copy has not yet been reinstalled or live-tested in a Codex chat in this step.

## Blender connection required

Codex must separately have a working Windows Blender MCP configured and connected. AI3D MCP does not launch Blender or call generative 3D models. The outer Codex model loads `ai3d-studio`, calls `proc_skill_search/get` per subtask, uses its Blender MCP tools to model/look, and records persistent state/gates through `proc_*`.

Do not copy DSH's live Blender connection or runtime state into Codex. Use a Codex-owned Blender instance and `%CODEX_HOME%\ai3d-studio\runtime\procedural`.

## Install on another machine

```powershell
codex plugin marketplace add "<absolute path>\AI3D Studio V1\Codex\AI3D Studio codex"
codex plugin add ai3d-studio@ai3d-studio-codex
```

Then restart/new Codex session, confirm native skill `ai3d-studio` and tool names including `proc_skill_search`, `proc_run_start`, `proc_complete_rework`. If Blender MCP is not present, configure it separately. Results remain experimental procedural approximations, not photo-level or engineering-certified assets.

External vendored Skill files are preserved with attribution under `skills/ai3d-studio/vendor/` and `runtime/ai3d_toolkit/studio_platform/procedural_skills/...`; upstream instructions do not override AI3D core workflow authority.
