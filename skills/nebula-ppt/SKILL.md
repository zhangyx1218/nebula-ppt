---
name: nebula-ppt
description: "中文 PPT / PPTX 制作与改版编排技能（配合 ppt-master 与 humanizer-zh）：补齐事实查证、候选风格预览、中文去 AI 味、SVG 去框机检、盲审与大稿批洗。"
metadata:
  version: "1.4.0"
---

# Nebula PPT

配合 `ppt-master` 与 `humanizer-zh` 使用的中文汇报制作与改版技能。排版、预览与导出交给 `ppt-master`，本技能补齐事实核查、Stage 2 候选风格可视化、中文文案去 AI 味、SVG 去框复核、跨页口径收口与存量大稿批洗旁路。

**路径与输出总则**：
- 将本技能所在绝对目录记为 `${NEBULA_DIR}`，与 `ppt-master` 的 `${SKILL_DIR}` 严格区分，禁止依赖当前工作目录执行脚本。
- 所有脚本机检结果均转成自然语言沟通，不要向用户贴原始脚本日志、规则 ID 或退出码。

## 依赖技能（缺装时提示安装地址，不静默跳过）

| 依赖技能 | 作用 | 安装地址 |
|---|---|---|
| **`ppt-master`** | 起稿、调研、模板、美化、改页、预览与导出主力 | `https://github.com/hugohe3/ppt-master` |
| **`humanizer-zh`** | 中文上屏正文与按需备注/讲义去 AI 味 | `https://github.com/op7418/Humanizer-zh`（本地技能 `humanizer-zh`） |

## 两条全局规则

1. **先查证、禁编造**：外部公开可查的事实缺口（且用户未禁联网）先走 `ppt-master` 原生 `topic-research` 补齐并保留出处；内部私有数据或查无可靠来源处标 `【待核实】` / `【待补充数据】`。除非用户明确要求造样例，否则禁止用 `Data class: scenario` 虚构 KPI、比例或目标数字，也禁止把定性描述硬包装成大号 KPI 卡（如凭空凑 `100%`、`99.9% 满意度`）。
2. **改旧稿不靠纯文本盲猜**：修改已有 `.pptx` 或 HTML 幻灯片时，严禁只读纯文本就猜原版式重画。若当前环境跑不了 `ppt-master` 原生导入且看不到真实画面，先请用户发目标页截图再改；纯聊天无脚本环境输出文字交接包（核准文案 + 视觉要求）。

---

## 执行流程

### 阶段 1：运行 `ppt-master` 并嵌入前置约定与双节点

按 `ppt-master/SKILL.md` 的 **`Mandatory Load Order`**（含 `routing.md`）进入唯一路线（`Default` / `Quick` / `Beautify` / `Edit Native PPTX` / `Image to PPTX` / `Create Template`）。多份原始材料口径冲突时，解析完材料后先对齐口径。除下列约定外不另弹路线菜单，其余配色、图表选型与密度交 `ppt-master` 自主决定：

- **Default Stage 2 前置约定**：
  - **备注开关**：`proactive_speaker_notes` 预置 `false`（详见节点 A）。
  - **`refine_spec` 分档预置**：常规新建稿预置 `refine_spec: true` + `design_spec_depth: complete`，确认时提示用户可关闭（关闭且非 `split` 时回落 `brief`）。用户已给逐页定稿大纲、页数 ≤6 页或明确要求直接出稿时，预置 `false` + `brief`。其余路线跳过。
  - **三风格视觉样张**：按 [references/style-samples.md](references/style-samples.md) 1:1 映射 `design_directions.candidates[0..2]` 生成 3 张预览（默认 ≤80 行极简骨架 SVG，重视觉稿按需走免配置 `host-native` 生图），不提前加载 Step 6 的 Executor 规范包；写入 `recommendations.stage2.json` 后、调用 `--wait-only` 前先把 `samples_compare.png` 发到聊天窗口供双端对齐选型。非 `Default` 路线或用户跳过时跳过。
  - **长稿与指定顺序**：页数 ≥15 或调研/配图较重时，主动建议开启 `generation_mode: split` 或“先画 2–3 页代表版型定调 → 按章节分批推进”；用户点名先出哪几页时优先按其顺序绘制并暂停确认。

以下两个节点在**初稿、多轮微调、`live-preview` 批注回改和单页改页**每轮均生效（同会话不重复读规则文件）：

- **节点 A：默认关闭备注 + 中文文案去 AI 味（`humanizer-zh`）**
  - **默认不写备注**：`Default` 预置 `proactive_speaker_notes: false`；`Quick` 导出带 `--no-notes`；`Edit Native PPTX` 保留原稿既有备注不新写。仅用户明确要求讲义/备注/配音/解说视频或在确认页主动开启时生成。
  - **静默润色**：在最终上屏文案落笔前（`Default` 在 `design_spec.md §IX` 定稿及 `brief` 深度展开 SVG 正文前；`Quick` / `Edit Native` 落笔或改写前），以子任务模式静默调用 1 次 `humanizer-zh`（按商务/事实性文本语域处理，只返定稿正文，不附修改清单或评分）。AI 新写或改写的 `notes/total.md` / 讲义写入前同样先过 `humanizer-zh`，保留 `# ` 标题头、`---` 分隔符与配音汉字数字读法；用户提供的逐字定稿跳过不改。
  - **PPT 短文案标尺**：① 变化量必带参照基准（如 `环比 +12%`、`较改造前缩短 3 天`，禁孤立 `+12%`）；② 主标题与分栏结论禁感叹号，且过“换名检验”（把公司/部门名换成同行仍成立的空话改成带具体业务名词的事实判断）；③ 标题上方的小号眉标只在补充新信息时保留，复读标题的一律删掉。
  - **增量与豁免**：后续微调只在**新增整句或重写结论**时对变动句跑增量去味，只改数字、专有名词或微调语序直接跳过。**`Beautify`、`Image to PPTX` 与 `Create Template` 跳过节点 A。**

- **节点 B：正向视觉偏好、整页 SVG 复核与按需标杆参考（[references/visual-rules.md](references/visual-rules.md)）**
  - **单次加载与正向融入**：同会话首次画图或改页前读取 [references/visual-rules.md](references/visual-rules.md)，规划期把第 1 节正向秩序偏好融入候选方向的 `visual_style_behavior`（不塞负面清单，不伪造 `(user)` 禁令写入 `spec_lock.md`，不限制 `ppt-master` 原生图表、预设形状、布尔运算与配图裁切能力）。
  - **按需单读标杆图（默认读 0 张）**：常规生成不预读 `examples/`；仅在无模板高密页版式不满意或用户点名参考标杆时，按 [references/visual-rules.md](references/visual-rules.md) 第 3 节精准单读对应的 **1 张** PNG 重写该页原生 SVG。
  - **旧稿与二轮微调分级**：改已有页先判档位——底子干净（`Healthy`）直接放行；局部问题（`Light`）只定点清违规项，保留原版式与色板；重度模板味（`Heavy`）才整页重排，按“先删冗余元素 → 再换原生图表/矢量图标 → 最后加新样式”推进。
  - **静态复核**：有本地 Python 终端时，先直接运行 `python3 "${NEBULA_DIR}/scripts/check_unslop_svg.py" <目标目录或单页svg>`（勿读脚本源码；`ERROR` 必改、`WARN` 结合上下文核实；无终端环境降级为纯文档自查），再对照 [references/visual-rules.md](references/visual-rules.md) 第 2 节复核目标页整页 SVG，静态硬伤最多静默自修 1 轮。路线差异：`Default` 在 Step 7.2 `finalize_svg.py` 前扫 `svg_output/`；`Beautify` 必须加 `--frozen-text`（豁免原稿自带文本标点告警，只修视觉几何项）；`Edit Native PPTX` 直接扫 `<workspace>/authoring-svg-flat/`（不运行 `finalize_svg.py`）。**`Image to PPTX` 与 `Create Template (mirror)` 跳过节点 B。**
  - **成稿 2×2 盲审（可选）**：按 [references/blind-review.md](references/blind-review.md) 用 `render_contact_sheet.py` 渲染并派 1 个零上下文只读子代理做视觉+文案盲审，主代理按分层边界最多再自动修 1 轮（轮次上限与路线约束以 `blind-review.md` 为准；12 页约 15K–35K tokens 估算）。`Quick` / `Image to PPTX` / `Create Template` 默认跳过；不默认自动启动 `ppt-master` 的逐页 `visual-review`。

### 阶段 2：交付前业务口径收口

不重复 `ppt-master` 已输出的几何与导出报告，只补三件事：

1. **跨页口径检查**：核对总表、分项与图表数字前后自洽，跨页同一概念或状态名统一，无阶段逻辑矛盾、未授权虚构数字或内部草稿残留。涉及 `Edit Native PPTX` / `Beautify` / 单页重排时，改前锁定核心数字、专有名词与图表数据项，改后核对防吞数（本地可用 `python3 "${NEBULA_DIR}/scripts/check_unslop_svg.py" --diff-numbers <改前svg> <改后svg>`）。
2. **分档交付说明**：
   - **初稿或整套大改版（≤6 行）**：
     - **已核验**：静态机检、2×2 盲审结论与自动修页码（含回退路径）、跨页口径及数字核对结果、联系图路径；跳过或降级写明原因。
     - **未核验风险**：未跑逐页像素级 `visual-review`，小字贴边、跨系统字体折行、表格行高与投影对比度需真机确认。
     - **预览提醒**：`live-preview` 点“应用修改”只存 SVG，添加标注只记待改意见，均不自动更新 `.pptx`；改完或标完须回聊天说“重新导出 PPT”。
     - **下一步**：自扫预览/PowerPoint（免费） / 指定 1–3 页精修（低成本） / 全稿原生 `visual-review`（约 100K–150K tokens 估算）。
   - **单页或局部微调（2–3 行）**：说明改了哪页什么内容、数字有无变动、是否已重导 `.pptx`；若开了在线预览，保留一句回聊天重新导出提醒。
3. **仅复核既有稿件时先报后改**：只读不改，按页列清具体问题，等用户确认修哪几项再动手；无问题则一句话报平安。

---

## 轻量旁路：`python-pptx` 批量清洗与纯网页兜底

不要静默替代 `ppt-master` 做主力排版。仅在 3 种情况下启用：① 用户明确指定；② 无 `ppt-master` 的纯网页沙盒兜底；③ 存量多页大稿（≥15 页）纯机械批洗（统一微软雅黑/黑体等安全字体、清阴影、统一标题坐标、批量调行距），动手前先用一句话征得用户同意。

启用须遵守 3 条约束：
1. **防覆盖**：回写前提醒关闭桌面端 PowerPoint / WPS 同名文件；已被人工在 PowerPoint 手改保存的稿件，严禁重跑旧脚本覆盖。
2. **保结构**：先自动备份原稿，保留母版原生 `SLIDE_NUMBER`；统一字体时同步写入 Run 的 `<a:latin>` 与 `<a:ea typeface="..."/>` 及母版主题字体。
3. **回读校验**：保存后重新从磁盘读取 `.pptx` 核验对象数、残留阴影、页码与字体节点（可用 `python3 "${NEBULA_DIR}/scripts/check_unslop_svg.py" <成品.pptx>` 零依赖回读检查）。单页不满意随时切回 `ppt-master` 重排。
