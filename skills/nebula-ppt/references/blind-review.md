# 2×2 盲审与分层自动修

> 仅在触发成稿复审时按需加载。零上下文子代理只读第 1 节；主代理执行第 2 节。

## 一、零上下文子代理核对清单

- **角色与输入**：零历史上下文只读审核，不改任何文件。输入：`2×2` 联系图 + `slide_texts.md` + 路线标记（`frozen_text` / `refine_spec_on` / `refine_spec_off`）。
- **视觉红线（看联系图）**：基础硬指标（嵌套框、胶囊数、颜色数量、配色纪律、编号齐整等）以 [`visual-rules.md`](visual-rules.md) 第 2 节为准，盲审重点盯渲染后才容易看出的空间问题：
  - 连线交叉或错位：箭头穿过正文、起点终点悬空或明显绕远。
  - 辅区抢主视觉：底部强调条或次要侧栏比主体表格/图表更醒目。
  - 对齐与边界：明显错位、文字/图形溢出画布或贴边过紧。
  - 局部过密：单页色块或容器扎堆，缺少视觉焦点和留白呼吸。
- **文案红线（读 `slide_texts.md`；`frozen_text` 跳过本项只查视觉）**：
  - 眉标、主标题、底部收口三处复读同一结论。
  - 画图阶段擅自凑数的假 KPI 或把无意义参数硬塞大号数字卡。
  - 跨页术语、状态名或数值区间符号不统一。
  - 标点/问句过密或语气过于单一。
  - 仅当 `refine_spec_off` 时追加检查 AI 空泛套词（如“破局、赋能、抓手、闭环”等无具体事实支撑的动词）。
- **勿误判清单**：
  - 泳道图合理的跨角色流转线（只要不压字、方向清晰）。
  - 故意设定的章节深色强调页或封面/结尾锚点块。
  - 按章节系统性编码的页眉色或模块分组色。
  - 业务必需的高密对照表（表格本身不视为“信息过载”）。
- **输出格式（严禁凑数，拿不准标 `疑似`）**：
  `级别（高/中/建议）| 页码 | 看到的画面或文本依据 | 改法`
  无明显问题时直接输出“未发现高/中优先级问题”。

## 二、主代理执行、分层自动修与降级规则

> 路径约定：本技能脚本用 `${NEBULA_DIR}/scripts/...`，`ppt-master` 脚本用 `${SKILL_DIR}/scripts/...`。

- **时机与适用范围**：
  - `Default`：在 Step 7.2 `finalize_svg.py` 之后（渲染 `svg_final/`，图标已内联）、Step 7.3 `svg_to_pptx.py` 导出之前运行；视觉 + 文案全量盲审。若已开启 `refine_spec`，保护用户拍板的业务措辞（只自动修格式、符号、复读删除与错字，业务措辞改动列为建议）。
  - `Beautify`：同上时机；传 `frozen_text`，只审/只改视觉与版式，不动正文。
  - `Edit Native PPTX`：在 `svg_to_pptx.py --roundtrip` 导出前直接扫描 `<workspace>/authoring-svg-flat/`，加 `--pages` 覆盖改动页与相邻页。**按页区分文案口径**：仅对未改文案的页面做纯视觉检查；改写过文案的页面正常检查文案。**严禁对 `Edit Native PPTX` 运行 `svg_quality_checker.py --canonical-authoring` 或 `finalize_svg.py`。**
  - `Quick` / `Image to PPTX` / `Create Template`：默认跳过（`Quick` 可在交付说明中提示按需补跑）。
- **生成联系图**：
  ```bash
  python3 "${NEBULA_DIR}/scripts/render_contact_sheet.py" "<project_or_workspace>"            # 全稿（自动识别 svg_final / svg_output / authoring-svg-flat）
  python3 "${NEBULA_DIR}/scripts/render_contact_sheet.py" "<project_or_workspace>" --pages ... # 局部
  ```
- **修前备份（必做）**：改任何 SVG 前先备份原目录，支持用户一句话回退：
  - `Default` / `Beautify`：`<project>/svg_output/` → `<project>/.nebula_review/svg_output_pre_review/`
  - `Edit Native PPTX`：`<workspace>/authoring-svg-flat/` → `<workspace>/.nebula_review/authoring_pre_review/`
- **分层自动修（本阶段上限 1 轮，与节点 B 静态自修各自独立，合计 ≤2 轮，禁循环）**：
  - **直接自动修**：高/中优先级确定性缺陷（对齐、溢出、符号/区间符统一、编号齐整、明显复读删除、错字）+ 局部视觉/版式修复（删多余底部总结条、淡化抢镜辅区底色、理顺交叉连线、收口无语义配色、精简过载卡片）。`Beautify` 下跳过全部文字类修改。
  - **停下并列为建议（不自动改）**：整页结构推倒重排、拆页/合页、本轮需大改页数超过全稿 30%，或涉及改写用户已审定/冻文的业务措辞。
- **修后同步链（只要改过任一 SVG 均必跑）**：
  - **`Default` / `Beautify`**：
    1. 在 `svg_output/` 完成修改；
    2. 重跑 `python3 "${SKILL_DIR}/scripts/svg_quality_checker.py" "<project_path>" --canonical-authoring --stage final --json`；
    3. 重跑 `python3 "${NEBULA_DIR}/scripts/check_unslop_svg.py" "<project_path>/svg_output"`（**`Beautify` 必加 `--frozen-text`**）与 `python3 "${NEBULA_DIR}/scripts/check_unslop_svg.py" --diff-numbers "<project>/.nebula_review/svg_output_pre_review" "<project>/svg_output"`（必须 0 吞数）；
    4. 重跑 `python3 "${SKILL_DIR}/scripts/finalize_svg.py" "<project_path>"` 与 `render_contact_sheet.py "<project_path>"`，再进入 Step 7.3 导出。
  - **`Edit Native PPTX`**：
    1. 在 `authoring-svg-flat/` 完成修改；
    2. 重跑 `python3 "${NEBULA_DIR}/scripts/check_unslop_svg.py" "<workspace>/authoring-svg-flat"` 与 `--diff-numbers "<workspace>/.nebula_review/authoring_pre_review" "<workspace>/authoring-svg-flat"`（核对未计划变更的数字未被吞掉）；
    3. 重跑 `render_contact_sheet.py "<workspace>" --pages ...`，再按 `Edit Native` 路线自身校验与 `svg_to_pptx.py --roundtrip` 导出。
- **环境降级**：
  - 无 Chrome/Edge/Playwright 或无终端：跳过渲染，交付说明里如实标明“未执行视觉渲染复审”。
  - 宿主无支持读图的独立子代理：改由主代理直接读取 2×2 联系图与 `slide_texts.md` 做 1 轮自审，交付说明标明“同会话自审，非独立盲审”。
