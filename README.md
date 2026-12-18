# Nebula PPT（`nebula-ppt` v1.0.0）

基于开放 Agent Skills（`SKILL.md`）标准的中文 PPT 制作与改版技能，配合 [`ppt-master`](https://github.com/hugohe3/ppt-master) 与 [`humanizer-zh`](https://github.com/op7418/Humanizer-zh) 使用，兼容 **Antigravity**、**Gemini 客户端（桌面端 / Web / App / Chrome / CLI）**、**OpenAI Codex** 与 **WorkBuddy**。

[`nebula-ppt`](skills/nebula-ppt/SKILL.md) 是一个围绕 `ppt-master` 构建的轻量中文汇报护栏：只用一份 44 行主编排文件 + 一份 34 行纯视觉硬指标文件，在**不削弱 `ppt-master` 原生规划、图表、形状和导出能力、也不额外占满上下文**的前提下，解决中文 PPT 最容易踩的四个坑——**瞎编数据、中文 AI 套话、版面框套框与网格塑料感、跨页数字/术语前后打架**。

---

## 一、设计原理：它和 `ppt-master` 是怎么配合的？

`ppt-master` 本身已经具备完整的多路线调度、主题联网调研、两阶段方案确认、187 种 Office 预设形状、原生 Excel 图表/表格、`live-preview` 浏览器实时预览和原生 `.pptx` 导出能力。`nebula-ppt` 不重复造一套排版流程，只在以下 4 个环节做**精准外挂**：

| 环节 | `ppt-master` 负责什么 | `nebula-ppt` 补上什么 | 为什么要这样分 |
|---|---|---|---|
| **1. 事实与输入** | 文档解析（`source_to_md.py`）、`topic-research` 联网补缺、原稿读取 | 强制“先查证、禁编造”；禁止用 `Data class: scenario` 自行虚构 KPI/比例；改旧稿禁止只读纯文本盲猜版式 | 防止 AI 在缺乏数据时自动编造看似合理的演示数字，或盲改没见过画面的 `.pptx` |
| **2. 文案与备注** | 生成每页文字、支持演讲备注（`notes/total.md`）与配音 | **默认关闭演讲备注省额度**；仅在上屏文案落笔前和按需写备注时静默调用 `humanizer-zh` 去套话，后续只对变动句增量润色 | `ppt-master` 默认在多条路线下自动生成全套备注；默认关掉可省下大量生成与润色开销，同时避免已定稿句子在多轮微调中反复被改走样 |
| **3. 视觉去框与美感** | 决定配色方案、视觉风格、图表/拓扑选型、字体字号与 SVG 绘制 | 规划期只传**正向排版偏好**；落盘/导出前对照 **6 项整页 SVG 硬指标**静默复核（最多自修 1 轮）；常规不读参考图，仅当版式不满意时按需单读 1 张内置去框标杆 | 不向 `visual_style` 塞负面禁用表，也不把静态复核变成高耗能的多模态全页重渲染；只用确定性指标拦住“嵌套框、同级横线、满屏胶囊、幽灵卡片” |
| **4. 交付收口与大稿批洗** | SVG 几何质量检查（`svg_quality_checker.py`）与 `.pptx` 导出校验 | 补做**跨页业务口径扫雷**（总表/分项/图表数字与状态称呼统一）+ 盲审/真机提醒；为存量多页大稿提供 `python-pptx` 批洗旁路（防覆盖、显式写东亚字体、回读校验） | 工程检查工具能查重叠与溢出，但查不出“第 2 页写已上线、第 8 页写试用中”这类跨页业务口径矛盾 |

---

## 二、使用逻辑与执行流程

当你调用 `/nebula-ppt`（或提问命中该技能）后，AI 会按以下两阶段流水线推进：

```text
用户输入（材料 / 主题 / 旧 .pptx / 截图 / 修改指令）
  │
  ├─► 【全局两条红线贯穿全程】
  │     1. 缺事实先联网查证（未禁网时），私密或无依据处标【待核实】/【待补充数据】，禁造演示数字
  │     2. 改既有稿件看不到画面时先索要截图，严禁靠纯文本盲猜版式
  │
  ├─► 【常规主线：交由 ppt-master 路由执行】
  │     ├─ 阶段 1｜按 Mandatory Load Order 选定唯一路线
  │     │         （Default / Quick / Beautify / Edit Native PPTX / Image to PPTX / Create Template）
  │     │         ├─ 节点 A（每轮生效）：默认关闭演讲备注；拟上屏文案与按需备注过 humanizer-zh
  │     │         │                      （Beautify / Image to PPTX / Create Template 豁免）
  │     │         └─ 节点 B（每轮生效）：首次读 visual-rules.md，传正向秩序偏好；
  │     │                                导出前查整页 SVG 6 项硬指标（最多自修 1 轮）；
  │     │                                常规读 0 张标杆图，效果不满意/点名时单读 1 张 PNG 重排
  │     │
  │     └─ 阶段 2｜交付前业务口径收口
  │               核对总表/分项/图表数字一致、跨页概念称呼统一、无内部备注残留；
  │               提醒重要汇报另开新会话盲审并在原生 PowerPoint 全屏翻检
  │
  └─► 【轻量旁路（仅按需启用）：python-pptx 机械批洗 / 纯网页兜底】
        触发条件：用户指定 / 纯网页无 ppt-master 沙盒 / ≥15 页存量大稿纯机械批洗（先征得同意）
        三道护栏：提醒关闭桌面端文件防覆盖 → 备份并写全 <a:latin>/<a:ea> 与保留页码 → 回读磁盘 .pptx 校验
```

---

## 三、常见场景与对应路线

| 输入与目标 | 运行路线 | 实际处理 |
|---|---|---|
| **有文档/表格/旧稿，做一套新 PPT** | `ppt-master` `Default` | 解析材料 → 两阶段确认方案与模板（画图前想审逐页方案可开 `refine-spec`）→ 文案去味 + 整页 SVG 去框复核 → 导出可编辑 `.pptx` |
| **只有一个主题（零材料）** | `ppt-master` `topic-research` + `Default` / `Quick` | 公开事实缺口先联网查证并留出处；内部私有数据标 `【待补充数据】`，禁止虚构演示 KPI |
| **赶时间，跳过确认直接出稿** | `ppt-master` `Quick` | 默认关闭演讲备注，单次直出原生 SVG 与 `.pptx`，保留文案去味与 SVG 去框静态复核 |
| **旧 `.pptx` 一字不改，只重做排版** | `ppt-master` `Beautify` | 跳过文案改写（1:1 保字），仅按去框规范重构版面与原生图表 |
| **公司 `.pptx` 模板填内容 / 局部改几页** | `ppt-master` `Edit Native PPTX` | 未改页面字节级保留，保留母版页眉/Logo/主色板/页码，仅对改动页做增量去味与去框复核 |
| **外部截图还原成可编辑 `.pptx`** | `ppt-master` `Image to PPTX` | 像素级分层还原，保持原图版式与文字 |
| **把参考稿沉淀为复用模板** | `ppt-master` `Create Template` | 生成 `brand / style / layout / deck` 模板工作区 |
| **存量多页大稿（≥15 页）统一字体/清阴影** | `python-pptx` 批洗旁路 | 先征得同意并自动备份，显式写入 `<a:latin>` / `<a:ea>` 与主题字体，保存后回读磁盘 `.pptx` 校验 |

---

## 四、开箱对话指令

1. **有调研材料 + 公司模板，从头做汇报**：
   > `/nebula-ppt` 基于这份材料和附带的公司 `.pptx` 模板做一份约 10 页的部门汇报（不需要动画）。缺数据直接标【待补充数据】，不要编数字。
2. **零材料起步**：
   > `/nebula-ppt` 帮我做一份【主题】的汇报 PPT，受众是【业务负责人】，允许联网查公开数据并标清出处；走快速直出即可。
3. **只改现有 `.pptx` 的指定几页**：
   > `/nebula-ppt` 只修改这份 `.pptx` 的第 3 页和第 7 页：把第 3 页结论改成【……】，清掉内容区多余的嵌套灰框；其余页面保持原样。
4. **某页高密版式不满意，点名参考内置标杆重排**：
   > `/nebula-ppt` 第 4 页卡片感太重，参考内置 `02`（或 `03` / `04`）号去框标杆的分区比例重排这一页的 SVG，配色和页眉保持当前稿件不变。
5. **存量大稿批量统一字体与清阴影**：
   > `/nebula-ppt` 这份 30 页的旧 `.pptx` 内容不动，批量把全稿字体统一成微软雅黑、清掉形状阴影，保存后回读核对页码和对象数量。

*(注：演讲备注默认关闭；需要写讲义或做配音视频时，加一句“同时生成口语演讲备注”即可。)*

---

## 五、内置 5 张去框标杆图（按需单读去皮）

[`skills/nebula-ppt/examples/`](skills/nebula-ppt/examples/) 收录 5 张 16:9 去框汇报标杆 PNG（结构要点见 [`visual-rules.md`](skills/nebula-ppt/references/visual-rules.md)）。常规生成不加载图片；仅在无模板高密页版式不满意或你点名参考时单读对应 1 张，只借分区比例与无框层次重写原生 SVG（严禁照搬示例配色、页眉与文字）：

1. [01 双方案对比 + 无框四列指标（`01-comparison-metrics.png`）](skills/nebula-ppt/examples/01-comparison-metrics.png)
2. [02 三阶段顶条 + 六列开放流程（`02-three-phase-open-flow.png`）](skills/nebula-ppt/examples/02-three-phase-open-flow.png)
3. [03 双汇入单实色中枢（`03-hub-architecture-flow.png`）](skills/nebula-ppt/examples/03-hub-architecture-flow.png)
4. [04 左右双轨色点脊线 + 浅底小循环（`04-dual-spine-mini-loop.png`）](skills/nebula-ppt/examples/04-dual-spine-mini-loop.png)
5. [05 左文 + 引线指向右画布（`05-annotated-canvas-mapping.png`）](skills/nebula-ppt/examples/05-annotated-canvas-mapping.png)

---

## 六、依赖与安装

### 配套依赖
- **`ppt-master`（建议 `v7.3+`）**：[`https://github.com/hugohe3/ppt-master`](https://github.com/hugohe3/ppt-master)
- **`humanizer-zh`**：[`https://github.com/op7418/Humanizer-zh`](https://github.com/op7418/Humanizer-zh)（`npx skills add https://github.com/op7418/Humanizer-zh.git -g`）

### 安装 `nebula-ppt`
- **GitHub 仓库**：[`https://github.com/zhangyx1218/nebula-ppt`](https://github.com/zhangyx1218/nebula-ppt)
1. **CLI（Codex / Claude Code / Gemini CLI 等）**
   ```bash
   npx skills add https://github.com/zhangyx1218/nebula-ppt -g
   ```
2. **Antigravity（本地软链接）**：将本仓库 `skills/nebula-ppt` 软链接至 `~/.gemini/config/skills/nebula-ppt`，对话中输入 `/nebula-ppt` 调用。
3. **Gemini 客户端（桌面端 / Web / App / Chrome）**：进入 **Customize → Skills → Upload a skill**（Chrome 访问 `chrome://skills`），上传 `nebula-ppt.zip`（建议同步上传 `humanizer-zh`）。
