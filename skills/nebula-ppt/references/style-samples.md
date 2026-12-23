# Stage 2 三风格视觉样张

> 仅在 `Default` 路线 Stage 2 拟定 `design_directions.candidates[0..2]` 后按需加载；非 `Default` 路线或用户跳过时不加载。生成样张前不预读 Step 6 的 Executor 规范包，也不要求把样张直接当作正式页复用。

## 一、与 `candidates[0..2]` 1:1 绑定与防阻塞时序

1. **先写候选，再画样张**：先完成 3 个候选方向的 `name`、`palette`（6 个 HEX 角色色）、`typography` 和正向 `visual_style_behavior`。存入 `<project_path>/style_samples/` 的 `style_a`、`style_b`、`style_c` 严格按顺序对应 `candidates[0]`、`[1]`、`[2]`。
2. **合成对比图**：运行下方命令输出 `<project_path>/style_samples/samples_compare.png`（无 Chromium/Chrome/Edge 且无 Playwright 时，直接向用户展示 3 份原文件）：
   ```bash
   python3 "${NEBULA_DIR}/scripts/render_contact_sheet.py" \
     --samples "<project_path>/style_samples/<file_a>" "<project_path>/style_samples/<file_b>" "<project_path>/style_samples/<file_c>" \
     --labels "方案1：<name0>" "方案2：<name1>" "方案3：<name2>" \
     -o "<project_path>/style_samples"
   ```
3. **对齐 `confirm_ui` 时序，避免页面卡死**：先写入 `recommendations.stage2.json`，**同一回合在调用 `confirm_ui/server.py --wait-only` 之前**，把 `samples_compare.png` 发到聊天窗口，标清三张图分别对应确认页的方案 1 / 2 / 3（并说明网页点选或聊天回复均可），再进入 `--wait-only` 等待确认。不要在 Stage 1 到 Stage 2 之间停下干等聊天回复。
4. **重出上限**：用户对 3 张都不满意时，最多重出 1 轮；仍不满意则请用户直接指定配色、字体或版式倾向。

## 二、双轨生成方式

### 轨道 1（默认）：极简骨架 SVG（商务汇报 / 规划 / 架构 / 数据稿）

- **体量与取材**：从原始材料挑 1 页最有代表性的内容页（非封面）。固定 `viewBox="0 0 1280 720"`，每份 SVG 控制在 **80 行以内**，不引用外部 `data-icon` 或图片。
- **内容克制**：逐字填入对应候选方向的 6 个 HEX 色值和字体名；每张只写 **1 行真实主标题 + 3 个真实模块小标题（或 1 个真实核心指标）**，其余次级正文用低对比几何占位条示意，避免提前手搓整页细文或虚构数字。
- **拉出真实差异**：3 张必须采用不同版式骨架，例如：
  - 浅底编辑栅格 + 大号核心指标锚点；
  - 品牌深色左锚栏 + 右侧开放无框对比区；
  - 顶部三段流程条 + 下方双栏数据/结论区。
- **机检与承接**：合成对比图前先跑：
  ```bash
  python3 "${NEBULA_DIR}/scripts/check_unslop_svg.py" "<project_path>/style_samples"
  ```
  修完硬错误后再渲染对比图；确认后把所选候选的配色比例、明暗极性与版式骨架带入 Step 6。

### 轨道 2（按需）：宿主原生生图概念稿（品牌发布 / 产品宣传 / 重配图稿）

- **启用条件**：仅当稿件主打视觉氛围、配图占比高（或用户点名要看氛围图），且宿主自带免配置的 `host-native` 生图工具（如 `image-generator`）时启用。不得触发外部 API Key 配置或付费提示；无可用原生工具时自动回落轨道 1。
- **生成与提示词约束**：并发生成 3 张 `16:9` PNG（`style_a.png` / `style_b.png` / `style_c.png`），写入对应候选的主辅色倾向、明暗极性和版式骨架，并遵守 3 条限制：
  1. 画面内最多只保留 1 行 **≤10 字**的真实中文大标题；
  2. 正文与图表刻度全部用扁平色块条代替，**严禁生成具体 KPI 数字或密集小字**；
  3. 明确要求扁平矢量幻灯片质感（实色色块、干脆几何边缘），严禁 3D 渲染、发光玻璃拟态、霓虹渐变、密铺圆角卡墙和装饰性 Emoji。
- **展示说明**：发出对比图时附一行说明：“概念图只用来定色调极性与版式密度，正式稿以 100% 可编辑原生矢量形状和真实数据排版。”
