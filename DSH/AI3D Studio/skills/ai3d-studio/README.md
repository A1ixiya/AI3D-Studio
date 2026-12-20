# AI3D procedural modeling skill pack

这是 AI3D Studio 通用「大模型 + Blender MCP 程序化建模」的共享技能母版，不依赖 DSH 或 Codex 任一外壳，不包含生成式 3D 模型。

## 入口

- `SKILL.md`：总技能、硬规则、完整施工顺序与验收门。
- `references/REFERENCE_ANALYSIS.md`：看图、复杂度分级、通用 PartGraph。
- `references/SKILL_ROUTING.md`：模型能力、程序化 Skill 家族、路由与失败回退。
- `references/BLENDER_MODELING_PLAYBOOK.md`：Blender MCP 执行、命名、参数化、重复实例、材质和代码检查点。
- `references/VISUAL_REWORK_AND_QA.md`：技术 QA、真实渲染对照、finding、至少三轮返工与回滚。
- `references/SPACE_STATION_CASE.md`：复杂空间站的应用示例，强调不是固定配方。
- `references/GITHUB_SKILL_SURVEY.md`：2026-12 对公开 Blender Agent Skills 的核对与可复用结论。
- `references/SKILL_RETRIEVAL.md`：渐进披露、硬过滤、单主选检索与上下文预算协议。
- `references/WORKFLOW_SKILL_MATRIX.md`：从 S0 预检到 S20 交付的全流程 Skill 协作矩阵、条件分支、多模型分工、失败重路由。
- `registry/skill_cards.json`：首批 19 张能力卡与 4 个禁止自动加载的顶层入口。
- `registry/stage_skill_matrix.json`：同上的机器可读阶段绑定，供 AI3D orchestrator 逐步查询与交接。
- `scripts/skill_router.py`：纯标准库检索原型，已通过参考理解/桁架/简单面板/材料/磨损审计/几何验证/导出/正交模板 8 个路由样例；`vendor/` 已固定导入 cc 全部30技能和 Xliu 15技能正文/脚本，19张卡片可用性为 `available`。
- `schemas/*.json`：可机读的 ReferenceBrief、PartGraph/RoutePlan、视觉 finding、轮次记录。

## 使用前提

1. 执行模型能读图片，并能通过工具读取本技能文件；不能看图时不得声称通过视觉验收。
2. 一个实际可用的 Windows Blender MCP，提供执行建模代码、场景查询和返回真实图像的能力。这里只定义方法，不会自动启动 Blender 或替代 MCP 工具。
3. 工作在专用工程/集合中，有可写输出目录和检查点；不要让自由的探索脚本改坏用户场景。
4. 「至少三轮」是视觉优化轮次的硬门，不等于连续三次运行同一个脚本，也不是三次颜色微调。

## 当前状态

- 本目录是共享母版。AI3D Studio V1 的 MCP 运行时另有 `proc_skill_search/get` 与 `proc_run_*` 状态机；DSH Host 将本总 Skill 注册进原生技能目录。独立目录本身不启动 MCP/Blender。
- `vendor/` 的两套技能正文已导入并记录归档 SHA-256；顶层外部 orchestrator 保留作来源审计但不自动加载。`references/SKILL_ROUTING.md` 中的通用硬表面/桁架/翼组 helper 仍需后续继续实现或由模型用 `bpy/bmesh` 生成，不伪造工具调用。
- 尚无证据表明任何 LLM 已用本母版自主重建参考空间站；真实建模质量必须用参考图做阶段验收，文档与路由测试不等于质量认证。
