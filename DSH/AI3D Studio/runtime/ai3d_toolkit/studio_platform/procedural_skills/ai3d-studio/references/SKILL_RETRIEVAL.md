# Skill Retriever：按任务检索，不把全部提示词灌给模型

## 为什么不是全量加载

cc 与 Xliu 合计45个技能，还带几十份参考手册和脚本。全塞进上下文会造成：

- 多套顶层 Router 抢调度权，规则冲突；
- 模型花大量注意力读无关的动画、NPR、模拟、旧故障表；
- 上下文超过需要，早期参考图和具体部件规格反而被稀释；
- 每次都调用高成本长技能，即使一个简单 bevel 只需短 recipe。

正确形态是 **渐进披露 + 单一调度 + 每步检索**：索引始终小，正文按需加载，状态在外部文件，模型每次只处理一个明确的施工问题。

## 1. 三层分离

```text
第1层 常驻 AI3D CORE（很小）
  身份、硬边界、阶段、当前任务状态、输出契约
  不包含任何外部完整 SKILL.md

第2层 SKILL CARDS（可检索索引）
  每个技能一行能力卡：阶段、输入/输出、擅长、排除、成本、工具

第3层 SKILL BODY（按需加载）
  仅 top1 的 SKILL.md 或相关小节；必要时最多加一个互补技能
```

原始状态、全部技能正文、历史轮次放外部，由 AI3D orchestrator 持久化；模型上下文只放当前行动所需的摘要和证据。

## 2. 卡片字段

每张卡建议：

```json
{
  "id": "xliu.procedural_systems",
  "source": "XliuXjianX/blender-production-skills",
  "path": "blender-procedural-systems/SKILL.md",
  "role": "specialist",
  "stages": ["modeling", "detail", "systems"],
  "object_types": ["space_station", "architecture", "machine"],
  "tags": ["repetition", "array", "instancing", "curves", "geometry_nodes"],
  "input_modes": ["reference_locked", "freeform"],
  "requires_tools": ["execute_blender_code", "get_scene_info"],
  "cost": "high",
  "summary": "选择并构造 Array/实例/曲线/Geometry Nodes 等重复系统，保留 source ownership。",
  "exclude_when": ["single unique organic form", "simple hand-edited mesh"]
}
```

卡片是索引元数据，不是技能全文，也不能替代原文规则。导入外部技能时从实际 SKILL.md/manifest 生成或人工核对，不靠名字猜。

## 3. 路由输入：每次只问一个子任务

查询包含：

- `stage`: understanding / blockout / modeling / assembly / surfacing / lighting / render / validation / rework / export；
- `object_type`: space_station、vehicle、mecha、furniture、architecture、organic 等；
- `deliverable`: reusable_asset、reference_locked_asset、scene、instructional_template；
- `reference_type`: single_perspective_concept、photo、orthographic_multiview、wireframe、texture_atlas、none；
- `complexity`: C1–C4、part_count_group；
- `features/tags`: repetition、truss、curves、boolean_opening、bevel、hard_surface、pbr_metal、silhouette、clearance、nonmanifold 等；
- `available_tools`、Blender版本、宿主能力；
- `exclude_sources`：已经失败过的方法，避免反复召回；
- `preferred_latency`: fast / standard / thorough。

不要用整段用户聊天记录做 query；从当前 PartGraph 活跃部件/缺陷生成。

## 4. 选择顺序

### 硬过滤（不靠相似度）

1. 阶段必须吻合；
2. 所需工具必须可用；
3. 输入模式适用，例如单张透视概念图不选要求正交模板/atlas 的技能；
4. 明确排除的顶层 orchestrator/元开发循环永不自动加载；
5. 已在当前阶段失败且没有新条件的技能降低优先级；
6. Blender版本/运行库限制。

### 匹配打分

- 任务/阶段/对象/显式 tags 匹配权重最高；
- `object_type`、`reference_type`、`complexity` 次之；
- cost 作为效率惩罚：简单任务优先短 recipe，C3/C4 且确有可靠性收益时选高成本生产技能；
- 相同总分时更专门的 specialist 优先于泛用指导；
- 最多返回一个主技能；只有互补标签不同或作为明确 fallback 才允许第二项，禁止把所有高分项一起加载。

### 正文检索

大技能正文先只读目录/相关小节；例如仅需建模规则时，不加载其仿真、NPR、动画章节。完整正文只有在选中且确有需要时由宿主读取。

## 5. 何时加载谁

以下是初始策略，待实际导入与测试后校准：

| 当前子任务/参考类型 | 主选 | 不选/原因 |
|---|---|---|
| C3/C4 单张透视复杂概念图，需要参考空间/遮挡/尺度假设 | `xliu.reference_reconstruction` 的相关协议（由 AI3D 总控调用） | cc `reference-to-3d` 主要面向 orthographic/template/atlas；不作为单张透视默认 |
| C1/C2 简单物体第一批体块/硬表面直接建模 | `cc.blender-modeling` | 更长生产 Router 不用于每个简单操作 |
| 复杂模型正式建模，需要原生生成器所有权/已有多部件契约 | `xliu.direct_surface_modeling` + 当前具体生成器策略 | 不让两套 Router 同时生效 |
| 大量重复桁架/翼片/面板/模块 | `xliu.procedural_systems` | 不用 Python 循环生成最终片段；如真是简单一次复制用 cc modeling或直接原生 Array |
| 布尔开孔、倒角、局部修正等较简单操作 | `cc.blender-modeling` | 不因物体整体复杂就为每个操作加载重型技能 |
| 材料基础/常规金属、玻璃、发光 | `cc.blender-materials` | Xliu material-surfacing 用于需要因果磨损/物理尺度/法线分层审计的高要求场景 |
| 参考驱动灯光、颜色与渲染观感校准 | `cc.blender-lighting` / `cc.reference-look-calibration`（若条件符合） | 不为了灯光调用生成式视觉模型 |
| 最终几何/装配技术验证 | `xliu.geometry_validation` 的检查和证据规则，放进我们的 `audit.deliverable` | 结果仍输出到 AI3D 自己的 QA/finding/轮次 schema |
| 材质/相机/渲染最终输出 | `cc.blender-materials` / `cc.blender-cameras` / `cc.blender-rendering` 按阶段取一 | 不同时载入三个大全文，只提取所需阶段 |
| GLB/FBX 导出 | `cc.blender-export` | 放在模型已验收之后，不作为建模输入 |
| 拆解、模型 Skill 路由、PartGraph、至少三轮返工、交付政策 | **AI3D 自己的常驻核心** | 外部顶层 orchestrator 和元改进 loop不参与 |

## 6. 禁止自动加载的顶层

- cc：`text-to-blender`、`blender-skill-harmonizer`、`quality-refinement-autoloop` 作为整份顶层角色不自动加载；只吸收 AI3D 需要的规则或底层 recipe。
- Xliu：`blender-production-router` 不让其接管状态机；只吸收适合的阶段/验证合同。
- 外部 `reference_derivatives` 的生成式 depth/white guide 不启用。
- 与当前任务无关的 animation、rigging、simulation、NPR、音频/游戏等先不建卡，后续按需扩索引。

## 7. 每次建模的上下文包

orchestrator 推荐给模型：

```text
AI3D_CORE：硬规则（常驻，简短）
CURRENT_TASK：当前 active part/defect 的结构化摘要
REFERENCE_EVIDENCE：当前有关的原图 ROI/实际渲染路径，不附无关历史
ROUTED_SKILL：top1 技能正文/相关小节
FALLBACK（可选）：仅当主选缺少所需能力或失败后给出，不同时灌入
OUTPUT_CONTRACT：本步期望的代码/QA/finding/版本
```

执行完成后保存结果，下一步重新检索。不要在一个请求里加载所有阶段的技能。

## 8. 检索不是决策的替代

- Tags 只是路由证据，不能把复杂物体强塞进某个技能以命中关键词。
- 没有合适技能时返回 `no_confident_match`，允许模型用 Blender 原生 API 创建新方案并记录；不能硬将就或调用生成式3D。
- 若两次检索选中同一技能但连续失败，带失败证据重新路由，不原样重试。
- 是否最高效最终以成功率、耗时、编辑质量、用户验收衡量；初始卡片权重是可校准先验，不是真理。

## 9. 原型文件

- `registry/skill_cards.json`：根据公开 manifests 整理的首批可检索卡片（外部正文尚待固定版本导入）。
- `scripts/skill_router.py`：纯标准库、确定性硬过滤+加权检索 CLI；不执行任何技能、不调用网络/LLM。
- 运行示例：

```powershell
python scripts\skill_router.py --query "{\"stage\":\"modeling\",\"object_type\":\"space_station\",\"complexity\":\"C4\",\"reference_type\":\"single_perspective_concept\",\"tags\":[\"repetition\",\"truss\",\"hard_surface\"],\"available_tools\":[\"execute_blender_code\",\"get_scene_info\",\"look\"]}"
```

输出一个主选卡片和排除理由。运行时 `proc_skill_search` 还会核对所选正文是否确实位于已安装包内；只有存在时才标为 `available`，缺失则警告 `missing_body`，不会假装可执行。AI3D V1 已将两套固定版本正文导入 `vendor/`。
