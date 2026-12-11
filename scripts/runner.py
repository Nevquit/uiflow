"""WorkBuddy 执行流程（W07）。

读已固化用例，逐步驱动浏览器执行，每步写截图路径与断言明细，最后汇总运行结果。
浏览器操作通过注入的 driver 完成（WorkBuddy 真实执行时传入浏览器驱动，
单测传入 mock），本模块不启动真实浏览器或服务。

driver 需实现：
- perform(action, step)     执行一步动作
- check(expect) -> (bool, actual)   校验一条预期，返回结果与实际值
- screenshot(abs_path)      在给定绝对路径写截图
- close_tabs()              收尾关闭受控标签页

截图以相对路径 shots/<runId>/<stepId>.png 记录进结果，保证报告可随目录移动；
driver 始终收到绝对路径写盘——shots_root 给定时写到 <shots_root>/shots/<runId>/，
未给定时默认写到当前工作目录的同名相对结构下。
"""

from pathlib import Path

from review_gate import assert_can_execute


def _expected_of(expect: dict) -> dict:
    """断言期望值快照（去掉 confidence 标注，只留可比对内容）。"""
    snapshot = dict(expect)
    snapshot.pop("confidence", None)
    return snapshot


def execute_case(
    case: dict,
    driver,
    run_id: str,
    *,
    shots_root=None,
    started_ports: list | None = None,
) -> dict:
    """执行一份已固化用例，返回结构化运行结果。

    started_ports: 本次运行启动的本地端口，写入 cleanup.stopped_ports 供收尾关闭。
    """
    assert_can_execute(case)  # 门禁：草稿/未固化不得执行

    result = {
        "run_id": run_id,
        "case": {"name": case.get("name"), "version": case.get("version")},
        "status": "passed",
        "steps": [],
        "cleanup": {"closed_tabs": False, "stopped_ports": list(started_ports or [])},
    }

    try:
        for step in case.get("steps", []):
            step_id = step.get("id", "step")
            action = step.get("action")

            rel_shot = f"shots/{run_id}/{step_id}.png"
            # driver 契约：始终收绝对路径；未指定 shots_root 时默认当前工作目录（P5）
            shot_dir = (Path(shots_root) if shots_root is not None else Path.cwd()) / "shots" / run_id
            shot_dir.mkdir(parents=True, exist_ok=True)
            driver.screenshot(str(shot_dir / f"{step_id}.png"))

            # 先执行动作，再校验预期
            driver.perform(action, step)

            assertions = []
            for expect in step.get("expect", []):
                passed, actual = driver.check(expect)
                assertions.append({
                    "type": expect.get("type"),
                    "expected": _expected_of(expect),
                    "actual": actual,
                    "result": bool(passed),
                    "confidence": expect.get("confidence", "Unknown"),
                    "evidence": rel_shot,
                })
                if not passed:
                    result["status"] = "failed"

            result["steps"].append({
                "id": step_id,
                "action": action,
                "screenshot": rel_shot,
                "assertions": assertions,
            })
    finally:
        # 无论成功或异常，都必须关标签页（conventions §6）
        driver.close_tabs()
        result["cleanup"]["closed_tabs"] = True

    return result
