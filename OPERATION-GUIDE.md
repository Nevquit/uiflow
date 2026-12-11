# uiflow 完整操作指南

适用版本：`Nevquit/uiflow`，W01–W13 全部完成。核对时仓库 HEAD 为 `32ba50a`，工作区干净，虚拟环境内 `186 passed`。

这份指南按「从零安装 → 五阶段完整走一遍 → 定时回归 / CI → 收尾」的顺序写。你照做一次即可覆盖全部已开发功能。

---

## 0. 先记住六条纪律

1. **目标是线上** `https://www.wordpal.cloud/`，不要启动本地 8000 端口。
2. 所有 Python 命令都用项目虚拟环境 `.venv`，不用系统 Python。
3. 探索拿不准的预期标 `Unknown`，不能猜；`Unknown` 在门禁①补全前不可判通过。
4. 草稿不可执行；未放行的用例不进回归。两道人工门禁不能由 Agent 或 CI 代替。
5. 等异步渲染只用可观测条件，不写固定 `sleep`。
6. HTML 控制台用完必须关停；本地服务只绑 `127.0.0.1:8765`。

---

## 1. 从零安装

### 1.1 装成 WorkBuddy Skill

用户级（跨项目可用，推荐）：

```bash
git clone https://github.com/Nevquit/uiflow.git ~/.workbuddy/skills/uiflow
```

项目级（随代码库共享）：

```bash
mkdir -p <你的项目>/.workbuddy/skills
git clone https://github.com/Nevquit/uiflow.git <你的项目>/.workbuddy/skills/uiflow
```

clone 完成后重启 / 刷新 WorkBuddy，让技能入口 `SKILL.md` 被加载。

### 1.2 准备 Python 虚拟环境

进入 `uiflow/` 目录：

```bash
python -m venv .venv
```

Windows PowerShell：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install playwright
```

Git Bash：

```bash
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -m pip install playwright
```

说明：

- `requirements.txt` 只含 `pytest` 和 `PyYAML`；Playwright 需要单独装。
- 本机回归用系统 Edge，脚本默认 `channel="msedge"`，**不需要**下载 Chromium。
- CI runner 用 `channel="chromium"`，CI 模板里会执行 `playwright install --with-deps chromium`。
- 如果 pip 拉包 502，加代理：`--proxy http://127.0.0.1:7897`。
- 本项目此前 `pip install playwright` 曾因 CDN 502 失败，最终用代理成功；浏览器改为系统 Edge 后不再依赖 Chromium 下载。

### 1.3 自检

```bash
.\.venv\Scripts\python.exe -m pytest -q
```

预期：

```text
186 passed
```

检查浏览器：

```powershell
.\.venv\Scripts\python.exe -c "from playwright.sync_api import sync_playwright; p=sync_playwright().start(); b=p.chromium.launch(channel='msedge', headless=True); print('EDGE_OK'); b.close(); p.stop()"
```

能打印 `EDGE_OK` 即可。若本机没有 Edge，把命令里的 `msedge` 换成 `chromium`，并用 `playwright install chromium` 安装浏览器。

---

## 2. 阶段 1：探索生成 case（WorkBuddy）

在 WorkBuddy 对话里说：

> 生成用例：目标 `https://www.wordpal.cloud/`，场景是「教材库只读浏览」，无登录凭证。用 uiflow 探索页面，产出草稿用例。

Agent 会：

1. 用内置浏览器打开目标，按主流程观察页面。
2. 每一步记录 `id`/`action`/`target`/`expect`/`evidence`。
3. 用 `scripts/explorer.py` 的 `Explorer.observe()` 累积轨迹，`finish()` 交给 `build_draft_case()` 组装。
4. 写入 `cases/<name>.yaml`，状态固定为 `draft`，`regression.enabled=false`。

期望看到 Agent 回报：

- 用例路径，如 `cases/wordpal-browse-books.yaml`
- 步骤数
- `pending_human` 清单（哪些预期还是 `Unknown`）

如果你想按真实操作轨迹生成草稿，也可以说：

> 录制这个流程：打开首页 → 点「浏览教材库」→ 查看 CET4 词汇 → 查看详情 → 返回教材库。

录制线用 `Recorder`，预期默认 `Observed`；探索线拿不准默认 `Unknown`。两条线最终都产 `draft`，都必须过门禁①。

**检查点**：打开生成的 YAML，确认 `status: draft`、`pending_human` 非空或已列出，`regression.enabled: false`。不要执行草稿。

---

## 3. 阶段 2：人工固化（门禁①）

人工逐条看草稿，重点看：

- 定位是否稳定：优先 `role+name` → 文本 → `data-testid` → CSS → XPath。
- 每条 `expect` 的 `confidence`：`Observed` / `Rule Based` 可作通过条件，`Unknown` 必须补全。
- 写操作（`submit/create/delete/update/upload/send/pay/publish/remove/post` 或 `write: true`）默认 `authorized: false`，需要人工授权。

然后对 WorkBuddy 说：

> 固化用例 `cases/<name>.yaml`。把 pending_human 里的第 X 步预期补成「……」（Observed/Rule Based）。写操作授权：step_id=true。

Agent 调 `review_gate.solidify(case, resolutions=..., authorizations=...)`，写入补全并复检。成功后用例变成：

```yaml
status: solid
version: 1
pending_human: []
regression:
  enabled: false
```

**失败情形**：

- 仍有 `Unknown` → 拒绝固化。
- 写步骤没授权 → 拒绝固化。
- 已固化用例被改动 → 用 `revise()` 产生新版本，状态回退 `draft`，放行标记自动清空，必须重走门禁①和②。

也可用 HTML 控制台的固化入口做这件事（见第 7 节），但补全内容仍由人决定。

**检查点**：`status: solid`，`pending_human: []`，`regression.enabled` 仍为 `false`。

---

## 4. 阶段 3：执行测试并出报告（WorkBuddy）

对 WorkBuddy 说：

> 执行测试 `cases/<name>.yaml`，用系统 Edge，目标地址就用用例里的线上地址。

Agent 会：

1. 先调 `assert_can_execute(case)`，草稿直接拒绝。
2. 注入 `PlaywrightDriver`，按步骤执行；每步先截图再校验。
3. 截图写 `shots/<runId>/<stepId>.png`，结果里只记相对路径。
4. 调 `render_report.render()` 生成 `reports/<runId>/`：
   - `<runId>.json`：结构化断言明细
   - `<runId>.md`：可 diff 的 Markdown
   - `<runId>.html`：内嵌相对路径截图的 HTML
5. 断言逐条记录 `type`/`expected`/`actual`/`result`/`confidence`/`evidence`；任一失败则整轮 `failed`。
6. 报告展示四类归因（用例过时 / 环境未就绪 / 时序问题 / 真实缺陷），最终由门禁②人工确认。

试点基线：`cases/wordpal-browse-books.yaml` 的 v4 曾跑出 13 条断言全绿。本地 `reports/`、`shots/` 按设计在 `.gitignore` 中，当前目录为空；报告不入库。

**检查点**：

```text
reports/<runId>/<runId>.json 存在
reports/<runId>/<runId>.html 可打开且截图能显示
status: passed
```

---

## 5. 阶段 4：人工审核报告（门禁②）

人工打开报告和截图，确认：

- 断言真的通过，不是误判。
- 视觉断言只作证据，不单独判通过。
- 归因判断合理。

然后对 WorkBuddy 说：

> 审核报告 `<runId>`，放行 `cases/<name>.yaml`，reviewer=你的名字。

Agent 调 `release_gate.release(case, report=..., reviewer=...)`。校验通过后写入：

```yaml
regression:
  enabled: true
  enabled_after_report: <runId>
```

`reviewer` 必填，报告必须 `passed`，报告里的用例名和版本必须与用例一致。任何一项不符都放行失败。

也可以在 HTML 控制台点「放行」，填 reviewer 并二次确认；页面底层复用同一个 `release()`，绕不过校验。

**检查点**：`regression.enabled=true` 且 `enabled_after_report` 等于刚才的 runId。

---

## 6. 阶段 5：定时回归与标准 CI

### 6.1 WorkBuddy 定时回归（主路径）

对 WorkBuddy 说：

> 每工作日 9 点执行待回归用例。

Agent 创建一条 automation，周期：

```text
FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=9;BYMINUTE=0
```

任务 prompt 用这份自包含文本（未来运行看不到当前对话）：

> 在 uiflow 项目目录下执行定时回归。用 `.venv/Scripts/python.exe scripts/run_regression.py` 跑一整轮（脚本内部自动完成筛选、执行、截图、报告）。只跑已放行用例，不改任何用例的放行状态。若目标服务未就绪或浏览器失败，记录原因并保留已产生的报告。完成后汇报本轮 run_id、选中用例数、各用例 passed/failed 与报告目录。所有 Python 脚本用项目 `.venv` 解释器。

手动跑一轮（和 automation 同一条链路）：

```bash
.\.venv\Scripts\python.exe scripts/run_regression.py
```

脚本内部：加载 `cases/` → `select_for_regression()` 只挑已放行用例 → `PlaywrightDriver` → `execute_case()` → `render()` → 写 `reports/REG-*/`。

结果查看：

> 查看最近的回归报告。

或直接看 `reports/` 目录。定时结果不主动推送。

注意：用例里的 `regression.schedule` 是 5 段 cron 声明，与 WorkBuddy automation 的 RRULE **不自动同步**。以 automation 设置为准；要并存就人工保持一致。

### 6.2 GitHub Actions（代码 push / PR 触发）

模板：`assets/ci/ui-regression.yml`。

用法：把它复制到**被测仓库**的 `.github/workflows/ui-regression.yml`。触发条件为 push / PR 到 `main`，另支持 Actions 页手动触发。

两种模式：

| 模式 | 设置 | 说明 |
|---|---|---|
| A 测线上 | `UIFLOW_TARGET_URL: ""` | 用例保持线上地址，push 只当触发信号，做线上冒烟 |
| B 测本次改动 | 在「启动被测服务」步骤起服务，`UIFLOW_TARGET_URL` 填 `http://127.0.0.1:8000/` | 真正验证这次提交；uiflow 不改用例文件，只覆盖传给浏览器的地址 |

环境变量：

| 变量 | 默认 | 作用 |
|---|---|---|
| `UIFLOW_TARGET_URL` | 空 | 覆盖用例 `target.url` |
| `UIFLOW_BROWSER_CHANNEL` | `chromium` | CI runner 用自带 Chromium；本机可改 `msedge` |
| `UIFLOW_FAIL_ON_FAILED` | `true` | 失败非零退出，阻断合并；`false` 仅通知 |

CI 只执行末端：生成、固化、放行仍必须在 WorkBuddy 里人工完成。CI 无权改用例文件，也不跑未放行用例。报告与截图通过 artifact 上传，Job Summary 汇总最新 markdown。

如果 fork 了 uiflow，记得把模板里 `repository: Nevquit/uiflow` 改成你的 fork；且已放行用例必须已推送到远端，CI 检出的是远端版本。

---

## 7. HTML 工作流控制台（查看 / 管理）

启动：

```bash
.\.venv\Scripts\python.exe scripts/console_server.py --port 8765
```

浏览器打开：

```text
http://127.0.0.1:8765/
```

能做的事：

- 看五阶段状态：草稿 / 固化 / 放行 / 总数。
- 看用例列表：名称、版本、status、放行态、步骤数、pending_human、目标地址。
- 看报告列表：run_id、状态、断言数、通过数、错误；点开看详情弹窗。
- 点「固化」调用 `solidify()`，点「放行」调用 `release()`，点「执行」后台跑 `run_regression.run()`。
- 服务只绑 `127.0.0.1`，页面无 CDN，报告弹窗保留 `<b>/<br>` 标签、其余文本转义。

边界：

- **探索生成草稿依赖 Agent 用浏览器看页面，页面触发不了**。控制台只做查看和管理。
- 危险操作复用现有门禁，页面绕不过校验。
- 用完按 `Ctrl+C` 关停；确认 8765 不再监听。

---

## 8. 完整验收清单

照指南走完后，逐项打勾：

- [ ] `git clone` 到 skills 目录，WorkBuddy 已加载 `uiflow` 技能。
- [ ] `.venv` 建好，`pytest -q` 输出 `186 passed`。
- [ ] 系统 Edge 能启动（或已改用 Chromium）。
- [ ] 阶段 1 产出 `cases/<name>.yaml`，`status: draft`，有 `pending_human`。
- [ ] 阶段 2 补全 Unknown、授权写步骤，固化后 `status: solid`、`version: v1`。
- [ ] 阶段 3 产出 `reports/<runId>/` 三件套和 `shots/<runId>/` 截图，断言通过。
- [ ] 阶段 4 填 reviewer 放行，`enabled=true`、`enabled_after_report=<runId>`。
- [ ] 阶段 5 手动跑 `run_regression.py` 一轮成功；automation 已按需创建（如工作日 9:00）。
- [ ] CI 模板已放到被测仓库，push / PR 能触发，失败时阻断。
- [ ] HTML 控制台打开、查看、放行/执行走过一遍，结束后已关停 8765。
- [ ] 没有启动本地 8000；报告和截图留在本地 gitignore 目录，未误提交。

---

## 9. 常见坑速查

| 现象 | 处理 |
|---|---|
| pip 拉包 502 | 加 `--proxy http://127.0.0.1:7897` |
| Playwright 下载 Chromium 502 | 本机改用系统 Edge `channel="msedge"` |
| 同名按钮 strict mode 报错 | driver 已取 `.first`，不要改回严格匹配 |
| 断言读到「正在加载…」 | 用 `stabilize` 等可观测条件，不加固定 sleep |
| `ERR_CONNECTION_CLOSED` | 回归入口已对 goto 重试 3 次；仍失败按环境未就绪归因 |
| 用例改了但还在回归 | 不可能；`revise()` 会清空放行标记，须重走门禁①② |
| CI 跑不到新用例 | 检查用例是否已推送远端，以及 `regression.enabled` 是否为 true |
| 控制台报告弹窗标签被转义 | 已修复为只 esc 文本、保留 `<b>/<br>` |
| 8765 关不掉 | 用 PowerShell 找到监听进程再停止，不要只关浏览器标签 |

---

## 10. 当前本机状态（清理后）

按你的要求，本地已安装物已全部清除，当前是一台「干净机器」：

- 仓库：`C:/Users/hg/WorkBuddy/2026-12-11-11-25-43/uiflow`（源码、用例、测试、指南均保留）
- 远端：`https://github.com/Nevquit/uiflow.git`
- `.venv/` 已删除；`reports/`、`shots/` 已删除，会在首次运行时自动重建
- 用户级 `~/.workbuddy/skills/` 下三个技能（旧 `ui-smoke-test`、`westockdata`、`k12-smart-teacher__skillhub`）已送入回收站
- 三个技能的备份在 `C:/Users/hg/WorkBuddy/2026-12-11-11-25-43/cleanup-backup-20261211-1940/`，确认不再需要后可自行删除
- `uiflow WordPal 定时回归` automation 已删除；另一条无关 automation 保留
- 8765 无监听进程；没有启动 8000
- 没有已绑定的 WorkBuddy Connector

因此，你现在按第 1 节从零装一遍，正好可以完整验证这份指南。指南文件与 README/SKILL 的文档修正尚未提交，按你「一功能一推送」的习惯，确认后再单独提交即可。
