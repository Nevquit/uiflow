---
name: uiflow
description: WorkBuddy 驱动的 UI 自动化测试工作台，覆盖「探索生成用例 → 人工固化 → 执行并出报告 → 人工审核 → 定时回归」五阶段。给出网址与凭证即可探索生成用例草稿，人工确认后由 WorkBuddy 执行并产出带截图的报告，审核放行后纳入 WorkBuddy 定时任务回归。当需要对 Web 应用做 UI 冒烟/回归测试、生成用例、执行测试、导出报告或配置定时回归时应使用此技能。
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
4. **组装草稿**：把探索轨迹交给 `scripts/draft_case.py` 的 `build_draft_case()` 组装——它负责补默认可信度、收集 `pending_human`、拒绝明文凭证字段。草稿状态固定 `draft`，`regression.enabled=false`，**不可直接执行**。
5. **落盘**：用 `write_draft()` 写入 `cases/<name>.yaml`。在对话中回报：产出路径、步骤数、`pending_human` 清单（提示人工需补全哪些预期）。
6. **录制路径**（W05）：按用户描述逐步真实操作浏览器，每一步立即追加轨迹，结束后同样走 `build_draft_case()` 拼成草稿；定位与断言来自实测，质量高于纯探索。

**门禁**：本阶段只产出「草稿」。未经门禁①（阶段 2）人工固化，任何草稿都不得被执行（`is_executable()` 对草稿恒为 False）。

### 阶段 2 · 人工固化（门禁①）

1. 在对话或 Page 中逐条审核草稿，可修改或驳回。
2. 带 `Unknown` 预期的步骤必须人工补全，不允许跳过。
3. 审核通过 = 固化 + 启用 + 版本 v1；未固化用例入队执行必须被拒绝。
4. 已固化用例被修改后生成新版本，不静默覆盖。

### 阶段 3 · 执行并生成报告

1. 读取已固化用例，按步骤驱动浏览器执行。
2. 每步立即写状态与截图路径（落 `shots/<runId>/`），逐条写断言明细（期望/实际/结果/证据）。
3. 调用 `scripts/render_report.py` 产出 Markdown（可 diff）+ HTML（截图相对路径内嵌）。
4. 报告状态「报告待审」，等待阶段 4。

执行纪律见 `references/conventions.md`；安全边界见 `references/safety.md`。

### 阶段 4 · 人工审核报告（门禁②）

1. 人工查看报告与证据，确认执行结果真实、断言可靠、归因合理。
2. 审核通过 = 用例放行进入定时回归队列（`regression.enabled: true`）。
3. 审核不通过 = 用例退回，修正后重走阶段 3~4。
4. 未放行的用例不进定时回归，防止 flaky 用例污染回归。

### 阶段 5 · 定时回归（WorkBuddy 即 CI）

1. 由 WorkBuddy 定时任务（automation）或对话触发，读取所有 `regression.enabled: true` 的用例。
2. 由 WorkBuddy 执行，每轮产出报告归档到 `reports/<runId>/`。
3. 可按用例 ID + 版本 + 时间查看报告历史。
4. 边界：无 push/PR 事件触发；依赖本机 WorkBuddy 运行与目标服务就绪。

## 资源目录

- `assets/case-template.yaml`：用例模板（含 regression 配置段）。
- `assets/page/`：资料库 Page 模板（可选 GUI，初始化时实例化）。
- `assets/schema/`：Page 数据表结构（可选）。
- `references/conventions.md`：定位、等待、断言、归因、清理规范。
- `references/safety.md`：写操作策略与提示注入边界。
- `references/workbench.md`：Page 模板联动与已知坑（可选 GUI 时读）。
- `scripts/case_schema.py`：用例结构校验（W03）。
- `scripts/draft_case.py`：探索轨迹 → 草稿用例组装、默认可信度补全、明文凭证拦截（W04）。
- `scripts/render_report.py`：结果 JSON → Markdown + HTML。
- `scripts/init_workbench.py`：Page 与数据表初始化（可选 GUI 时读）。
- `cases/`：草稿与固化用例。
- `tests/`：pytest 单测（W03 schema、W04 草稿组装）。

## 当前状态

已完成 W01–W04：仓库骨架、规范文档、用例模板与 schema 校验、探索生成流程。阶段 1 的探索生成路径可用（录制增强见 W05）；阶段 2–5 的细节与脚本随 W06–W12 补全。
