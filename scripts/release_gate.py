"""报告审核放行门禁（门禁②，W09）。

人工审核报告后：
- release()：确认运行结果可靠，写入 regression.enabled=true 与放行报告引用。
  只允许人工确认（reviewer 必填），且报告须 passed、归属用例名与版本均与用例一致。
- select_for_regression()：定时回归只挑已放行、版本匹配的用例，
  排除改动后未重审的（enabled=false 或报告版本过期）。
- is_released()：快速判断用例是否已放行。

与 W06 的 revise() 衔接：用例一改动，revise() 就清空放行标记，
本模块的筛选会自动把它挡在回归之外。零额外依赖。
"""

import copy

from case_schema import validate_case


def release(case: dict, *, report: dict, reviewer: str) -> dict:
    """门禁②：人工审核报告通过后放行用例进入回归。

    report: 运行结果 JSON（含 run_id/status/case.version）。
    reviewer: 人工审核者标识，必填——门禁②只能由人确认。
    返回新 dict（不改入参）：regression.enabled=true，
    enabled_after_report=run_id。
    """
    if not isinstance(case, dict):
        raise ValueError("case 必须是映射")
    if case.get("status") != "solid":
        raise ValueError("只有已固化用例（status=solid）可放行")
    if not reviewer or not str(reviewer).strip():
        raise ValueError("门禁②须人工确认：reviewer 不能为空")
    if not isinstance(report, dict):
        raise ValueError("report 必须是映射")
    if report.get("status") != "passed":
        raise ValueError("报告未通过（status!=passed），不得放行进入回归")
    report_case = report.get("case")
    if not isinstance(report_case, dict):
        raise ValueError("报告缺少 case 归属信息，不得放行")
    if report_case.get("name") != case.get("name"):
        raise ValueError("报告归属用例与待放行用例不符，不得放行")
    if report_case.get("version") != case.get("version"):
        raise ValueError("报告版本与用例版本不符，不得放行")

    result = copy.deepcopy(case)
    regression = result.setdefault("regression", {})
    if not isinstance(regression, dict):
        raise ValueError("regression 必须是映射")

    regression["enabled"] = True
    regression["enabled_after_report"] = report.get("run_id", "")

    errors = validate_case(result)
    if errors:
        raise ValueError("放行后用例结构不合规: " + "; ".join(errors))
    return result


def is_released(case: dict) -> bool:
    """是否已放行进入回归：regression.enabled 为真且绑定了报告。"""
    if not isinstance(case, dict):
        return False
    # fail-closed：草稿/篡改态即使残留 enabled 标记也不得放行
    if case.get("status") != "solid":
        return False
    regression = case.get("regression")
    if not isinstance(regression, dict):
        return False
    return bool(regression.get("enabled")) and bool(regression.get("enabled_after_report"))


def select_for_regression(cases: list[dict]) -> list[dict]:
    """挑选进入定时回归的用例：只选已放行、结构合规者。

    改动后 revise() 已把 enabled 置 False 并清空报告引用，这里自然排除。
    """
    selected = []
    for case in cases or []:
        if not is_released(case):
            continue
        if validate_case(case):
            continue
        selected.append(case)
    return selected
