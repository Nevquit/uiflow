"""用例 schema 校验（W03）。

零额外依赖：仅用 Python 标准库。返回错误字符串列表，空列表表示合规。
供 WorkBuddy 在固化（门禁①）与执行前校验用例结构。成品用例每条 expect
必须显式带 confidence（草稿由 draft_case 组装时补 Unknown，成品不再兜底）。
"""

VALID_CONFIDENCE = {"Observed", "Rule Based", "Unknown"}

# 明确会产生副作用的 action（持久化/发送/删除）。click 默认不算写操作——
# 模板里 click 常用于登录提交，不应误伤；确属写操作时由人工标 write: true。
WRITE_ACTIONS = frozenset({
    "submit", "create", "delete", "update", "upload", "send",
    "pay", "publish", "remove", "post",
})


def is_write_step(step: dict) -> bool:
    """是否为写操作步骤：危险 action 名单，或人工显式标 write: true。"""
    if not isinstance(step, dict):
        return False
    return step.get("write") is True or step.get("action") in WRITE_ACTIONS


def _valid_cron(expr: str) -> bool:
    """宽松但有效的 5 段 cron 校验：段数正确、各段数字在合理范围。"""
    parts = expr.split()
    if len(parts) != 5:
        return False
    bounds = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]
    for value, (low, high) in zip(parts, bounds):
        for atom in value.split(","):
            if "/" in atom:
                atom, _, step = atom.partition("/")
                if not step.isdigit() or int(step) == 0:
                    return False
            if atom == "*":
                continue
            if atom.isdigit():
                if not low <= int(atom) <= high:
                    return False
                continue
            if "-" in atom:
                lo_s, _, hi_s = atom.partition("-")
                if lo_s.isdigit() and hi_s.isdigit():
                    if low <= int(lo_s) <= int(hi_s) <= high:
                        continue
            return False
    return True


def validate_case(data: dict) -> list[str]:
    """校验用例字典，返回错误列表；无错误返回空列表。"""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["case: 顶层必须是映射"]

    # 1. 必填字段
    for field in ("name", "target", "steps"):
        if field not in data:
            errors.append(f"缺少必填字段: {field}")

    target = data.get("target")
    if isinstance(target, dict):
        if "url" not in target:
            errors.append("target: 缺少 url")
    elif "target" in data:
        errors.append("target: 必须是映射")

    # 2. 步骤结构
    steps = data.get("steps")
    if "steps" in data:
        if not isinstance(steps, list) or len(steps) == 0:
            errors.append("steps: 必须是非空列表")
        else:
            seen_ids: set[str] = set()
            for idx, step in enumerate(steps):
                label = f"steps[{idx}]"
                if not isinstance(step, dict):
                    errors.append(f"{label}: 必须是映射")
                    continue
                for field in ("id", "action", "expect"):
                    if field not in step:
                        errors.append(f"{label}: 缺少 {field}")
                sid = step.get("id")
                if isinstance(sid, str):
                    if sid in seen_ids:
                        errors.append(f"{label}: id 重复 ({sid})")
                    seen_ids.add(sid)
                expect = step.get("expect")
                if isinstance(expect, list):
                    for eidx, exp in enumerate(expect):
                        if not isinstance(exp, dict):
                            errors.append(f"{label}.expect[{eidx}]: 必须是映射")
                            continue
                        # 成品用例必须显式标注可信度；草稿由 draft_case 组装时补 Unknown（P3）
                        if "confidence" not in exp:
                            errors.append(f"{label}.expect[{eidx}]: 缺少 confidence")
                            continue
                        conf = exp["confidence"]
                        if conf not in VALID_CONFIDENCE:
                            errors.append(
                                f"{label}.expect[{eidx}]: confidence 非法 ({conf})"
                            )

    # 3. regression 字段类型
    regression = data.get("regression")
    if "regression" in data:
        if not isinstance(regression, dict):
            errors.append("regression: 必须是映射")
        else:
            if "enabled" in regression and not isinstance(regression["enabled"], bool):
                errors.append("regression.enabled: 必须是布尔值")
            if "schedule" in regression:
                schedule = regression["schedule"]
                if not isinstance(schedule, str):
                    errors.append("regression.schedule: 必须是字符串")
                elif not _valid_cron(schedule):
                    errors.append(f"regression.schedule: 非法 cron（须 5 段）({schedule})")

    return errors
