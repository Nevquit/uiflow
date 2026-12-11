# uiflow P0 代码审查报告

审查范围：`scripts/` 下 6 个脚本（W03/W04/W06/W07/W08/W09）+ 跨模块状态契约。
审查日期：2026-12-11。方式：通读 + 运行时验证（只读，未改代码）。
结论：**5 个真实缺陷（P1–P5）+ 2 个规范缺口（P7/P8）**，均已用运行时脚本复现。
修复进度：**P1–P5、P7、P8 全部已修复**（见下方「修复记录」）。审查发现的 7 处问题已全部闭环。

---

## 严重度总览

| 编号 | 问题 | 严重度 | 影响 |
|---|---|---|---|
| P2 | revise 后重新固化版本号倒退到 v1 | 高 | 报告与用例版本绑定失效，破坏门禁②的版本校验与历史追溯 |
| P1 | `is_executable()` 与 `assert_can_execute()` 判定不一致 | 高 | 空的/无状态对象被误判为可执行，两处门禁结论分叉 |
| P5 | runner 截图路径随 `shots_root` 有无而变（绝对/相对） | 中 | driver 契约不稳定，真实浏览器可能写到非预期路径 |
| P4 | release 不校验报告归属的用例名 | 中 | 可用 A 用例的通过报告放行 B 用例 |
| P3 | schema 不校验 expect 缺失 confidence | 中 | 手写用例缺 confidence 也能过门禁被执行 |
| P8 | schedule 字段只验类型不验 cron 合法性 | 低 | 非法 cron 配置进入定时回归 |
| P7 | 写操作授权标记未被强制校验 | 低 | 与 safety.md「写步骤须授权」冲突（当前阶段写操作靠人工把关，影响有限） |

---

## P2 · revise 后重新固化版本号倒退（高）

**复现**：`solidify(v1)` → `revise()` 得 v2/draft → 再 `solidify()` → 版本变回 **v1**。

**根因**：`review_gate.solidify()` 无条件 `result["version"] = 1`，无视用例可能已是 revise 回来的高版本草稿。

**后果**：用例改动后历史版本链断裂。门禁② `release()` 校验「报告版本 == 用例版本」时，改后重新固化的用例会被错误地允许用新报告放行，且报告历史按版本追溯会错乱。

**建议**：`solidify()` 保留已有 `version`（若为正整数且 status=draft 由 revise 而来则沿用），仅首次固化（无 version 字段）才置 1。配套测试：revise→solidify 版本号应连续递增。

---

## P1 · 两个执行判定函数结论分叉（高）

**复现**：
- `draft_case.is_executable({})` → `True`
- `review_gate.assert_can_execute({})` → 拒绝

**根因**：`is_executable()` 只排除 `status=="draft"` 与有 `pending_human`，对**无 status 字段**的对象放行；`assert_can_execute()` 要求 `status=="solid"`。SKILL.md 阶段 2 却写「两者一致」。

**后果**：若上层用 `is_executable()` 做快速判断，空对象/损坏用例会被误判可执行，与真正的执行门禁结论相反。

**建议**：`is_executable()` 改为与 `assert_can_execute()` 同源——只认 `status=="solid"` 且无 pending、且 validate_case 无错。最好让 `is_executable()` 内部直接 try `assert_can_execute()` 返回布尔，杜绝两套逻辑。配套测试：对 `{}`、`{steps:[]}`、solid+pending 三种输入断言一致。

---

## P5 · 截图路径契约随参数变化（中）

**复现**：`execute_case(case, driver, run_id)` 不带 `shots_root` 时，driver 收到相对路径 `shots/RUN-1/a.png`。

**根因**：`runner.execute_case()` 里，`shots_root is None` 分支把相对路径直接传给 `driver.screenshot()`；给定时才传绝对路径。而模块 docstring 明确写「driver 需实现 screenshot(abs_path) 在给定绝对路径写截图」。

**后果**：真实浏览器驱动按契约收绝对路径，不带 shots_root 时会写到错误工作目录，甚至找不到文件。

**建议**：统一 driver 契约——始终传绝对路径（默认 `shots_root` 取当前工作目录 `Path.cwd()`）；结果里始终记相对路径。配套测试补充「不带 shots_root 时 driver 也收到绝对路径」。

---

## P4 · release 不校验报告归属用例（中）

**复现**：用 `case={name:"完全不同的用例",version:1,status:"passed"}` 的报告，可成功放行「登录流程」用例。

**根因**：`release_gate.release()` 只校验 `report.case.version == case.version`，不校验 `report.case.name`。

**后果**：拿 A 用例的通过报告放行 B 用例，门禁②的「确认这份报告对应这个用例」形同虚设。

**建议**：增加 `report.case.name == case.name` 校验（若报告含 name 字段）。配套测试：name 不符应拒绝。

---

## P3 · schema 不校验 expect 缺失 confidence（中）

**复现**：`validate_case({"steps":[{"expect":[{"type":"visible"}]}]})` 返回 `[]`。

**根因**：`case_schema.validate_case()` 只在 `confidence in exp` 时才校验合法性，缺失直接跳过。

**后果**：手写/导入的用例若 expect 缺 confidence，能通过 schema 与执行门禁；`runner` 渲染时兜底填 `Unknown`，而 Unknown 本应不可判通过——等于绕过可信度标注约束。

**建议**：expect 缺 confidence 直接报错（与 draft_case 的默认补 Unknown 区分：草稿由组装器补，成品用例必须有）。配套测试。

---

## P8 · schedule 字段只验类型不验 cron（低）

**复现**：`schedule="不合法的cron"` 通过校验。

**后果**：非法 cron 进入定时回归配置，automation 阶段（W10）才暴露，排查成本高。

**建议**：W10 接入时补一个宽松的 cron 段数校验（5 段）即可，当前非阻塞。

---

## P7 · 写操作授权标记未被强制（低）

**复现**：`action=submit` 的步骤无 `authorized` 字段，仍能通过 `assert_can_execute()`。

**说明**：`safety.md` 要求「写操作须在门禁①标注已授权，未标注的执行时被拒绝」，但用例结构里没有授权字段，代码也未校验。

**后果**：当前阶段写操作靠人工把关（WorkBuddy 执行时现场询问），代码层未兜底。属规范与实现的落差，非紧急。

**建议**：W10 前评估：给写类 action（submit/click+持久化/create/delete）加 `authorized: bool` 字段并在执行门禁校验；或明确写「写操作授权由执行期人工确认」并同步 safety.md，消除文档与实现的不一致。

---

## 已核实无问题的点

- **空步骤**：`draft_case.build_draft_case(...,[])` 会被 `validate_case` 拒绝，无法固化执行。✅
- **`is_executable` 对 solid+pending**：返回 False，符合预期。✅
- **模块导入**：所有脚本通过 `sys.path.insert(scripts)` 单测可正常 import；直接用 `python scripts/x.py` 会失败（相对导入），但设计上由 WorkBuddy 注入调用，非问题。✅
- **不改入参**：solidify/revise/release 均深拷贝返回，验证了不修改原对象。✅
- **凭证脱敏**：render_report 对明文与变量引用都掩码，HTML 转义到位。✅

---

## 修复记录

- **2026-12-11 · P2 + P1（第一批，高危）**：
  - P2：`solidify()` 不再无条件写 `version=1`，改为沿用用例已有的合法正整数版本；首次固化（无 version）仍置 v1。运行时复核版本链 `1→2→2→3→3→4→4`，连续不倒退。
  - P1：`is_executable()` 改为直接复用 `assert_can_execute()` 并布尔化，杜绝两套判定逻辑分叉。运行时复核 `{}`、`{steps:[]}` 两函数结论一致。
  - 新增 `tests/test_gate_consistency.py`（14 项），全量回归 82 passed（原 68 + 新增 14）。
- **2026-12-11 · P4 + P3 + P5（第二批，中危）**：
  - P4：`release()` 先校验报告含 `case` 归属信息，再校验用例名与版本均相符，缺归属或不符即 fail-closed 拒绝。
  - P3：`validate_case()` 强制成品用例每个 expect 显式带 confidence（草稿仍由 `draft_case` 补 `Unknown`），并拒绝非映射的 expect 元素。
  - P5：`runner.execute_case()` 统一 driver 契约——截图路径始终为绝对路径，未传 `shots_root` 时默认当前工作目录；结果里仍记相对路径供报告使用。
  - 验证：追加 4 条测试（release×2、schema×1、runner×1），全量 86 passed；运行时复核三条问题均反转。
- **2026-12-11 · P7 + P8（第三批，低危，已闭环）**：
  - P7：引入写操作判定 `is_write_step()`（危险 action 名单 + 可显式 `write: true`），草稿默认 `authorized: false`；`solidify(authorizations=...)` 写入人工授权、未授权当场拒绝固化，`assert_can_execute()` 执行期再兜底校验，`revise()` 改动后清空授权。原「click 算不算写」的歧义按 safety.md 处理：click 默认不算（登录提交常用 click），确属写操作由人工标 `write: true`，避免误伤模板与既有用例。
  - P8：`validate_case()` 补 5 段 cron 校验（段数、各段数字范围、步长），非法 cron 当场拒绝。
  - 模板与 SKILL.md 阶段 2 同步补写操作授权字段与流程；新增 `tests/test_safety_gate.py`（22 项），全量 108 passed；运行时复核授权链与 cron 校验均生效。

## 建议修复顺序

1. **P2 + P1**（高，破坏门禁与版本语义）——一个切片修完，补对应测试。
2. **P4 + P3 + P5**（中，安全与契约）——一个切片修完，补测试。
3. **P7 + P8**（低）——可并入 W10 定时回归时一起处理。

审查期间**未修改任何代码**，全部改动待你确认后再动手。
