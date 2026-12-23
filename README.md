# Nebula PPT（`nebula-ppt` v1.4.0）

基于开放 Agent Skills（`SKILL.md`）标准的中文 PPT 制作与改版编排技能，配合 [`ppt-master`](https://github.com/hugohe3/ppt-master) 与 [`humanizer-zh`](https://github.com/op7418/Humanizer-zh) 使用，兼容 **Antigravity**、**Gemini 客户端（桌面端 / Web / App / Chrome / CLI）**、**OpenAI Codex** 与 **WorkBuddy**。

[`nebula-ppt`](skills/nebula-ppt/SKILL.md) 围绕 `ppt-master` 补齐中文汇报最容易出错的几件事：**编造数据、中文 AI 套话、版面框套框与模板味、跨页数字/术语前后打架**。排版、原生图表、实时预览和 `.pptx` 导出继续交给 `ppt-master`，不重复造流程，也不改动 `ppt-master` 或 `humanizer-zh` 本身。

---

## 一、分工与设计

| 环节 | `ppt-master` 负责什么 | `nebula-ppt` 补上什么 |
|---|---|---|
| **1. 事实与输入** | 文档解析（`source_to_md.py`）、`topic-research` 联网补缺、原稿导入 | 强制“先查证、禁编造”；禁止用 `Data class: scenario` 自行虚构 KPI/比例；改旧稿禁止只读纯文本盲猜版式 |
| **2. 方向确认与样张** | Stage 2 生成 3 个候选设计方向（`design_directions.candidates`）、`confirm_ui` 确认页、`refine-spec` 审稿能力 | **默认开启 `refine_spec`**（逐页定稿大纲、≤6 页短稿或要求直出时回落 `false` + `brief`）；把 3 个候选 1:1 做成可视化对比样张（默认 ≤80 行极简骨架 SVG，重视觉稿可选免配置原生生图），在 `--wait-only` 前发到聊天窗口 |
| **3. 文案与备注** | 生成每页文字、演讲备注（`notes/total.md`）与配音 | 默认关闭演讲备注；上屏正文与按需备注以子任务模式静默过 `humanizer-zh`（保留事实、比较基准与商务语域），后续只对变动句增量润色 |
| **4. 视觉去框与盲审** | 配色、视觉风格、图表/拓扑选型、字体字号与 SVG 绘制 | 规划期把正向秩序偏好融入 `visual_style_behavior`（不伪造 `(user)` 禁令）；落盘后跑 `check_unslop_svg.py` 静态机检（`Beautify` 带 `--frozen-text` 豁免原稿文本告警）；可选 `render_contact_sheet.py` 2×2 联系图盲审（`Edit Native PPTX` 直扫 `authoring-svg-flat/`，不碰 `finalize_svg.py`） |
| **5. 交付与大稿批洗** | SVG 几何检查（`svg_quality_checker.py`）与 `.pptx` 导出校验 | 补跨页业务口径核对（改前锁数字、`--diff-numbers` 防吞数、跨页术语统一）与分档交付说明；存量 ≥15 页旧稿提供 `python-pptx` 机械批洗旁路（防覆盖、写全东亚字体、回读校验） |

---

## 二、执行流程

```text
用户输入（材料 / 主题 / 旧 .pptx / 截图 / 修改指令）
  │
  ├─► 【全局两条规则】
  │     1. 缺公开事实先走 topic-research 并留出处；私密或无依据处标【待核实】/【待补充数据】，禁造数字
  │     2. 改既有稿件看不到画面时先索要截图，严禁只读纯文本盲猜版式
  │
  ├─► 【常规主线：交由 ppt-master 路由执行】
  │     ├─ 阶段 1｜按 Mandatory Load Order 进入唯一路线
  │     │         （Default / Quick / Beautify / Edit Native PPTX / Image to PPTX / Create Template）
  │     │         ├─ Stage 2 前置（仅 Default）：默认关备注；refine_spec 分档预置；
  │     │         │                              candidates[0..2] 1:1 视觉样张（默认骨架 SVG / 按需原生生图）
  │     │         ├─ 节点 A（每轮）：默认不写备注；新写/重写文案静默过 humanizer-zh + 短文案 3 条标尺
  │     │         │                 （Beautify / Image to PPTX / Create Template 跳过）
  │     │         └─ 节点 B（每轮）：正向秩序融入 visual_style_behavior；
  │     │                           静态机检 check_unslop_svg.py（Beautify 加 --frozen-text）；
  │     │                           可选 2×2 联系图盲审（Edit Native 直扫 authoring-svg-flat/）
  │     │
  │     └─ 阶段 2｜交付前业务口径收口
  │               跨页数字/概念核对 + --diff-numbers 防吞数；分档输出简短自然语言交付说明
  │
  └─► 【轻量旁路（仅按需启用）：python-pptx 机械批洗 / 纯网页兜底】
        触发：用户指定 / 纯网页无 ppt-master 沙盒 / ≥15 页存量大稿机械批洗（先征得同意）
        约束：提醒关闭桌面端文件防覆盖 → 备份并写全 <a:latin>/<a:ea> 与保留页码 → 回读磁盘 .pptx 校验
```

---

## 三、常见场景与路线

| 输入与目标 | 运行路线 | 实际处理 |
|---|---|---|
| **有文档/表格/旧稿，做一套新 PPT** | `ppt-master` `Default` | 解析材料 → 两阶段确认 + 3 张候选样张 → 默认开 `refine_spec` 画图前审稿 → 文案去味 + 去框机检 + 可选盲审 → 导出 `.pptx` |
| **只有一个主题（零材料）** | `topic-research` + `Default` / `Quick` | 公开事实缺口联网查证并留出处；内部数据标 `【待补充数据】` |
| **赶时间，跳过确认直接出稿** | `ppt-master` `Quick` | 默认关备注（`--no-notes`），单次直出原生 SVG 与 `.pptx`，保留文案去味与静态机检 |
| **旧 `.pptx` 一字不改，只重做排版** | `ppt-master` `Beautify` | 跳过节点 A（1:1 保字）；静态机检与盲审强制带 `--frozen-text`，只修视觉几何问题 |
| **公司 `.pptx` 模板填内容 / 局部改几页** | `ppt-master` `Edit Native PPTX` | 未改页字节级保留；静态机检与盲审直接扫描 `authoring-svg-flat/`，走 `--roundtrip` 导出 |
| **外部截图还原成可编辑 `.pptx`** | `ppt-master` `Image to PPTX` | 像素级分层还原，跳过节点 A/B |
| **把参考稿沉淀为复用模板** | `ppt-master` `Create Template` | 生成 `brand / style / layout / deck` 模板工作区 |
| **存量多页大稿（≥15 页）统一字体/清阴影** | `python-pptx` 批洗旁路 | 先征得同意并自动备份，同步写 `<a:latin>` / `<a:ea>` 与主题字体，保存后回读 `.pptx` 校验 |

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

*(演讲备注默认关闭；需要讲义或配音视频时，加一句“同时生成口语演讲备注”即可。)*

---

## 五、目录结构

```text
skills/nebula-ppt/
├── SKILL.md                         # 主编排入口（v1.4.0）
├── references/
│   ├── style-samples.md             # Stage 2 三风格样张（双轨：骨架 SVG / 按需原生生图）
│   ├── visual-rules.md              # 正向视觉偏好、整页 SVG 硬指标与 5 张标杆路由
│   └── blind-review.md              # 2×2 联系图盲审与分层自动修（含 Beautify / Edit Native 适配）
├── scripts/
│   ├── check_unslop_svg.py          # 零依赖 SVG / PPTX 静态巡检与 --diff-numbers / --frozen-text
│   └── render_contact_sheet.py      # 1×N 样张对比条（支持 --labels）与 2×2 联系图渲染
└── examples/                        # 5 张 16:9 去框汇报标杆 PNG（按需单读去皮）
    ├── 01-comparison-metrics.png
    ├── 02-three-phase-open-flow.png
    ├── 03-hub-architecture-flow.png
    ├── 04-dual-spine-mini-loop.png
    └── 05-annotated-canvas-mapping.png
```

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
3. **Gemini 客户端（桌面端 / Web / App / Chrome）**：进入 **Customize → Skills → Upload a skill**（Chrome 访问 `chrome://skills`），上传打包后的 `nebula-ppt.zip`（建议同步上传 `humanizer-zh`）。

---

## 七、致谢与参考（Credits）

- 核心排版、原生绘制、预览与导出主力：[`hugohe3/ppt-master`](https://github.com/hugohe3/ppt-master)
- 中文文案去 AI 味：[`op7418/Humanizer-zh`](https://github.com/op7418/Humanizer-zh)
- 中文排版细节、图表去味、数据参照系与短文案校验思路参考：[`heydamir/unslop`](https://github.com/heydamir/unslop)（Damir Sokolovsky, CC BY 4.0）
- 旧稿分级治理、未核验项显式声明与静态巡检机制思路参考：[`erkamyaman/unslop-anything`](https://github.com/erkamyaman/unslop-anything)（Erkam Yaman, MIT）
