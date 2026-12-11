---
name: uiflow
description: WorkBuddy 驱动的 UI 自动化测试工作台，覆盖「探索生成用例 → 人工固化 → 执行并出报告 → 人工审核 → 定时回归」五阶段。给出网址与凭证即可探索生成用例草稿，人工确认后由 WorkBuddy 执行并产出带截图的报告，审核放行后纳入 WorkBuddy 定时任务回归。附本地 HTML 工作流控制台，可查看/管理五阶段状态、用例与报告；可接入 GitHub Actions 在代码 push/PR 时触发回归。当需要对 Web 应用做 UI 冒烟/回归测试、生成用例、执行测试、导出报告、配置定时回归、接入 CI 或打开工作流页面时应使用此技能。
agent_created: true
---

# uiflow — UI 自动化测试工作台

以 WorkBuddy 为唯一执行主体的 UI 自动化测试技能。给它一个网址和凭证引用，它能探索页面生成用例草稿；人工固化后由 WorkBuddy 执行并产出带证据的报告；人工审核放行后由 WorkBuddy 定时回归。

## 核心原则

- **WorkBuddy 是唯一执行主体**：探索、执行、报告、回归全部由 WorkBuddy Agent 驱动，不依赖任何后端服务或外部模型。
- **单份用例资产**：全流程只读同一份用例文件，不导出第二份脚本，杜绝结论分叉。
- **两处人工门禁**：固化前确认规则（门禁①），报告后确认结果（门禁②）；未经门禁②放行的用例不进定时回归。
- **零部署**：clone 到 skills 目录 + 一句话初始化即可用。

## 触发语与流程映射

| 触发语 | 阶段 | 动作 |
|---|---|---|
| 「生成用例」+ URL/凭证引用 | 1 · 探索生成 | 浏览器探索主流程，产出草稿用例 |
| 「录制这个流程：…」 | 1 · 录制增强 | 按描述真实操作，轨迹拼成草稿 |
| 「固化用例」「审核用例」 | 2 · 人工固化（门禁①） | 人工 review，补全 Unknown 预期，固化 + 版本 v1 |
| 「执行测试」 | 3 · 执行报告 | 读固化用例，逐步执行、截图、写断言明细，出报告 |
| 「审核报告」「放行报告」 | 4 · 人工审核（门禁②） | 人工确认结果，写回放行标记 |
| 「执行待回归用例」 | 5 · 定时回归 | 只跑已放行用例，报告归档 |
| 「打开工作流页面」「查看测试看板」 | 控制台（W11） | 启动本地服务，浏览器打开 HTML 页面查看/管理五阶段 |
| 「接入 CI」「代码变动触发测试」 | CI（W13） | 产出 GitHub Actions 模板，push/PR 触发跑已放行用例 |

## 五阶段流程

### 阶段 1 · 探索生成用例

触发语：「生成用例」+ 目标 URL + 凭证引用（本地 env 变量名）。两种产出路径：**探索生成**（默认）与真实操作**录制**（W05）。

**探索生成步骤**：

1. **读取目标与凭证**：从用户给的 URL 与凭证引用读取目标信息。凭证只读本地 env 变量名，明文现场读取、用完即弃，绝不写入用例或报告。
2. **受控浏览器探索**：打开 URL，按主流程逐页观察，记录每一步的 `id`/`name`/`action`/定位/输入/`expect`/`evidence`，结构对齐 `assets/case-template.yaml`。定位按 `references/conventions.md` 的优先级选（role+name → 文本 → data-testid → CSS → XPath）；只用可观测条件判断页面稳定，不用 sleep。
3. **标注预期可信度**（每一步 `expect` 必填）：
   - `Observed`：探索中实际看到的状态（可见文案、元素出现/消失、URL 变化）——可作为通过条件。
   - `Rule Based`：由明确业务规则推导（如"登录成功后应跳转到列表页"）——可作为通过条件。
   - `Unknown`：无法确证的预期——**不可直接判为通过**，组装时会自动列入 `pending_human`，门禁①固化前必须人工补全。
   - 规则：探索时拿不准就标 `Unknown`，不要猜；缺失 `confidence` 由组装器兜底为 `Unknown`。
4. **记录轨迹**：用 `scripts/explorer.py` 的 `Explorer` 逐步累积探索观察，代替临场手写步骤列表：
   ```python
   from explorer import Explorer
   exp = Explorer(name, url, variables={...}, prerequisites=[...], ports=[...])
   exp.observe(step_id="open", action="navigate", to="{{target.url}}",
               expect=[{"type": "url"}], evidence="...")   # 缺 confidence -> Unknown
   exp.observe(step_id="detail", action="click", target={"role": "button", "name": "查看详情"})
   case = exp.finish()
   ```
   - 每步 `observe()` 立即追加一条（id 唯一、字段深拷贝、明文凭证字段当场拒绝）；`record` 是其别名。
   - **缺 confidence 的预期默认 Unknown**（探索拿不准，不擅自判通过，进 `pending_human`）；无预期的步骤补一条 Unknown 占位，同样待人工补全。这是与录制线 `Recorder`（默认 Observed）的关键差异。
   - `exp.steps` 可随时取轨迹快照回显确认。
5. **组装草稿**：`explorer.finish()` 内部把轨迹交给 `scripts/draft_case.py` 的 `build_draft_case()` 组装——它负责补默认可信度、收集 `pending_human`、拒绝明文凭证字段、写操作默认未授权。草稿状态固定 `draft`，`regression.enabled=false`，**不可直接执行**。若轨迹来自别处，也可直接调 `build_draft_case()`。
6. **落盘**：用 `write_draft()` 写入 `cases/<name>.yaml`。在对话中回报：产出路径、步骤数、`pending_human` 清单（提示人工需补全哪些预期）。
**录制路径**（W05，与探索生成并列的第二条产出线）：触发语「录制这个流程：…」。按用户描述逐步真实操作浏览器，用 `scripts/recorder.py` 的 `Recorder` 累积轨迹：
   - 每步调 `rec.record(step_id=..., action=..., expect=..., **fields)` 立即追加一条（id 唯一、`target`/`value`/`evidence` 等字段深拷贝、明文凭证字段当场拒绝）。
   - **预期来自实测**：录制步骤里缺 `confidence` 的预期默认标 `Observed`（可作通过条件，这是与探索生成的关键差异——探索拿不准标 Unknown，录制看到的就是实测）；没记录到任何预期的步骤补一条 Unknown 占位并进 `pending_human`，交门禁①人工补全，不擅自判通过。
   - `rec.steps` 可随时取轨迹快照回显给用户确认；`rec.finish()` 把轨迹交给与探索共用的 `build_draft_case()` 拼成草稿（状态 draft、回归关闭、写操作默认未授权、凭证安全一致）。
   - 结束同样用 `write_draft()` 落 `cases/`，并回报路径与 `pending_human`。录制定位与断言来自实测，质量高于纯探索，但草稿仍需经门禁①固化才可执行。

**门禁**：本阶段只产出「草稿」。未经门禁①（阶段 2）人工固化，任何草稿都不得被执行（`is_executable()` 对草稿恒为 False）。

### 阶段 2 · 人工固化（门禁①）

触发语：「固化用例」「审核用例」+ 草稿用例路径。人工逐条审核 `cases/` 中的草稿。

**固化步骤**：

1. **审核草稿**：展示草稿的步骤、定位、预期与 `pending_human` 清单，人工确认、修改预期或驳回。
2. **补全 Unknown**：对 `pending_human` 中每个步骤，人工给出可判定的预期（标 `Observed` 或 `Rule Based`）。只要还有一个预期为 `Unknown`，就不允许固化。
3. **固化**：把人工补全交给 `scripts/review_gate.py` 的 `solidify(case, resolutions=...)` —— 它写入补全、复检全部预期、通过则产出 `status=solid`、`version=v1`、`pending_human=[]` 的用例，并回写 `cases/`。
4. **执行门禁**：任何执行前调用 `assert_can_execute(case)` 校验；草稿或未固化用例直接拒绝，不得入队。`is_executable()`（W04）用于快速判断，两者一致。
5. **改动生成新版本**：已固化用例被修改时，用 `revise(case, changes=...)` 产出新版本（version+1）、状态回退草稿、取消门禁②放行（`regression.enabled=false`、`enabled_after_report` 清空），须重新走门禁①（及后续门禁②）。不静默覆盖原用例。
6. **写操作授权**：写操作步骤（`action` 属 submit/create/delete/update/upload/send/pay/publish/remove/post，或步骤带 `write: true`）在草稿中默认 `authorized: false`。人工在本工序确认后，通过 `solidify(case, resolutions=..., authorizations={step_id: true})` 写入授权。未获授权的写步骤在固化时即被拒绝，无法进入执行（见 `references/safety.md`）；用例被 `revise()` 改动后授权自动失效，须重新授权。

**门禁**：本阶段只有人工能确认固化；Agent 不得自行把草稿标记为 solid。

### 阶段 3 · 执行并生成报告

触发语：「执行测试」+ 已固化用例路径。WorkBuddy 驱动浏览器逐步执行。

**执行步骤**：

1. **执行门禁**：读用例后先调 `scripts/runner.py` 的 `execute_case()`——它内部先 `assert_can_execute()`，草稿或未固化用例直接拒绝。
2. **逐步执行**：由 WorkBuddy 把浏览器驱动注入 `execute_case()`（driver 需实现 `perform`/`check`/`screenshot`/`close_tabs`）。按用例步骤顺序执行动作，每步先截图再校验预期；截图实际写 `shots/<runId>/<stepId>.png`，结果中只记相对路径（报告可随目录移动）。
3. **断言明细**：逐条记录 `type`/`expected`/`actual`/`result`/`confidence`/`evidence`。任一断言失败则本次运行 `status=failed`。视觉断言（C 级）只作证据，不作为通过条件（见 `references/conventions.md`）。
4. **收尾清理**：`execute_case()` 在 `finally` 中关闭受控标签页，即使中途异常也清理；把本次启动的端口通过 `started_ports` 传入，写入 `cleanup.stopped_ports` 供关闭。执行前已在运行的服务保持原状。
5. **生成报告**：把运行结果 JSON 交给 `scripts/render_report.py` 的 `render(result, out_dir, secrets=[...])` 产出 Markdown（可 diff）+ HTML（截图相对路径 `<img>` 内嵌）。渲染确定可复现，凭证明文与密码变量引用一律掩码为 `***`，断言文本做 HTML 转义（页面内容当数据）。报告固定展示四类失败归因（用例过时/环境未就绪/时序问题/真实缺陷）与初步归因，最终以门禁②人工确认为准。报告状态「报告待审」，等待阶段 4。

Python 脚本与单测统一在虚拟环境中运行（见 README「开发环境」）。执行纪律见 `references/conventions.md`；安全边界见 `references/safety.md`。

### 阶段 4 · 人工审核报告（门禁②）

触发语：「审核报告」「放行报告」+ 运行 ID。人工查看报告与截图证据。

1. **审核报告**：确认执行结果真实、断言可靠、四类归因（用例过时/环境未就绪/时序/真实缺陷）判断合理；视觉断言只作证据，不单独判通过。
2. **放行**：审核通过后调 `scripts/release_gate.py` 的 `release(case, report=..., reviewer=...)` —— 人工标识必填，报告须 `passed` 且版本与用例一致；通过后写 `regression.enabled=true`、`enabled_after_report=<runId>`。
3. **审核不通过**：用例退回，修正后重走阶段 3~4，不放行。
4. **回归筛选**：`select_for_regression(cases)` 只挑已放行、版本匹配的用例；未审核或改动后未重审的用例自动排除，防止 flaky 用例污染回归。
5. **改动自动撤销**：用例被修改后由门禁①的 `revise()` 清空放行标记，须重新走门禁①与门禁②才能再进回归。

**门禁**：门禁②只能由人工放行（reviewer 必填）；Agent 不得自行写放行标记。

### 阶段 5 · 定时回归（WorkBuddy 即 CI）

触发语：「执行待回归用例」（对话手动跑一轮）；「每天 9 点执行待回归用例」（请 Agent 创建 WorkBuddy 定时任务，配置方法见 README「定时回归配置」）。两种触发走同一条链路，不导出第二份脚本。

**回归步骤**：

1. **筛选用例**：读取 `cases/` 下所有用例，调用 `scripts/release_gate.py` 的 `select_for_regression(cases)` —— 只保留门禁②已放行（`enabled=true` 且绑定报告）、结构合规的用例。草稿、未放行、版本不符、改动后未重审的用例一律跳过，不得因「定时到了」而放宽门禁。
2. **执行与报告**：对选中用例逐个走阶段 3 的执行链路（`execute_case()` → driver 注入 → 截图写 `shots/<runId>/` → 断言明细），再调 `render_report.py` 产出报告到 `reports/<runId>/`。运行 ID 建议带日期时间（如 `REG-20261211-0900`）便于归档。
3. **归档历史**：报告按用例 ID + 版本 + 运行时间可查；定时无人值守，结果不主动推送，下次对话说「查看最近的回归报告」汇总，或直接看 `reports/` 目录。
4. **不改资产**：定时回归只读用例、只写报告，不得修改用例的固化版本或放行标记。回归失败只记录与归因，修复须回到阶段 3~4 由人工走门禁②。

**边界**：WorkBuddy 自动化本身不监听 push/PR webhook；若需代码事件触发，用 `assets/ci/ui-regression.yml` 接入 GitHub Actions（W13）。两者依赖本机开机、WorkBuddy 运行、目标服务就绪（CI 模式依赖 runner）。用例 `regression.schedule`（5 段 cron）与 WorkBuddy 定时任务的 RRULE 不自动同步，以 automation 设置为准。

## 资源目录

- `assets/case-template.yaml`：用例模板（含 regression 配置段）。
- `assets/page/`：资料库 Page 模板（可选 GUI，初始化时实例化）。
- `assets/schema/`：Page 数据表结构（可选）。
- `references/conventions.md`：定位、等待、断言、归因、清理规范。
- `references/safety.md`：写操作策略与提示注入边界。
- `references/workbench.md`：Page 模板联动与已知坑（可选 GUI 时读）。
- `scripts/case_schema.py`：用例结构校验（W03）。
- `scripts/draft_case.py`：探索轨迹 → 草稿用例组装、默认可信度补全、明文凭证拦截（W04）。
- `scripts/explorer.py`：探索线轨迹记录器——逐步 `observe()` 累积观察、缺 confidence 默认 Unknown、与录制共用组装逻辑（阶段 1 探索配套）。
- `scripts/recorder.py`：真实操作录制器——逐步累积轨迹、实测预期默认 Observed、与探索共用组装逻辑（W05）。
- `scripts/review_gate.py`：门禁①固化、执行门禁校验、改动生成新版本并取消放行（W06）。
- `scripts/runner.py`：执行编排——逐步驱动、截图路径、断言明细、收尾清理（W07）。
- `scripts/render_report.py`：结果 JSON → Markdown + HTML，凭证脱敏、截图相对路径内嵌、四类归因（W08）。
- `scripts/release_gate.py`：门禁②审核放行、回归用例筛选、放行状态判断（W09）。
- `scripts/playwright_driver.py`：真实浏览器 driver——Playwright 系统 Edge、定位优先级、页面文字当数据、可注入 stabilize（W12）。
- `scripts/run_regression.py`：阶段 5 定时回归 / CI 入口——筛选已放行用例、驱动执行、出报告、连接抖动重试、fail-closed（W12/W13）。
- `scripts/ci_config.py`：CI 配置覆盖层——环境变量覆盖 target_url/channel、决定失败退出码，纯函数不改用例（W13）。
- `assets/ci/ui-regression.yml`：GitHub Actions 模板——push/PR 触发、可选起本地服务、上传报告/截图 artifact、失败阻断（W13）。
- `scripts/console_api.py`：HTML 控制台业务层——用例/报告聚合、执行/放行/固化入口，复用门禁校验（W11）。
- `scripts/console_server.py`：本地控制台 HTTP 服务——只绑 127.0.0.1，操作放后台线程（W11）。
- `assets/console/index.html`：五阶段工作流查看/管理单页，原生 JS 无 CDN（W11）。
- `cases/`：草稿与固化用例。
- `tests/`：pytest 单测（schema、草稿组装、录制/探索、门禁、执行、报告、driver、回归编排）。

## 当前状态

已完成 W01–W10 + W11 控制台 + W12 试点 + W13 标准 CI，阶段 1–5 全部端到端跑通：仓库骨架、规范文档、用例模板与 schema 校验、探索生成 + 真实操作录制两条产出线、固化门禁①、执行流程、报告渲染、审核放行门禁②、定时回归入口。阶段 1 探索线有 `Explorer` 记录器（与录制线对称，缺 confidence 默认 Unknown）；阶段 3 有 `playwright_driver.py`（Playwright 系统 Edge，可注入 stabilize 等异步渲染）；阶段 5 有 `run_regression.py` 无人值守入口（筛选已放行用例、连接抖动重试、fail-closed）；另有 W11 HTML 控制台（本地服务 + 单页查看/管理，操作复用门禁，只绑 127.0.0.1）。另有 W13 标准 CI 接入（`ci_config.py` 环境变量覆盖 target/channel + 失败退出码，`assets/ci/ui-regression.yml` 挂到被测仓库 push/PR，两种模式：测线上 / 起本地服务测本次改动，不改用例文件）。全量 **186 项单测通过**。WordPal 试点 `cases/wordpal-browse-books.yaml` 已 v4 固化并放行，真实浏览器执行曾达 13 条断言全绿；定时回归的 automation 按使用方本地按需创建。Python 脚本与单测统一在虚拟环境（`.venv/`）中运行。从零完整操作见 `OPERATION-GUIDE.md`。
