"""Review 固化门禁（门禁①，W06）。

人工审核草稿时：
- solidify()：把人工补全的预期与写操作授权写入草稿，全部 Unknown 消除、
  所有写操作获授权后才固化；任一预期仍为 Unknown 或写操作未授权则拒绝。
- assert_can_execute()：执行前的门禁校验，草稿/未固化用例直接拒绝。
- revise()：对已固化用例的改动生成新版本（version+1），状态回退草稿、
  取消门禁②放行标记，须重新走门禁①（及后续门禁②）。

两处门禁的标记只能由人工确认流程写入，本模块提供的是「校验与结构变更」，
不替代人工判断。零额外依赖。
"""

import copy

from case_schema import is_write_step, validate_case

VALID_CONFIDENCE = {"Observed", "Rule Based", "Unknown"}


def _pending_from_steps(steps: list) -> list[str]:
    """重新扫描步骤，返回仍含 Unknown（或缺 confidence）预期的步骤 id。"""
    pending: list[str] = []
    for step in steps:
        if not isinstance(step, dict):
            continue
        expects = step.get("expect", [])
        if not isinstance(expects, list):
            continue
        unknown = False
        for exp in expects:
            if not isinstance(exp, dict) or exp.get("confidence", "Unknown") == "Unknown":
                unknown = True
                break
        if unknown and isinstance(step.get("id"), str):
            pending.append(step["id"])
    return pending


def solidify(
    case: dict,
    *,
    resolutions: dict | None = None,
    authorizations: dict | None = None,
) -> dict:
    """人工补全预期后固化草稿为 v1。

    resolutions: {step_id: [expect, ...]}，人工为 Unknown 步骤补全后的预期列表。
    authorizations: {step_id: bool}，人工对写操作步骤的授权确认。
    任一 expect 仍缺 confidence 或为 Unknown -> 拒绝固化。
    任一写操作步骤未获授权 -> 拒绝固化（fail-closed，P7）。
    返回新 dict（不改入参）：status=solid, pending_human=[]。
    version：首次固化为 v1；revise 回来的草稿沿用其已有正整数版本，
    保证「固化→改动→再固化」的版本链连续（不倒退）。
    """
    if not isinstance(case, dict):
        raise ValueError("case 必须是映射")
    if case.get("status") != "draft":
        raise ValueError("只有草稿（status=draft）可固化")

    resolutions = resolutions or {}
    authorizations = authorizations or {}
    result = copy.deepcopy(case)
    steps = result.get("steps", [])

    # 把人工补全写入对应步骤
    for step in steps:
        if isinstance(step, dict) and step.get("id") in resolutions:
            step["expect"] = copy.deepcopy(resolutions[step["id"]])

    remaining = _pending_from_steps(steps)
    if remaining:
        raise ValueError(f"以下步骤预期仍为 Unknown，须人工补全后才能固化: {remaining}")

    # 写操作授权：把人工确认写入步骤；未授权的写步骤当场拒绝固化（P7）
    for step in steps:
        if isinstance(step, dict) and is_write_step(step):
            sid = step.get("id")
            if sid in authorizations:
                step["authorized"] = bool(authorizations[sid])
            if not step.get("authorized"):
                raise ValueError(
                    f"写操作步骤 '{sid}' 未获人工授权，不得固化；"
                    "请在门禁①通过 authorizations 明确授权"
                )

    result["status"] = "solid"
    # 首次固化为 v1；revise 回来的草稿若已带合法正整数版本则沿用，避免版本倒退（P2）
    incoming_version = case.get("version")
    result["version"] = (
        incoming_version
        if isinstance(incoming_version, int)
        and not isinstance(incoming_version, bool)
        and incoming_version >= 1
        else 1
    )
    result["pending_human"] = []

    errors = validate_case(result)
    if errors:
        raise ValueError("固化后用例结构不合规: " + "; ".join(errors))
    return result


def assert_can_execute(case: dict) -> None:
    """执行门禁：草稿或未固化用例不得执行，否则抛 ValueError。"""
    if not isinstance(case, dict):
        raise ValueError("case 必须是映射")
    if case.get("status") != "solid":
        raise ValueError("草稿/未固化用例不可执行，须先经门禁①人工固化（status=solid）")
    if case.get("pending_human"):
        raise ValueError("仍有待人工补全的预期，不可执行")
    # 写操作须有人工授权标记（P7）；fail-closed
    for step in case.get("steps", []):
        if is_write_step(step) and not step.get("authorized"):
            raise ValueError(
                f"写操作步骤 '{step.get('id')}' 未经人工授权，不可执行"
            )
    errors = validate_case(case)
    if errors:
        raise ValueError("用例结构不合规，不可执行: " + "; ".join(errors))


def revise(case: dict, *, changes: dict) -> dict:
    """对已固化用例生成新版本。

    改动后：version+1、status 回退 draft、取消门禁②放行
    （regression.enabled=False、enabled_after_report 清空）、
    重新扫描 pending_human。返回新 dict，不修改入参。
    """
    if not isinstance(case, dict):
        raise ValueError("case 必须是映射")
    if case.get("status") != "solid":
        raise ValueError("只有已固化用例可改动；草稿请直接编辑后再固化")

    changes = changes or {}
    result = copy.deepcopy(case)
    for key, value in changes.items():
        result[key] = copy.deepcopy(value)

    old_version = case.get("version", 1)
    result["version"] = old_version + 1 if isinstance(old_version, int) else 1
    result["status"] = "draft"
    result["pending_human"] = _pending_from_steps(result.get("steps", []))
    # 改动后写操作授权失效，须重新走门禁①（P7）
    for step in result.get("steps", []):
        if isinstance(step, dict) and is_write_step(step):
            step["authorized"] = False

    regression = result.get("regression")
    if isinstance(regression, dict):
        regression["enabled"] = False
        regression["enabled_after_report"] = ""

    return result
