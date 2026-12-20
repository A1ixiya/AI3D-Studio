# GitHub 上符合“大模型驱动 Blender MCP 程序化建模”的现成技能调研

调研日期：2026-12-20。仅使用公开 README、SKILL.md、仓库元数据；未安装、未复制外部代码，也未做运行 benchmarking。用户随后明确同意参考这两个项目用于插件、许可不作为筛选门槛；详细适配报告见 `AI3D_Toolkit/audits/external_skill_review/ASSESSMENT.md`。

## 结论

有可复用的生产向技能套件，最值得关注的是 MIT 许可、支持 Codex 与双 MCP 后端的 `RobLe3/cc-blender-skill`。它能作为底层建模/材质/渲染/验证知识库的重要参考或依赖。但没有找到一项公开技能能独立证明「单张复杂参考图 → 大模型通用理解 → 几十个独立部件通过 Blender MCP 建完 → 装配 → 至少三轮结构返工达到高保真」这一整套要求。仍需要 AI3D Studio 自己的编排、部件图、模型/Skill 路由、版本和轮次门。

## 1. RobLe3/cc-blender-skill

- 链接：https://github.com/RobLe3/cc-blender-skill
- 仓库元数据：MIT，约260 stars（本次页面读数），v1.4.0；README 声称30个可链式 skills；支持 Codex/Claude Code 与官方 Blender Lab MCP/ahujasid MCP 两种后端。
- 实际结构：顶层 `text-to-blender` 路由，辅助有 modeling/materials/lighting/cameras/rendering/animation/export、reference-to-3d、source-part-segmentation、multiview-fit-loop、fit-repair-optimizer 等。
- 优秀做法：技能按需链式加载；执行代码分块；每次是新命名空间，用稳定对象名跨调用；要求实际 render/screenshot 评审；承认设计质量不等于 build 正确。
- 适配度：工程成熟度与许可最友好，可作为底层 Skill 套件候选或吸收其代码执行/验证规范。
- 边界：README 明示实测聚焦较简单场景（如剑、瓶、椅、灯、头像等6类）；「复杂审美细化」列为 human-driven；线框/模板重建比单张复杂概念图更适合，轮廓 IoU 等假设正交视图；不能把它当空间站已解决。

## 2. XliuXjianX/blender-production-skills

- 链接：https://github.com/XliuXjianX/blender-production-skills
- 定位：面向 Codex，默认 Blender 5.2 LTS 与官方 Blender MCP；有 router、直接曲面建模、程序化系统、几何节点、模拟、材质、几何验证等。
- 优秀做法：以唯一 router 调度；优先正确且简单的原生系统（Boolean/Array/Curve/Modifier），Geometry Nodes只用于确有优势处；有运行时能力探测及验证 artifacts；支持「参考图重建工作流」。
- 边界：README 展示的是若干场景/渲染案例，不等于任意复杂物体全自动通过；本次 API 读取 `license` 为 `null`。用户表示许可不重要，因此不再将其作为技术候选的门槛；实施时保留来源/作者归属，并把它作为重点下层生产知识候选，而非直接冒充原创或原样交出两个竞争 router。

## 3. AhujaSid/mcp-for-blender

- 链接：https://github.com/ahujasid/blender-mcp
- 定位：底层 Blender MCP 执行器/观察工具，提供 execute_blender_code、look、get_scene_info 等，并可接第三方整网生成器；不是通用拆解—建模方法论。
- 适配度：现有 Windows Blender 连接可直接作为本 Skill 的执行层；不要把其 generate_3d 路线作为本流程的建模后端。
- 边界：GPLv3（新版）；再分发/集成需遵守，安全上 execute code 默认强能力，必须用专用场景、备份与受控 Skill。

## 4. sandraschi/blender-mcp — autonomous-modeling skill

- 页面：https://github.com/sandraschi/blender-mcp/blob/main/skills/autonomous-modeling/SKILL.md
- 形式：一个较短的 SKILL.md，调用 agentic_blender_workflow / intelligent_3d_processing 等封装工具做文本描述建模、修饰、参数化齿轮与状态检查。
- 结论：可用于参考「工具封装+计划→执行→验证」的基本结构，但文档没有展示足以满足复杂参考语义拆解、独立部件版本、装配和三轮证据返修；同时依赖其 fork 的专用工具，不能原样当本插件 Skill。未独立验证其实效或许可。

## 5. DreamLab-AI/agentbox — blender skill

- 页面：https://github.com/DreamLab-AI/agentbox/blob/main/skills/blender/SKILL.md
- 本次抓取其全文连接中断，只依据搜索摘要：提倡通过执行通道向运行中的 Blender 查询真实 API/属性，而不是凭记忆写 bpy，并按任务查阅技术参考。
- 采纳：这正是我们 Playbook 中的「不确定 API 先查运行环境」规则；未经全文核实不进一步评价其功能/许可。

## 对 AI3D Studio 的做法

1. 保留本目录母版作为总工作流/验收规则。
2. 若要用开源实现，优先评估 MIT 的 cc-blender-skill 的子技能作为下层知识库，而不是再从头写所有 Blender 材质/灯光/导出教程；合并时保留归属与许可证。
3. 对复杂物体，增加其现有模型未必覆盖的关键环节：层次化 PartGraph、部件/模型路由、参数化重复母件、真实整机对照、至少三轮有差异的返工与回归回滚。
4. 用同一张复杂空间站参考与多个未见类别做真实测试，记录在哪些阶段失败；不能因为 README 放了几张漂亮渲染图就签收。
