# AI3D Studio V1 — Codex marketplace package

**Codex-only.** DSH uses the separate `DSH/AI3D Studio` package. This outer directory is the local Codex marketplace; the installable plugin is `plugins/ai3d-studio`.

## V1 status

- Marketplace `ai3d-studio-codex`, plugin slug `ai3d-studio`, display name **AI3D Studio**, version `1.1.3`.
- The synchronized runtime was smoke-tested from this exact V1 directory through its relative `cmd.exe → runtime\launch_ai3d_mcp.cmd → bundled Python` chain using a temporary CODEX_HOME: **29 MCP tools**, `agent_profile=codex`, product `AI3D Studio V1`, **19/19 skill cards available**, Xliu reference reconstruction selected for a C4 perspective complex-reference query.
- It is not yet reinstalled into the user's existing Codex cache or exercised in a live Codex chat with a connected Blender MCP. The live three-round real-Blender smoke was done through DSH; Codex uses the same shared Python runtime implementation but still needs its own Blender MCP connection and live acceptance.
- No generative 3D model is included or called.

## Install on a machine

```powershell
codex plugin marketplace add "<absolute path>\AI3D Studio V1\Codex\AI3D Studio codex"
codex plugin add ai3d-studio@ai3d-studio-codex
```

Restart or open a new Codex session. Confirm native skill `ai3d-studio` is discovered. The AI3D MCP `proc_*` tools retrieve one specialist Skill for each subtask and persist generic run state; the outer Codex multimodal model models by calling its separately configured Windows Blender MCP (`execute_blender_code`, `look`, scene queries). Blender is not bundled and AI3D does not auto-start it.

State defaults to `%CODEX_HOME%\ai3d-studio\runtime\procedural`, separate from DSH. At least three real evidence-based rework rounds are enforced before accept/deliver. See `plugins/ai3d-studio/README.md` for tool protocol, boundaries and vendored skill attribution.
