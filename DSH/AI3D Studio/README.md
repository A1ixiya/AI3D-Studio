# AI3D Studio V1 — DSH native bundle

> Windows-native agentic procedural modeling. This directory is the **DeepSeek Harness** adapter only. Codex uses the separate `AI3D Studio codex` package.

## What is integrated in V1

- Native DSH Skill `ai3d-studio`, registered by `index.js` through `ctx.skills.register()`. It appears automatically in the Agent skill catalog and loads through the native `skill` tool.
- MCP Server `1.0.0`: the original 18 engine/drone/diagnostic tools are retained, plus **11 new `proc_*` tools** (29 total).
- On-demand **Skill Retriever**: `proc_skill_search` returns one efficient primary card; `proc_skill_get` returns a bounded real `SKILL.md` section by offset. Nothing dumps all 45 external prompts into context.
- **Pinned local vendor content**: all 30 cc-blender-skill v1.4.0 skill directories and all 15 Xliu blender-production-skills directories, including their references/scripts, under `vendor/`. These are data/instructions only; the MCP server never executes vendored scripts automatically.
- **19 available cards**: engine/drone-specific limitations are replaced for new tasks by generic reference understanding → part modeling → assembly → visual comparison → rework.
- **Generic persistent workflow**: ReferenceBrief/PartGraph validation, part build records, evidence gates, immutable-hash rework tracking, event hash chain and delivery manifests.
- **Hard visual gate**: at least 3 *completed* rework rounds, max 5. Early `accept` or `deliver` is rejected. Each completed round requires at least one changed `.blend/.py/...` modeling artifact with a new SHA-256, fresh QA with `passed:true`, a newly rendered image, and a new review. Image-only edits or byte-identical renders do not count.

## Components used together

The outer DSH multimodal LLM is the modeler. It combines two independent DSH MCP tool families:

```text
AI3D Studio MCP (mcp__ai3d_mvp__*)
  Skill catalog/retrieval, run state, plans, gates, rounds, delivery

Blender MCP (mcp__blender__* on the dedicated DSH Blender)
  execute_blender_code, look/get_addon_status, scene inspection
```

AI3D never invokes image-to-3D or generative 3D models. Geometry is created procedurally in Blender by the outer LLM's Blender tool calls.

## Typical tool chain

1. Load native Skill `ai3d-studio`.
2. `proc_run_start(reference_path, project_id, description)` — does not model by itself; freezes reference hash and creates isolated runtime state.
3. For the current subtask call `proc_skill_search(stage, object_types, reference_type, complexity, tags, top_k=1)`. Only if needed, call `proc_skill_get` for that primary, reading bounded chunks via `next_offset`.
4. Inspect the actual reference, submit `ReferenceBrief` and `PartGraph/RoutePlan` with `proc_run_plan`. Schemas: `<skills>/ai3d-studio/schemas/`.
5. Use Blender MCP for blockout and actual modeling. Persist `proc_record_build`, real render evidence and gates `G2_BLOCKOUT`, `G3_ASSEMBLY`, `TECH_QA`.
6. `proc_begin_review(run_id, final_actual_render)` freezes the round render. Actually inspect it against the reference; `proc_submit_review` accepts `rework` findings. `accept` is rejected before three completed rounds.
7. Apply real edits through Blender MCP, save new `.blend` and/or `.py`, re-run QA. `proc_complete_rework(summary, changed_paths, qa={"passed":true,...})` counts one round only if a modeling artifact hash truly changed.
8. Produce a **new render** with `proc_begin_review`; reuse of the same render bytes is rejected. Review again. After at least three rounds and genuine final visual acceptance, call `proc_deliver` with final files including editable `.blend`.
9. Resume/read state with `proc_run_status(run_id)`.

The runtime stores generic state under `%DSH_HOME%\ai3d-studio-mvp\runtime\procedural\runs\<run_id>`. Default generic deliverables go under its `deliverables/<run_id>` unless `deliver_root` is supplied.

## Important truthfulness and safety boundaries

- `proc_record_gate(passed=true)` and `proc_submit_review(accept)` are declarations by the outer agent, accompanied by files/hashes. The Python runtime validates state/schema/file integrity; it cannot independently judge aesthetic quality or prove pixels were inspected. A separate multimodal Reviewer or human should audit final quality.
- Passing technical QA never implies visual PASS. The runtime cannot run arbitrary shell or bpy code itself; it depends on a working connected Windows Blender MCP.
- External skill bodies retain upstream instructions such as mentions of their own orchestrators. AI3D core explicitly forbids loading `text-to-blender`, `quality-refinement-autoloop`, `blender-production-router` as primary cards; AI3D remains sole workflow authority. If an excerpt mentions upstream authority, AI3D's rules override it.
- Generic helpers (parameterized pressure hull / real truss / solar wing libraries) are methodology targets; the LLM can implement using Blender Python. Having the Skill loaded is not proof that a specific complex space station has been faithfully modeled. Actual modeling quality requires real end-to-end use.

## Provenance

- RobLe3/cc-blender-skill v1.4.0, MIT, archive SHA-256 recorded in `runtime/ai3d_toolkit/studio_platform/procedural_skills/ai3d-studio/vendor/provenance.json`.
- XliuXjianX/blender-production-skills, imported at project direction; upstream README/manifest retained and attribution preserved; no public API license declaration was present at import time.
- Original engine, drone, Core, MCP and this integration remain project-local. Tool telemetry: none added by AI3D. Referenced upstream skills may mention their own tools/telemetry but are not executed.

## Version

- Product: **AI3D Studio**
- Release: **V1**
- DSH package: `@local/ai3d-studio-mvp` `1.0.0`
- MCP Server `1.0.0`; procedural runtime `1.1.1` (task-adaptive modes + unresolved-finding tracking); legacy MVP `0.3.1a1`; Core `0.1.0a2`.
