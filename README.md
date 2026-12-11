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

## 目录结构

```
uiflow/
├── SKILL.md                   # 技能入口：触发语 + 五阶段流程
├── references/                # 规范文档（按需加载）
├── assets/                    # 模板与页面资源
├── scripts/                   # 确定性脚本（用例校验、报告渲染、初始化）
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

- 无 push/PR 事件触发；回归由 WorkBuddy 定时任务 + 对话触发。
- 回归依赖本机：需开机、WorkBuddy 运行、目标服务就绪。
- 页面本身不驱动浏览器、不唤起 Agent；交互形态是「登记/展示 → 对话触发 → 写回 → 刷新」。

## 开发状态

项目按工作切片推进，当前完成 **W01（仓库骨架）、W02（核心规范）、W03（用例模板 + schema 校验）、W04（探索生成）、W05（真实操作录制）、W06（固化门禁）、W07（执行流程）、W08（报告渲染）、W09（审核放行门禁）、W10（定时回归接入）**，并补齐阶段 1 探索线 `Explorer` 记录器（与录制线对称，缺 confidence 默认 Unknown）。全量 **135 项单测**在虚拟环境中通过。路线见下方：

- P0：仓库骨架 → 用例生成 → 固化门禁 → 执行报告 → 审核门禁 → WordPal 试点
- P1：定时回归（WorkBuddy automation）✅ 配置说明就绪；实际定时任务由使用者按上文自行创建
- P2：Page 控制台模板、录制增强、归因深化

## License

[MIT](LICENSE) © Nevquit
