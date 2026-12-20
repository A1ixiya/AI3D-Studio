# AI3D Studio

**让多模态大模型拆解参考图、智能选择合适的能力、分部分在 Blender 中真正建模。**

> Decompose the reference image, intelligently choose capabilities, and build the model part by part through Blender MCP.

AI3D Studio 是面向 DeepSeek Harness（DSH）与 OpenAI Codex 的 Windows 原生插件。它不把“生成一张 3D 效果图”当作建模，也不调用图像生成 3D 或文本生成 3D 的生成式模型。外层多模态大模型负责观察、设计、编写并调用 Blender Python；插件负责能力路由、分阶段状态、证据门与可恢复交付。

## 演示

![AI3D Studio 程序化空间站建模过程：灰模、桁架与舱段、机械细节、材质与最终成片](assets/showcase/ai3d-studio-showcase-preview.gif)

▶ [观看 1080p 完整演示 MP4（30.5 秒，H.264，静音）](assets/showcase/ai3d-studio-showcase-1080p.mp4) · [封面静帧](assets/showcase/ai3d-studio-showcase-poster.jpg)

这段演示记录了一座模块化空间站从灰模占位、桁架与舱段搭建，到天线管路等细节和最终材质成片的程序化建模过程。它展示的是 AI3D 工作方式的一个样例，不代表所有参考图都能自动达到同一质量；公开版本不附带参考图、音频或用户工程。

## 一次看懂

| 项目 | 数量／说明 |
|---|---|
| 原生总控 Skill | 1 个：`ai3d-studio` |
| 按需选择的专门 Skill | **19 个可用能力卡，19/19 已安装** |
| 上游资源 | 两套上游技能仓库共 45 个技能目录已固定归档并保留归属；只有编排后的 19 张卡可被自动检索，避免把全部提示词一次性塞进上下文 |
| 内置 MCP Server | 1 个 AI3D Studio MCP Server |
| 内置 MCP 工具接口 | **29 个**：11 个 `proc_*` 通用流程工具 + 8 个保留的 MVP 工具 + 10 个兼容诊断工具 |
| 外部建模接口 | Blender MCP（单独安装配置，不随仓库捆绑 Blender）。测试环境可见 13 个工具，核心包括 `execute_blender_code`、`get_scene_info`、`look` |
| 真实建模者 | 外层多模态大模型 + Blender MCP；不是插件内置的生成式 3D 权重或生成器 |
| 视觉返工 | 最少 3 轮、最多 5 轮；提前接受会被拒绝 |
| 已测试平台 | Windows 11 x64、Blender 5.2.6 LTS、MCP for Blender 2.9 / 协议 22、DSH 与 Codex |

数量口径：README 所说的“19 个专门 Skill”指经过筛选和映射、可通过 `proc_skill_search` / `proc_skill_get` 自动检索的 19 张能力卡；不是把 45 个上游目录全部直接注入模型。第三方归属与许可证见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 与包内 `vendor/provenance.json`。

## 用途

适合需要用可编辑三维几何表达的复杂对象与场景，例如：

- 航天器、空间站、机甲、机器人、车辆与机械装备；
- 硬表面产品、建筑结构、可装配道具；
- 角色、生物与风格化三维资产；
- 山林、水体、环境、氛围场景与超现实构图；
- 需要体积、材质、灯光和多视角交付的概念设计。

它不是照片级自动测量工具，也不是制造图或结构工程认证工具。最终质量取决于参考质量、外层模型能力、可用时间以及是否真正做了几何修改。

## 原理

```text
参考图／多视图
      │
      ▼
多模态大模型实际观察
      │
      ├── ReferenceBrief：主题、风格、复杂度、不确定区域、设计语法
      ├── PartGraph / RoutePlan：语义部件、依赖、外观、可编辑性与验收项
      ▼
按阶段调用 proc_skill_search → 每阶段只取一个最合适的 Skill
      │
      ├── G0 参考理解        G1 计划
      ├── G2 粗模            G3 装配
      ├── 部件建模／脚本／几何／材质
      ├── TECH_QA：文件、脚本、几何与渲染证据
      ▼
真实渲染冻结 → 对照检查 → 结构化 findings
      │
      ├── 提前 accept / deliver → 拒绝
      ├── rework → 真实修改建模文件 + QA + 新渲染
      ├── 至少 3 轮、最多 5 轮
      ├── 旧 finding 未显式 resolved → OPEN_FINDINGS_REMAIN
      ▼
视觉接受 → proc_deliver → 带哈希的交付清单
```

### 1. 大模型才是建模者

模型通过 Blender MCP 在活动 Blender 中执行 `bpy` / `bmesh` / 几何节点等程序化操作，生成真实、命名、可编辑的对象、修改器、材质和相机。AI3D 不依赖 PartPacker、Trellis、Hunyuan3D、Tripo、Meshy 等生成式 3D 服务。

### 2. 智能选择能力，而不是一次塞满提示词

`proc_skill_search(stage, tags, object_types, complexity, ...)` 根据当前子任务返回**至多一个主选**。`proc_skill_get` 只允许读取已注册能力卡的正文，并支持按字符偏移分块；禁止直接读取上游总控／自我循环提示词。模型先得到阶段所需的方法，再回到 Blender 实际操作。

### 3. 通用状态机，不绑死某一种模型

状态保存在用户自己的运行目录，不在仓库里：

- DSH：`%DSH_HOME%` 对应的 `ai3d-studio-mvp/runtime/procedural`
- Codex：`%CODEX_HOME%\ai3d-studio\runtime\procedural`

每次运行有 `state.json` 和带前向哈希链的 `events.jsonl`；记录计划、构建版本、阶段门、渲染哈希、QA、评审、返工及交付。旧运行不可被新运行覆盖。

### 4. 不是“改一下颜色”就算返工

`proc_complete_rework` 至少要求：

- 有 `qa.passed=true`；
- 至少一个建模文件（`.blend/.py/.bpy/.mesh/.glb/.obj/.fbx/.usd/.stl` 等）的 SHA-256 与历史不同；
- 随后冻结的新渲染必须与所有已评审渲染字节不同；只改图片不算；
- 先前 `open` / `in_progress` finding 会持续追踪，之后必须以相同 ID 的 `resolved` 与证据关闭；
- 未满 3 轮或仍有未关闭 finding 时，`accept` 被拒绝；未视觉接受时 `deliver` 被拒绝。

视觉判断与 QA 声明仍来自外层模型或人工审计。运行时能严格校验结构、轮数、证据文件与哈希，但不能自动证明“审美一定好”。

### 5. 任务自适应，而不是一套硬规则套所有题材

`proc_run_start` 接受：

| `reference_mode` | 适用场景 | 优先目标 |
|---|---|---|
| `reference_guided`（默认） | 复杂物体、概念设计、参考再创作 | 保留参考的宏观设计语法与复杂度，大模型可合理重排；结构、几何细节优先，表面为最终润色 |
| `reference_locked` | 清晰可信的多视图、模板或明确要求高保真复刻 | 忠实轮廓、比例、视图与细节 |
| `expressive_scene` | 风景、山水、城市氛围、抽象、超现实 | 构图、情绪、光色、景深与风格；**不要求**所有元素物理接触或正交视图一致 |

`physical_assembly` 默认 `False`，只对用户明确要拼装的机械体、飞行器等任务开启。空间站可以关注连接、支架与装配可读性；云层、粒子、漂浮岛、植被、星空与超现实构图不会被强制套用接触检查。

复杂参考的 `quality_priorities` 会把“宏观结构／拓扑／规模 → 子系统与模块多样度 → 几何细节层级与密度 → 设计连贯性 → 材质灯光润色”写进运行状态，避免多轮只在表面打转。

## 快速开始

### 前置条件

1. Windows 10/11 x64；本版本只支持 Windows。
2. 安装并可使用 Blender；当前发布在 Blender 5.2.6 LTS 上完成真实验证。
3. 为大模型客户端配置可用的 Blender MCP。AI3D 自带的是流程 MCP，不包含 Blender 程序本身，也不会调用生成式 3D。
4. 使用支持图像理解与 MCP 工具调用的外层模型。

### DSH

安装 [DSH／AI3D Studio](DSH/AI3D Studio) 本地 bundle，并在插件管理中启用。原生 Host 会注册 `ai3d-studio`；MCP 运行时 PID、说明与工具可从 `health` 查看。

DSH 的基本配置由包内 `cordis.patch.yml` 提供。模型还需要独立可用的 Blender MCP 才能实际操作 Blender。

### Codex

在 PowerShell 中执行（把 `<repo>` 换成本仓库路径）：

```powershell
codex plugin marketplace add "<repo>\Codex\AI3D Studio codex"
codex plugin add ai3d-studio@ai3d-studio-codex
```

Codex 刷新插件后应能看到原生技能 `ai3d-studio` 与 `proc_*` 工具。还需要在 Codex 自己的 `config.toml` 中配置独立的 Blender MCP，例如：

```toml
[mcp_servers.blender]
command = 'C:\path\to\mcp-for-blender.exe'
args = ['--host', '127.0.0.1', '--port', '9878']
```

`mcp-for-blender` 是外部依赖，不在本仓库中。建议为 Codex 使用独立端口／独立 Blender 场景，不与 DSH 正在编辑的工程共用同一个活动 Blender。

### 第一次运行

上传参考图并说明目标，例如：

```text
使用 ai3d-studio 拆解参考图，智能调用skill，分部份完成建模。

这是需要装配的机械结构，reference_mode=reference_guided，
physical_assembly=true。
重点放在整体结构、跨度、模块差异和几何细节层级；
材质、灯光与背景只做最后润色。
```

风景或超现实场景则使用 `reference_mode=expressive_scene`、`physical_assembly=false`，并说明主视角、气氛与风格目标。

## 交付物

一次完整运行通常留下：

- `reference_brief.json`、`part_graph.json` 与 route plan；
- 可编辑 `.blend`、真实程序化脚本、阶段渲染与 QA JSON；
- 至少四张实际评审渲染（基线 + 三轮），每轮独立哈希；
- 结构化 `findings`、返工历史与解析后的状态；
- `AI3D_STUDIO_V1_DELIVERY.json`：交付文件字节数／SHA-256、轮数、评审记录与事件链头。

## 仓库结构

```text
DSH/AI3D Studio/                 DSH 原生 bundle（含独立 Python 运行时）
Codex/AI3D Studio codex/         Codex 本地 marketplace 与原生插件
Shared/ai3d-studio/              共享 Skill 母版、能力索引、检索器与保留归属的上游资源
THIRD_PARTY_NOTICES.md           第三方组件与归属
V1_MANIFEST.json                 本次公开快照的文件数、字节数与树哈希
LICENSE                          本项目原创代码的 MIT 许可证
```

当前包版本：`1.1.3`；procedural runtime：`1.1.1`；AI3D MCP server：`1.0.0`；产品系列：`V1`。包版本 `1.1.3` 的变更是用户展示文案与元数据；建模逻辑自 `1.1.1` 起包括任务自适应优先级、旧 finding 追踪与接受后清账。

## 边界与已知限制

- 这是研究和创作工具，不是自动制造、结构计算或工程认证系统。
- 模型可能犯错；三条硬门保证过程真实和问题可追踪，不保证每个结果都达到同样审美或参考保真度。
- 生成完整高质量场景可能耗时较长、消耗大量模型上下文与渲染资源。
- 外部 Skill 是方法与参考资源，不会在后台自动执行代码；上游归属、许可证与限制见声明。
- 公开快照不含个人运行记录、API 密钥、用户参考图或用户生成的 `.blend`。

## License

本项目原创代码、插件胶水与文档以 MIT License 开源。打入的运行依赖、上游技能及各自参考资源保留其原许可证；详见 [LICENSE](LICENSE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
