---
name: nebula-ppt
description: "中文 PPT / PPTX 制作、改版与去 AI 味编排技能（配合 ppt-master 使用）：起稿、调研、规划、模板、旧稿美化、原位改页、实时预览和导出交给 ppt-master，默认关闭演讲备注省额度，在执行中嵌入先查证禁编造、humanizer-zh 文案去 AI 味、PPT 去框视觉复核与按需标杆图参考、跨页口径检查，以及存量大稿 python-pptx 批量清洗。"
metadata:
  version: "1.0.0"
---

# Nebula PPT

配合 `ppt-master` 与 `humanizer-zh` 使用的中文汇报制作与改版技能：排版、预览与导出由 `ppt-master` 执行，本技能补齐事实边界、中文文案去 AI 味、SVG 去框复核、跨页口径收口和存量大稿批洗旁路。

## 依赖技能（缺装时提示安装地址，不静默跳过）

| 依赖技能 | 作用 | 安装地址 |
|---|---|---|
| **`ppt-master`** | 起稿、调研、模板、美化、改页、预览与导出主力 | `https://github.com/hugohe3/ppt-master` |
| **`humanizer-zh`** | 中文正文与按需演讲备注/讲义去 AI 味 | `https://github.com/op7418/Humanizer-zh`（`npx skills add https://github.com/op7418/Humanizer-zh.git -g`） |

## 两条全局规则

1. **先查证、禁编造**：外部公开可查的事实缺口（且用户未禁联网）先走 `ppt-master` 原生 `topic-research` 补齐并保留出处；内部私有数据或查无可靠来源处标 `【待核实】` / `【待补充数据】`。**除非用户明确要求造样例，否则禁止用 `Data class: scenario` 虚构 KPI、比例或目标数字。**
2. **改旧稿不靠纯文本盲猜**：修改已有 `.pptx` 或 HTML 幻灯片时，严禁只读纯文本就猜原版式重画。若当前环境跑不了 `ppt-master` 原生导入且看不到真实画面，先请用户发目标页截图再改；纯聊天无脚本环境输出文字交接包（核准文案 + 视觉要求）。

---

## 执行流程

### 阶段 1：运行 `ppt-master` 并嵌入双节点
按 `ppt-master/SKILL.md` 的 **`Mandatory Load Order`**（含 `routing.md`）进入唯一路线（`Default` / `Quick` / `Beautify` / `Edit Native PPTX` / `Image to PPTX` / `Create Template`）。多份原始材料口径冲突时，在 `ppt-master` 解析完材料后先对齐口径；用户要求画图前先审逐页方案时，在 `Default` 开启原生 `refine-spec`。不另弹路线菜单，配色、风格、图表/拓扑选型、字体与密度交 `ppt-master` 自主决定。

以下两个节点在**初稿、多轮微调、`live-preview` 批注回改和单页改页**每轮均生效（同会话不重复读规则文件）：

- **节点 A：默认关闭演讲备注 + 中文文案去 AI 味（`humanizer-zh`）**
  - **默认不写备注**：`Default` 在 Stage 2 将 `proactive_speaker_notes` 预置为 `false`；普通 `Quick` 默认关闭演讲备注（导出带 `--no-notes`）；`Edit Native PPTX` 保留原稿既有备注不新写。仅当用户明确要求生成讲义/备注/配音/解说视频，或在确认页主动勾选开启时才生成。
  - **文案与按需备注去味**：在最终上屏文案落笔前（`Default` 在 `design_spec.md §IX` 定稿及 `brief` 深度展开 SVG 正文前；`Quick` / `Edit Native` 落笔或改写前），静默跑 1 次 `humanizer-zh`（只返定稿正文）。凡按需由 AI 生成或改写 `notes/total.md` / 讲义，写入前先过 `humanizer-zh`，并保留 `# ` 标题头、`---` 分隔符、纯口语无列表格式及配音所需的汉字数字读法（用户提供的逐字定稿讲稿跳过不改）。
  - **增量与豁免**：后续微调仅在**新增整句或重写结论**时对**变动句**跑增量去味，已定稿句不动；只改数字、专有名词或微调语序直接跳过。**`Beautify`、`Image to PPTX` 与 `Create Template` 跳过节点 A。**
- **节点 B：正向视觉偏好、整页 SVG 复核与按需标杆参考（[references/visual-rules.md](references/visual-rules.md)）**
  - **单次加载与正向注入**：同会话首次画图或改页前读取 [references/visual-rules.md](references/visual-rules.md)，规划期以**显式用户偏好**传入第 1 节要求（不往 `visual_style` 塞负面清单，不限制 `ppt-master` 原生图表、预设形状、布尔运算与配图裁切能力）。
  - **按需单读标杆图（默认读 0 张）**：常规生成不预读 `examples/`；仅当**无模板高密页版式效果不满意或用户点名参考标杆**时，按 [references/visual-rules.md](references/visual-rules.md) 第 3 节精准单读 `examples/` 中对应的 **1 张** PNG，重写该页原生 SVG。
  - **静态复核与上限**：落盘或导出前对照 [references/visual-rules.md](references/visual-rules.md) 第 2 节检查目标页**整页 SVG**（有现成预览图或用户要求看图时再结合画面，**不默认自动启动 `ppt-master` 的 `visual-review` 渲染**）。发现硬伤**最多静默自修 1 轮**，仍有小瑕疵直接交付并标出交用户拍板。**`Image to PPTX` 与 `Create Template (mirror)` 跳过节点 B。**

### 阶段 2：交付前业务口径收口
不重复 `ppt-master` 已输出的几何与导出报告，只补两件事：
1. **跨页口径检查**：核对总表、分项与图表数字前后自洽；**跨页同一概念或状态名称统一**；无阶段逻辑矛盾、未授权虚构数字或内部制作备注残留。
2. **盲审与真机翻检提醒**：重要汇报交付前，建议另开无历史上下文的新会话盲审，并在目标演示端原生 PowerPoint 快速全屏翻检。

---

## 轻量旁路：`python-pptx` 批量清洗与纯网页兜底

**不要静默替代 `ppt-master` 做主力排版。**仅在 3 种情况下启用：① 用户明确指定；② 无 `ppt-master` 的纯网页沙盒兜底；③ **存量多页大稿（如 ≥15 页）纯机械批洗**（统一微软雅黑/黑体等目标安全字体、清阴影、统一标题坐标、批量调行距），且**动手前先用一句话征得用户同意**。

启用旁路须遵守 3 条约束：
1. **防覆盖**：回写前提醒关闭桌面端 PowerPoint / WPS 同名文件；已被人工在 PowerPoint 手改保存过的稿件，严禁重跑旧生成脚本覆盖。
2. **保结构防回退**：先自动备份原稿，保留母版原生 `SLIDE_NUMBER`；涉及统一字体时，同步写入文本 Run 的西文 `<a:latin>` 与东亚 `<a:ea typeface="..."/>` 节点及母版主题字体。
3. **回读校验**：保存后**重新从磁盘读取 `.pptx` 核验**（检查目标页对象数、残留阴影数、原生页码与字体节点）。单页对版式不满意时，随时单页切回 `ppt-master` 重排。
