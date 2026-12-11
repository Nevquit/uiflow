# uiflow

WorkBuddy 驱动的 UI 自动化测试工作台。给一个网址和凭证引用，WorkBuddy 探索页面生成用例草稿；人工固化后由 WorkBuddy 执行并产出带截图的报告；人工审核放行后由 WorkBuddy 定时回归。

## 为什么是 uiflow

- **零部署**：不是独立服务，是 WorkBuddy Skill。clone 到 skills 目录 + 一句话初始化即可用。
- **WorkBuddy 即执行主体**：探索、执行、报告、回归都由 WorkBuddy 驱动，不接外部模型、不建后端。
- **两处人工门禁**：固化前确认规则，报告后确认结果；人始终掌握放行权。
- **单份用例资产**：全流程只读同一份用例，不存在脚本与用例结论分叉。

## 五阶段流水线

```
探索生成 case → 人工固化(门禁①) → WorkBuddy 执行出报告 → 人工审核(门禁②) → 定时回归
   WorkBuddy          人              WorkBuddy              人              WorkBuddy
```

| 阶段 | 执行主体 | 产物 |
|---|---|---|
| 1 探索生成 case | WorkBuddy | 草稿用例 |
| 2 人工固化 | 人 | 已固化用例 vN |
| 3 执行出报告 | WorkBuddy | 报告 + 截图 |
| 4 人工审核 | 人 | 放行标记 |
| 5 定时回归 | WorkBuddy | 回归报告历史 |

## 操作指南

想从零按完整五阶段走一遍，直接看 [OPERATION-GUIDE.md](OPERATION-GUIDE.md)。指南覆盖安装、探索生成、固化门禁、执行报告、审核放行、定时回归、GitHub Actions、HTML 控制台与收尾纪律。

## 安装

1. Clone 到 WorkBuddy skills 目录（用户级，跨项目可用）：

   ```bash
   git clone https://github.com/Nevquit/uiflow.git ~/.workbuddy/skills/uiflow
   ```

   或项目级（随代码库共享）：放入项目的 `.workbuddy/skills/uiflow/`。

2. 在 WorkBuddy 对话中说「初始化 uiflow 工作台」（可选，仅当需要资料库 GUI 控制台时）。

3. 开始使用：对话说「生成用例」并给出目标 URL 与凭证引用。

## 使用示例

- 「对 http://127.0.0.1:8000 生成用例，凭证用本地 env」
- 「录制这个流程：登录 → 进入教材页 → 检查列表」
- 「执行测试」
- 「审核报告，放行 RUN-xxx」
- 「执行待回归用例」

## 触发语

| 触发语 | 作用 |
|---|---|
| 生成用例 | 探索目标 URL，产出草稿用例 |
| 录制这个流程 | 按真实操作轨迹生成草稿 |
| 固化用例 / 审核用例 | 门禁①：确认用例，固化版本 |
| 执行测试 | 执行固化用例，出报告 |
| 审核报告 / 放行报告 | 门禁②：确认结果，放行回归 |
| 执行待回归用例 | 跑所有已放行用例 |

## 定时回归配置（阶段 5 · WorkBuddy 即 CI）

uiflow 不依赖 GitHub Actions：定时回归由 WorkBuddy 的定时任务（automation）驱动，跑的是与阶段 3 同一份已放行用例，不导出第二份脚本。

### 前置条件

- 用例已过门禁①固化、门禁②放行（`regression.enabled: true` 且绑定 `enabled_after_report`）。
- 跑回归的机器需开机、WorkBuddy 在运行、目标服务已就绪。
- 用例被改动后放行标记自动失效（`revise()` 会清空），定时任务会自动跳过这些用例；须重走门禁①②才会再进回归。

### 创建定时任务

在 WorkBuddy 对话中说一句「每工作日 9 点执行待回归用例」，Agent 会创建一条周期任务。等价配置：

- 周期：工作日 09:00（`FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=9;BYMINUTE=0`）
- 工作目录：安装 uiflow 的项目目录
- 状态：ACTIVE

**一条命令跑完整轮**（automation 与手动触发都走这个入口，不靠临时手写脚本）：

```bash
.venv/Scripts/python.exe scripts/run_regression.py
```

`run_regression.py` 内部串起：加载 `cases/` → `release_gate.select_for_regression()` 只挑已放行用例 → `playwright_driver.PlaywrightDriver` 驱动系统 Edge（复用的本机浏览器，无需下载 Chromium）→ `runner.execute_case()` 执行 → `render_report.render()` 写报告。内置 `stabilize`（用可观测条件等异步渲染，禁固定 sleep）与连接抖动重试（`ERR_CONNECTION_CLOSED/RESET` 重试 3 次）。driver 由模块工厂注入，单测用 fake 不启动真浏览器。

任务 prompt 自包含（未来运行不会看到当前对话），可直接复制使用：

> 在 uiflow 项目目录下执行定时回归。用 `.venv/Scripts/python.exe scripts/run_regression.py` 跑一整轮（脚本内部自动完成筛选、执行、截图、报告）。只跑已放行用例，不改任何用例的放行状态。若目标服务未就绪或浏览器失败，记录原因并保留已产生的报告。完成后汇报本轮 run_id、选中用例数、各用例 passed/failed 与报告目录。所有 Python 脚本用项目 `.venv` 解释器。

### 手动触发与查看结果

- 对话说「执行待回归用例」，或直接跑上面的命令，立即跑一轮，与定时任务走同一条链路。
- 每轮报告落在 `reports/<runId>/`（Markdown + HTML + JSON），内含用例 ID、版本与时间，按这三个维度可查历史；截图在 `shots/<runId>/`。
- 定时任务无人值守，结果不主动推送：下次对话说「查看最近的回归报告」汇总，或直接看 `reports/` 目录。

### 一个容易踩的坑

用例里的 `regression.schedule` 是 5 段 cron 声明（供外部调度器或未来标准 CI 用，已做合法性校验），与 WorkBuddy 定时任务的 RRULE **不会自动同步**。用 WorkBuddy 定时回归时，以 automation 的周期设置为准；若两者要并存，需人工保持一致。

## 接入标准 CI（代码变动触发）

除 WorkBuddy 定时回归外，同一条执行链也能挂到 GitHub Actions：**push / PR 触发，跑已放行用例，报告归档，失败阻断合并**。模板在 `assets/ci/ui-regression.yml`，复制到被测仓库 `.github/workflows/` 即可用。

与定时回归的关系：两者跑**同一份用例、同一个 `run_regression.py`**，只是触发源不同（定时 vs 代码事件）。CI 只负责执行末端——生成/固化/放行仍必须在 WorkBuddy 里人工完成（两道门禁进不了无人值守的 CI），CI 无权改用例文件。

**两个必配的环境变量**（模板里已设好，按需改）：

| 变量 | 作用 | 默认 |
|---|---|---|
| `UIFLOW_TARGET_URL` | 覆盖用例的 `target.url` | 空（用用例原地址） |
| `UIFLOW_BROWSER_CHANNEL` | `msedge`（本机）/ `chromium`（CI runner） | `msedge` |
| `UIFLOW_FAIL_ON_FAILED` | 失败时非零退出码阻断合并；`false` 改仅通知 | `true` |

**两种模式**：

- **测线上**：`UIFLOW_TARGET_URL` 留空。push 只当触发信号，验证线上站点没坏——用例和 target 都不用动，最简单。
- **测本次改动**：在 workflow 的「启动被测服务」步骤起新代码服务，`UIFLOW_TARGET_URL` 填该地址（如 `http://127.0.0.1:8000/`）。uiflow 把覆盖后的地址传给浏览器，**不改用例文件**（fail-closed / 版本链保持不变），这才是真正验证"这次提交"。

关键实现：`scripts/ci_config.py` 的 `resolve_target_url()` 只决定"用哪个地址"、`browser_channel()` 校验 channel 合法性、`ci_exit_code()` 决定进程退出码——全是纯函数、有单测（`tests/test_ci_config.py`）。CI 的 target 覆盖通过 `run_regression.run(target_url_override=...)` 注入，已有测试证明用例文件不被改动。

## HTML 工作流控制台（查看 / 管理）

想要一个能打开的页面看流水线状态、用例、报告，不用手写提示词时，用本地控制台：

```bash
.venv/Scripts/python.exe scripts/console_server.py --port 8765
# 浏览器打开 http://127.0.0.1:8765/
```

- 页面在 `assets/console/index.html`，纯原生 JS、无 CDN；服务只绑 `127.0.0.1`，不暴露公网。
- **查看**：五阶段工作流状态（草稿/固化/报告/放行计数）、用例列表（版本/status/放行态）、报告列表（断言数、结果、详情弹窗）。
- **管理**：页面上的执行与放行按钮调用 `scripts/console_api.py`，内部复用 `release()` / `assert_can_execute()` 门禁——报告必须 passed、用例名与版本必须对得上、reviewer 必填，页面绕不过校验；放行有二次确认。
- **边界**：探索生成草稿依赖 Agent 用浏览器看页面，页面触发不了，只做查看；危险操作不改用例文件本身，放行状态仍由人工门禁独占。用完记得关停服务（Ctrl+C）。

## 目录结构

```
uiflow/
├── SKILL.md                   # 技能入口：触发语 + 五阶段流程
├── references/                # 规范文档（按需加载）
├── assets/console/index.html  # HTML 工作流控制台（查看/管理五阶段）
├── assets/ci/ui-regression.yml # GitHub Actions CI 模板（push/PR 触发）
├── scripts/                   # 确定性脚本（用例校验、报告渲染、初始化、控制台 API/服务）
├── cases/                     # 示例用例
├── tests/                     # 单元测试
├── requirements.txt           # Python 依赖
└── README.md
```

## 前置条件

- WorkBuddy 及其内置浏览器连接器。
- 登录态/插件场景需安装 WorkBuddy 浏览器扩展（外接模式）。
- 凭证放在本地 env，只在配置中引用路径与掩码变量名，不写入仓库。
- Python 3.10+（脚本与单测运行在虚拟环境中，见下）。

## 开发环境（虚拟环境）

所有 Python 脚本与单元测试都在项目虚拟环境中运行，不依赖系统 Python，避免污染全局依赖。

```bash
# 一次性创建虚拟环境（.venv/ 已在 .gitignore 中，不入库）
python -m venv .venv

# 激活（Windows PowerShell / Git Bash）
.venv\Scripts\activate        # PowerShell
source .venv/Scripts/activate # Git Bash

# 安装依赖
pip install -r requirements.txt

# 运行全部单测
python -m pytest -q
```

也可不激活、直接用虚拟环境解释器：`./.venv/Scripts/python.exe -m pytest -q`。
若 pip 拉取失败，检查本机代理设置（本开发环境代理端口为 7897）。

## 已知边界

- WorkBuddy 侧无 push/PR webhook；回归由定时任务 + 对话触发。若需代码事件触发，用 W13 的 GitHub Actions 模板（`assets/ci/ui-regression.yml`）。
- 回归依赖本机：需开机、WorkBuddy 运行、目标服务就绪。
- HTML 控制台只绑本机、不唤起 Agent：能查看状态并触发「执行/放行」（复用门禁），但**探索生成草稿**仍需对话让 Agent 用浏览器完成。

## 开发状态

项目按工作切片推进，当前完成 **W01–W10**（仓库骨架、规范、schema、探索生成、录制、两道门禁、执行、报告、定时回归），并补齐：阶段 1 探索线 `Explorer` 记录器（W04b）；**W12** WordPal 线上试点五阶段端到端跑通、13 条断言全绿、Playwright 真实 driver + 抗抖动回归入口；**W11** HTML 工作流控制台；**W13** 标准 CI 接入（GitHub Actions 模板 + 环境变量覆盖 target/channel + 失败退出码）。全量 **186 项单测**在虚拟环境中通过。路线见下方：

- P0：仓库骨架 → 用例生成 → 固化门禁 → 执行报告 → 审核门禁 → WordPal 试点 ✅
- P1：定时回归（WorkBuddy automation）✅ 已实现，按使用方本地按需创建；手动入口 `scripts/run_regression.py`
- P2：HTML 控制台 ✅（本地服务 + 单页查看/管理）；标准 CI 接入 ✅（W13）；归因深化仍在后续

## License

[MIT](LICENSE) © Nevquit
