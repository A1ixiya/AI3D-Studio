# AI3D Studio 全流程 Skill 协作矩阵

## 1. 调度原则

这是一个**多 Skill 协作链**，不是一次只准用某一套。准确说法是：

- 整个项目跨很多阶段，每个阶段使用不同主技能；
- 每个阶段可以拆为多个子任务，每个子任务由 Retriever 只返回一个主选；
- 主选不够时才加一个负责不同关注点的支撑技能，禁止同时把两个大型通用正文都灌入；
- 上阶段只把**结构化产物、版本和实际证据**交给下阶段，不让上阶段的完整提示词常驻；
- AI3D Studio CORE 是唯一总控，负责阶段、重试、版本、返工轮次和最终验收。cc 的 `text-to-blender`、Xliu 的 `blender-production-router` 都不接管整体状态。

主技能优先级：

1. AI3D CORE：通用参考理解、PartGraph、三轮硬门、版本与交付，始终有效。
2. 当前检索到的专门技能：规定**这一步怎么做**。
3. 更一般的技巧/故障表：只作为支撑，不能推翻阶段契约。
4. 其他外部顶层 orchestrator：不加载。

## 2. 全流程总表

| ID / 阶段 | 本阶段目标 | 主选 Skill | 条件支撑 / 何时使用 | 必须留下的产物与门 |
|---|---|---|---|---|
| S0 环境预检 | 确认 Windows BlenderMCP 可用、场景归属、版本、输出与资源 | AI3D CORE 原生 preflight：MCP status、scene info | Xliu 能力探测思路/脚本（仅工具助手）；cc `execute_blender_code` 执行规则作底层惯例 | `ProjectContext`：场景、对象保护范围、Blender版本、工作目录、检查点；失败则停止，不进入生成 |
| S1 参考接收 | 读取原图/多视图/线稿/贴图，确认实际输入类型和质量 | AI3D CORE `REFERENCE_ANALYSIS` | cc `source-part-segmentation` 仅线稿/atlas/正交模板；`reference-to-3d` 仅模板类；不要一开始就加载重型完整建模 | 来源哈希、模式、ROI；不把背景/镜面当成几何 |
| S2 参考理解 | 可见事实、遮挡、空间、比例、材质、未知/推断 | C3/C4 复杂画图：`xliu.reference_reconstruction` 的相关小节 | 简单自然语言/清晰单物：AI3D CORE 精简参考流程即可；正交多视图可加 cc `reference-analysis-validator` 概念；简单文本不需要高成本参考审计 | `ReferenceBrief`（观察/推断/unknown）、P0优先级、空间/材质假设；G0 未实际看图不通过 |
| S3 通用拆解与计划 | 子装配→部件→重复母件→验收标准→阶段/模型路由 | AI3D CORE `PartGraph + RoutePlan` | 复杂装配边界可参考 `xliu.assembly_structure` 的制造/运动/材料接口规则；重复体识别可参考 `xliu.procedural_systems` 的 source ownership；cc `fit-repair-optimizer` 只用于已有明确模板失败的修复队列 | `part_graph.json`、依赖顺序、每项 skill_family、初始预算；G1 无循环/无平级细节海/有验收 |
| S4 粗模与装配骨架 | 建主轴、中央体、分支、大体积、占位及初始相机/比例 | `cc.blender_modeling`（简洁 primitives、变换、基础硬表面） | 复杂大形可辅以 `xliu.direct_surface_modeling` 的 blockout 拓扑理念；AI3D CORE `form.blockout` 定范围；`cc.blender_cameras` 仅在需要相机对齐/多视角时检索 | `v001` 粗模、可逆检查点、主要分支数量和比例；禁止提前堆表面细节 |
| S5 粗模对照门 | 实际灰模渲染对照拓扑/轮廓/负空间/接触，而非凭代码 | 复杂透视：`xliu.reference_reconstruction` 的 R1 证据检查；cc 对应 `multiview-fit-loop` 仅正交模板 | `cc.blender_rendering` 负责可靠输出灰模/多角度图；`cc.reference-look-calibration` 不用在这里替代几何 | 实际灰模/参考并排、P0缺件/布局误差 findings；G2 结构性不符先回 S3/S4，不能靠材质或细节掩盖 |
| S6 正式主形建模 | 将主要外壳/面板/旋转体/桁架等从粗模升级为真实几何 | 简单直接建模：`cc.blender_modeling`；复杂拓扑优先：`xliu.direct_surface_modeling` 的 topology/native-generator contracts | AI3D 自己的通用硬表面 helpers（压力舱/桁架/太阳翼/管线等参数生成器）；`xliu.assembly_structure` 定接口；不要同时加载两套整篇大文 | 可编辑 `.blend` 版本、每部件 generator/参数/脚本、拓扑/对象统计；每个子任务实际 look + QA |
| S7 结构层 | 主框架、梁、支撑、中尺度结构、内部骨架、舱段连接框架 | `xliu.direct_surface_modeling`（复杂 hard-surface/frames） | 重复框架/规则开间切换 `xliu.procedural_systems`；`xliu.assembly_structure` 负责接口/父子；`cc.blender_modeling` 用于局部小修而非整套替代 | Structural Forms 清单、真实截面/连接/截面变化；缺中尺度结构阻塞后续细节 |
| S8 过渡形态 | 倒角真实几何、圆角、封边、肩部、厚度过渡、焊接/布尔边界与 mating surfaces | `xliu.direct_surface_modeling`（bevel geometry/shell transitions） | `cc.blender_modeling` 的具体 bevel/modifier/troubleshooting；`xliu.procedural_systems` 当过渡由生成器负责（曲线 profile sweep 等） | form 级别、边策略、求值后拓扑/法线、不能只靠 Weighted Normal | 
| S9 功能件/机械件 | 舱门/窗、铰链、法兰、轴、齿轮、接口、管线起点、重复规则母件 | `xliu.assembly_structure` 负责功能和接口边界；具体几何由 `xliu.direct_surface_modeling` 或 AI3D 参数化机械 helpers | 曲线 pipes/cables/rails：`xliu.procedural_systems`；简单常规零件 `cc.blender_modeling`；cc 专业材质/导出不在本阶段加载 | 可独立编辑的功能件和接口 sockets；规则件参数（齿数/节距/半径）先确定，微螺钉可稍后细节批处理 |
| S10 程序化重复系统 | 桁架多节、重复舱段变体、太阳翼阵列、格栅/百叶、散热片、重复连接件 | `xliu.procedural_systems`（Array/实例/curve/system ownership） | 需要 fields/自适应变化/复杂 reusable graph 才升级 `xliu.geometry_nodes_studio`；简单单次复制用 cc modeling；AI3D 核心提供物理构件参数/布局 | 母件与实例清单、源/实例/realize计数、seed、公开参数、预算；不手摆全部重复；源和依赖正确 |
| S11 表面细节 | 面板缝、筋条、检修口、铰链、紧固点、非规则 greeble、磨损几何 | 复杂/高密度结构层：`xliu.direct_surface_modeling` + `xliu.procedural_systems` 的 pattern ownership | 常规中等细节或精简做法：`cc.blender_modeling`；统一 AI3D CORE 控制细节预算，不能遮住主形 | 细节母件与随机 seed、按重要度分配；不把材质纹理全刻成深槽；每个细节组可开关 |
| S12 统一装配 | 把所有部件放回同一世界坐标、层级、原点、同轴/接触、实例、命名 | `xliu.assembly_structure` 为主 | `xliu.geometry_validation` 提供接触/间隙检查依据；AI3D CORE 提供 PartGraph/版本/实例映射；简单单件可跳过重装配 | `AssemblySnapshot`、对象映射、局部/世界变换、实例数；G3 部件齐全、无大面积悬空/明显穿模 |
| S13 基础外观/UV | 给外壳/结构/光伏/金属/玻璃/发光建立清晰材质，必要时UV/贴图 | 常规 PBR：`cc.blender_materials`；真实 UV/atlas/decal：`cc.blender_uv_texturing` | 复杂材质因果/尺度审计才取 `xliu.material_surfacing`；任何材质都不能掩盖主形错误 | 具名材质、色区/金属/粗糙/发光、必要的UV/贴图检查；实际预览可见 |
| S14 高级材质/照明前证据 | 磨损、涂层、金色隔热、湿润、程序纹理物理尺度、因果 aging | `xliu.material_surfacing`（高保真、复杂材料身份） | 基础颜色/常规金属仍 `cc.blender_materials`；`xliu.reference_reconstruction` material hypotheses 提供来源；AI3D CORE 禁止无效 noise 堆砌 | 材质类别/尺度/方向/响应证据；若材质使形体细节不可读则返 S14 调整 |
| S15 灯光 | 中性检查光、参考方向灯、受控最终灯光，避免照骗 | 参考驱动/复杂场景：`xliu.lighting_analysis`；常规成品/影棚：`cc.blender_lighting` | `cc.blender_cameras` 负责取景；AI3D CORE 要相机/世界可复现；物理空间站最终主视图优先参考环境但保留中性检查光 | 中性灰光/材质可读 proof、灯光列表/方向/强度；参考对照视角固定；不能藏拙 |
| S16 渲染/参考观感校准 | 输出最终整机清晰图、多视角/分色/诊断证据；最后校准色彩grade | `cc.blender_rendering` 主责实际输出；`cc.blender_cameras` 需要时同阶段配合取景 | 结构通过后的颜色/亮度/发光 accent 偏差才用 `cc.reference-look-calibration`；若明显仍缺结构，回 S3–S11，不让颜色校准冒充建模；Xliu参考门仅用于证据检查 | `render_round_n.png`、参考并排、灰模/分色诊断、引擎/分辨率/哈希；不使用部件拼图冒充整机 |
| S17 技术 QA | 网格合法性、法线、连接、穿模、间隙、材质/节点/性能、保护范围 | `xliu.geometry_validation` 的 checks/protocol（以 AI3D 自建版本调用/适配） | API错误/Blender兼容：`cc.blender_modeling` 的故障规则；UV检查 `cc.blender_uv_texturing`；输出必须进入 AI3D QA schema | 确定性证据：对象/数量/错误/阈值；FAIL/未知不能当PASS；报告只提修复建议，由 CORE 决策重做/回滚 |
| S18 视觉评审 | 对照实际最终渲染和参考，列证据化 findings，优先级和验收条件 | AI3D CORE `review.structured_findings` + 多模态评审模型 | `xliu.reference_reconstruction` 的 P0/材质身份/视觉门理念可用；`cc.multiview-fit-loop`/look-calibration只适用于其输入前提；不能把技术QA通过当视觉通过 | `review_finding.json`按 critical/major；有证据、责任部件、动作、验收；锁定 Round n 图和版本 |
| S19 返工与回归 | 至少3轮真实改进；针对性改、重QA、重渲染、比较、回滚 | AI3D CORE `rework.bounded_actions` 决定目标；按 finding 重新检索主技能 | 缺拓扑→S6/S7；缺重复→S10；装配错→S12；材质→S13/S14；光→S15；API错→cc troubleshooting；不允许加载 cc `quality-refinement-autoloop` 替代视觉轮次 | `round_record.json`：finding→动作→新版本/hash→重QA图→improved/unchanged/regressed；回归回滚不算成功轮；最多5轮、至少3轮有效 |
| S20 交付审计/导出 | 最终通过后保存 .blend、生成多种格式、完整清单与报告 | AI3D CORE `audit.deliverable` + `cc.blender_export` 处理格式 | `xliu.geometry_validation` 最终复核；`cc.blender_uv_texturing` 若外部贴图需打包；工具/脚本版本与来源归属写入清单 | 最终 `.blend` SHA、图像、脚本、QA、每轮记录、残余问题；未过门只可标 candidate，不能称完成 |

## 3. 常见条件分支

### 3.1 输入类型

| 输入 | 理解阶段选择 | 不选/注意 |
|---|---|---|
| 单张复杂透视概念图/照片 | AI3D CORE 参考观察 + Xliu 的 reference reconstruction 的 P0/空间假设；实际看多级 ROI | 不默认用 cc `reference-to-3d`/`multiview-fit-loop` 的 orthographic IoU；不声称精确相机标定 |
| 清晰文字、简单物体、无参考图 | AI3D CORE 轻量计划；需要配方时 cc modeling | 不加载 Xliu 重型参考审计 |
| 正交多视图/线稿/模板/贴图图集 | cc `reference-analysis-validator` / `source-part-segmentation` / `reference-to-3d` / `multiview-fit-loop` 或 Xliu reference；冲突先检验能否同时成立 | 不要把不同视图硬拉伸；模型可兼容时才用 metrics 硬阈值 |
| 已有 `.blend`/部分模型修改 | AI3D preflight/差异计划；相关 cc/Xliu 技能按实际子任务 | 不能 reset 场景或把受保护对象重建覆盖 |

### 3.2 部件类型

| 部件/问题 | 首选 | 何时切到另一个 |
|---|---|---|
| 主壳体、架子、常规盒子/面板/简单倒角 | cc `blender_modeling` | 唯一复杂曲面/精确布尔边界/大面积结构过渡 → Xliu direct surface |
| 多个规则支架、百叶、格栅、由 repeated source 生成的模块 | Xliu `procedural_systems` | 只是2–3个手工位置、不需要参数依赖→cc modeling更高效 |
| 曲线路径管道/扶手/轨道 | Xliu `procedural_systems` 的 continuous profile path | 单个短小装饰段→cc modeling；材质发光芯另在 surfacing |
| 真正 fields/随机分布/自适应变化 | `geometry_nodes_studio` | 普通 Array/Bezier/实例已足够时绝不升级节点 |
| 制造/运动接口、对接、装配结构 | Xliu `assembly_structure` | 单一零件无装配可省略 |
| 常规金属/玻璃/塑料/发光 | cc `blender_materials` | 高真实感因果磨损/涂层分层/材料 forensic → Xliu material surfacing |
| 只颜色/亮度/发光 accent 偏差，结构正确 | cc `reference-look-calibration` | 结构缺失时回建模阶段，不能仅调颜色 |

## 4. 多模型分工与交接

### Architect / Planner

输入原图和用户目标；取 S1–S3 必要技能。交付 ReferenceBrief、PartGraph、RoutePlan、验收指标。它不直接决定某一步的语法细节；细节由当前 Builder 查对应技能。

### Builder

每步只拿当前 PartSpec 子集、目标版本、主 Skill 正文、必要的支撑规则和真实工具。执行建模后输出实际代码记录、对象/网格统计、截图路径与 attempt 结果。失败时带结构化错误和截图回到路由，不自行偷偷换整个流程。

### Reviewer

优先独立模型或独立干净上下文，只拿参考、最终渲染、验收指标、P0/材质证据；不看 Builder 的辩解长文。输出 schema findings；不直接改几何。若不可用，主模型必须重置上下文并先找反证，标明自审风险。

### Auditor

主要使用确定性脚本/场景查询 + 可文字模型读取报告。输出 PASS/WARN/FAIL/not_evaluated；不决定最终艺术通过，但 FAIL 会阻塞交付。CORE Router根据报告决定回滚/返工/放行。

## 5. 上下文预算与技能切换

- 常驻 CORE：只保留规则摘要/阶段状态/输出契约；参考手册按需。
- 每个 Builder 调用：当前 active part + ≤1 primary skill body/相关小节；第二个支撑技能仅在职责不同且必要时。
- 阶段结束：保留结构化产物和证据引用，清除全文技能，不把上一步教程带入下一步。
- 大型外部正文先读目录/定位章节；例如只用 cc modeling 的相关 recipe，不加载整套动画、导出、认证等。
- 可并行：独立部件的建模/素材准备在项目状态允许时并行；写同一 Blender 场景必须串行或各用隔离场景后合并。默认顺序先保正确。

## 6. 失败后的重路由

| 失败证据 | 重路由目标 |
|---|---|
| 代码语法/版本 API/工具调用错误 | 同一 skill 的小范围修复；cc 故障表；不更换架构或模型 |
| 比例/全局拓扑/漏 subsystem | Xliu 参考空间假设或 AI3D CORE 重做 PartGraph/粗模 |
| 简单形状粗糙、倒角不对 | cc modeling 局部 recipe |
| 重复件靠手摆或 Python循环，数量/间距不稳定 | Xliu procedural systems，修 source/参数后重新生成全部依赖 |
| 出现大量错误布尔/未焊接假连接 | Xliu direct surface/assembly + validation；回滚粗模/正式拓扑阶段 |
| 视觉层次差但网格指标全过 | 多模态评审；结构缺失先主形/结构/重复，不能只调材质 |
| 材质/灯光始终像塑料或平光 | 先检查几何/尺度；CC基础材质或Xliu材质审计/灯光分析 |
| 某技能连续失败两次无新证据 | 不再原样重试；标记 gap，换方法/模型或报告阻塞 |

## 7. 三轮返工不是三次重建

全流程可以有多次局部技术修复（例如建模中每一部件多次运行），但这些**不算**最终视觉返工轮数。至少三轮专门发生在统一装配后的实际渲染—参考对照—针对性修改—重新渲染循环内。每轮可触发多个阶段技能：例如 Round1 结构缺失调用 Xliu direct/procedural；Round2 重复/装配修正；Round3 材质和光线；每次重新走受影响 QA/装配/渲染，记录新版本和改善证据。

## 8. 实施顺序

1. 先把此矩阵作为 orchestrator 路由表，卡片仅引用经过固定的技能正文。
2. 从高频通用 Skills 开始：参考重建、直接建模、装配、程序化、验证、cc modeling/materials/rendering/export。
3. 针对空间站补齐我们自己的可参数化 compound generators（压力舱/桁架/太阳翼/设备）并注册到对应阶段。
4. 跑通同一参考图的灰模门→分件→装配→初评→三轮返工，用真实证据校准卡片权重、成本与适用条件。
