# Skill 与模型路由协议

## 1. 原则

插件选择的是**大语言模型的角色 + Blender 程序化建模 Skill**，不是图像转 3D 模型。路由由能力约束、任务特征和可用工具决定；LLM 可以提出建议，但不能调用未注册、不可用或不擅长该输入的模型。

## 2. 模型能力表

每个执行模型至少声明：

- `model_id/provider/version`：可追溯；
- `vision`：能否可靠读取图像、细节、图表和多角度截图；
- `code_generation`：Blender Python/bmesh/API 调用能力等级；
- `spatial_reasoning`：层次结构、重复、三维变换与参数化能力；
- `long_context`：能否维护复杂 PartGraph/多轮历史；
- `tool_calling`：是否稳定调用 MCP 工具并处理结构化返回；
- `limits`：上下文、超时、成本或不可用模态。

角色：

- **Architect/理解规划**：必须 `vision`，做观察、拆解、路由与验收标准。
- **Builder/建模**：需要 `code_generation`、`tool_calling`、足够空间推理；涉及看当前模型的步骤必须 `vision`。
- **Reviewer/视觉评审**：必须独立看参考和实际渲染；若与 Builder 是同一模型，必须用新的全量对照上下文和相反假设检查，不能沿用 Builder 的自我评价。
- **Auditor/技术审计**：可文字/代码模型，检查闭合、命名、版本、计数、交付完整性。

只有单一多模态宿主模型时：三个角色都由它承担，但分别载入对应 Skill/文档；任一视觉环节不可见，相关结论必须标为未验证。

## 3. 通用建模 Skill 家族

下表是规划用的能力家族标签；实际工具名以插件注册表和当前 Blender MCP 暴露的为准。若专用 helper 未安装，可在同一权限规则下用受控 `bpy/bmesh` 实现，不得声称调用了不存在的工具。

| Skill 家族 | 适用对象 | 典型参数 | 主要 Blender 方法 | 常见 QA |
|---|---|---|---|---|
| `form.blockout` | 全物体灰模、主轴和体量 | 包络、中心、轴向、主要分支 | 基本体、简单曲线、空物体 | 轮廓、比例、数量、视角 |
| `hardsurface.shell_and_panels` | 外壳、装甲板、舱盖、面板 | 宽高厚、倒角、分层、开孔、弯曲 | bmesh、挤出、bevel/solidify/boolean、阵列 | 闭合、法线、接缝/锐边 |
| `hardsurface.revolved_parts` | 法兰、轴、轮毂、喷口、连接环 | 半径/轮廓曲线、旋转轴、分段数 | spin/screw、lathe、bevel、圆柱 | 同心、轮廓、法线、接触 |
| `mechanical.gears_shafts` | 齿轮、花键、齿盘、轴系 | 模数/齿数、压力角近似、孔、厚度 | 参数曲线/bmesh 阵列、倒角、布尔 | 齿形重复、轴心、相交、体积 |
| `mechanical.actuators` | 活塞、液压杆、铰链、可动臂 | 行程、半径、安装点 | 同心缸/杆、父子层级、约束 | 轴线、活动范围、连接 |
| `structure.truss_frame` | 桁架、支架、龙骨、骨架 | 起点终点、截面、节数、腹杆形式 | 梁/圆柱、bmesh、节点阵列、实例 | 节点连接、重复数、比例、交叉 |
| `pattern.arrays` | 重复齿、鳍片、太阳板、格栅 | 方向/路径/径向、数量、间距、母件 | Array、Geometry Nodes、实例集合 | 数量、间距、包围盒、漏例 |
| `power.solar_wing` | 光伏翼、分段板阵、旋转节 | 挂点、翼长、段数、行列、框厚 | 薄板网格、框架、gimbal 空物体、实例 | 朝向、段数、网格可读性、间隙 |
| `curves.pipes_cables_rails` | 管道、线缆、扶手、轨道 | 控制点、半径、分段、接头 | Curve/Bezier/Poly/NURBS、bevel、转网格 | 连续性、悬空、穿插、分段 |
| `organic.surface_forms` | 身体、软体、自然曲面 | 轮廓曲线、截面、细分级别 | 细分曲面、放样、曲面、雕刻辅助 | 轮廓、对称、细分、自交 |
| `surface.patterns_and_greeble` | 面板缝、细筋、设备盒、紧固点 | 密度、分布区、母件、seed | 几何刻槽、节点/程序材质、受控实例 | 可读性、不过度噪点、性能 |
| `material.pbr_set` | 颜色/金属/粗糙度/玻璃/发光/磨损 | 基础色、metallic、roughness、emission | Principled BSDF、噪声、渐变、bump | 预览可见、渲染、无丢失 |
| `assembly.hierarchy` | 子装配、原点、父子、实例关系 | 局部/世界矩阵、轴向、约束 | parent、matrix_world、实例集合 | 世界位置、间隙/接触、层级 |
| `render.reference_views` | 整机对照、分色、技术预览 | 相机、镜头、分辨率、采样、灯光 | Cycles/EEVEE、World、相机 | 清晰、主体可见、同角度可比 |
| `review.structured_findings` | 每轮视觉评审 | 对照图、轮次、验收标准 | 多模态观察；不产生几何 | 证据、严重度、可执行性 |
| `rework.bounded_actions` | 各轮针对性修复 | finding、目标部件、允许动作 | 重新参数化/建模、变换、材质调整 | 新版本、差异、是否改善 |
| `audit.deliverable` | 技术/版本/交付完整性 | 文件、哈希、部件清单 | 场景查询、外部校验 | 丢失、损坏、不可编辑、复现 |

专用已验证引擎/无人机等 Skill 可作为 `specialized.*` 路由候选；只有参考特征确实匹配且 General 路径明显不划算时才优先使用，不能因为它们是唯一熟练的 Skill 就把所有物体都塞进去。

## 4. 路由特征

对每个部件提取：主形状（板/圆柱/旋转体/梁/曲面/重复）、尺度、功能、可见性、重复程度、是否需要精确参数、是否适合程序材质替代几何、局部细节预算。

路由示例：

| 部件特征 | 首选家族 | 备选/说明 |
|---|---|---|
| 大块骨架但无细节 | `form.blockout` | 先解决比例 |
| 多个圆筒沿十字轴连接 | `hardsurface.revolved_parts` + `assembly.hierarchy` | 先建一个压力舱母件再按参数实例 |
| 长条三角支撑塔 | `structure.truss_frame` + `pattern.arrays` | 不能简化为单根粗杆 |
| 光伏板阵列 | `power.solar_wing` | 母件框架＋板格，不要每格独立脚本 |
| 复杂曲面角色 | `organic.surface_forms` | 若能力不足要说明；不降级成盒子冒充 |
| 齿轮箱 | `mechanical.gears_shafts` + `hardsurface.shell_and_panels` | 视图不可见内部才用合理推断，标注 |
| 只有颜色变化、无明显几何凹槽 | `material.pbr_set` | 不要把材质线全刻成深槽 |
| 数值尺寸必须可调 | 相应参数化家族 | 使用清晰命名参数，不仅手工拖顶点 |

## 5. 选择算法

```text
for part in PartGraph:
    candidates = skills where task_family in part.skill_family
    candidates = candidates where required_tools available
    candidates = candidates where assigned_model capabilities satisfy
    rank by:
        shape/topology fit
        editability requirement
        repeat/scale efficiency
        evidence that this family works for similar part
        cost/risk of failure
    select primary + allowed fallback
```

分配结果记录在 `RoutePlan`：`part_id, skill_id, model_role, required_capabilities, fallback_chain, reason`。

## 6. 失败与回退类型

| 失败 | 处理 |
|---|---|
| 方案错/形状方法不适合 | 回到 Architect 修订 PartSpec 与路由 |
| Blender API 写法错 | Builder 修代码；不换模型/架构 |
| 重复实例太慢或爆内存 | 改用 linked instances/Geometry Nodes/降低无用细分，不删应有结构 |
| 视觉发现缺失子系统 | 回到 PartGraph 添加部件，而非只调材质 |
| 当前模型反复不能看/写 | 若配置了其他合格模型则回退；否则报告能力阻塞 |
| 某类部件现有 Skills 不足 | 记录 gap；可写通用 bpy 补丁并保留，不能硬塞给 image-to-3D 生成器 |

## 7. 当前外部 Skill 生态的使用建议（2026-12 调研）

- [RobLe3/cc-blender-skill](https://github.com/RobLe3/cc-blender-skill)：MIT，Codex/Claude 兼容，30 个可链式子技能，双 MCP 后端，涵盖建模/材质/灯光/渲染/导出/参考图拟合。可优先评估其建模与渲染子技能作为底层补充；作者明确只验证了 6 类较简单场景，复杂审美质量仍需人审，不能把其验证声称为任意复杂物体已解决。
- [XliuXjianX/blender-production-skills](https://github.com/XliuXjianX/blender-production-skills)：面向 Codex、Blender 5.2，含建模/Geometry Nodes/材质/验证与参考图流程。公开仓库未声明许可证，默认只做学习研究，不能直接复制进拟分发产品。
- [AhujaSid/mcp-for-blender](https://github.com/ahujasid/blender-mcp)：执行器/观察工具，不是完整拆解建模方法论；其许可证与再分发义务单独处理。
- [DreamLab-AI/agentbox](https://github.com/DreamLab-AI/agentbox) Blender skill 等也倡导先向运行中的 Blender 查询 API/能力而非凭记忆写代码，这一实践值得采用。

本 Skill 母版独立维护；外部代码如要并入必须逐文件核对许可证、版本、依赖和真实测试。不要把“能生成一个简单物体”的宣传当成复杂空间站已通过。
