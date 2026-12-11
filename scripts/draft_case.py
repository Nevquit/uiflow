"""探索生成草稿用例（W04）。

把 WorkBuddy 探索浏览器后记录的「步骤轨迹」组装成一份草稿用例 dict，
再做三件事：补默认可信度、标注待人工补全项、拦截明文凭证。
组装结果状态固定为 draft，不可直接执行；落盘由 write_draft 负责。

零额外依赖：仅用 Python 标准库（PyYAML 仅 write_draft 落盘时需要）。
"""

import copy
from pathlib import Path

from case_schema import is_write_step

# 明文凭证字段：出现在 variables 中即拒绝，只允许 *_env 引用
_PLAINTEXT_SECRET_KEYS = {"password", "passwd", "pwd", "secret", "token", "apikey", "api_key"}


def _normalize_expects(steps: list[dict]) -> tuple[list[dict], list[str]]:
    """深拷贝步骤并补全 expect 的默认 confidence。

    - 缺失 confidence -> 标 Unknown（探索无法确证，不可直接判通过）。
    - 已有 confidence 原样保留（含非法值，交由 schema 校验拒绝，不在组装期悄悄修正）。
    返回 (归一化步骤, 含 Unknown 预期的步骤 id 列表)。
    """
    normalized = copy.deepcopy(steps)
    pending: list[str] = []
    for step in normalized:
        if not isinstance(step, dict):
            continue
        expects = step.get("expect", [])
        if not isinstance(expects, list):
            continue
        has_unknown = False
        for exp in expects:
            if not isinstance(exp, dict):
                continue
            if "confidence" not in exp:
                exp["confidence"] = "Unknown"
            if exp["confidence"] == "Unknown":
                has_unknown = True
        if has_unknown and isinstance(step.get("id"), str):
            pending.append(step["id"])
    return normalized, pending


def _reject_plaintext_secrets(variables: dict) -> None:
    """variables 中不得出现明文凭证字段，只允许 <name>_env 形式的环境变量引用。"""
    for key in variables:
        if isinstance(key, str) and key.lower() in _PLAINTEXT_SECRET_KEYS:
            raise ValueError(
                f"variables 含明文凭证字段 '{key}'；请用 {key}_env 引用本地环境变量，凭证绝不入库"
            )


def build_draft_case(
    name: str,
    url: str,
    steps: list[dict],
    *,
    variables: dict | None = None,
    prerequisites: list | None = None,
    ports: list | None = None,
) -> dict:
    """从探索轨迹组装一份草稿用例。

    name/url 为目标信息与入口地址；steps 为探索记录的步骤轨迹。
    返回的 dict 状态固定 draft、regression 关闭、enabled_after_report 留空，
    必须经人工固化（门禁①）补全 unknown 后才能执行。
    """
    variables = copy.deepcopy(variables) if variables is not None else {}
    _reject_plaintext_secrets(variables)

    normalized_steps, pending = _normalize_expects(steps)
    # 写操作默认标未授权（fail-closed），须门禁①人工写入 authorized: true（P7）
    for step in normalized_steps:
        if isinstance(step, dict) and is_write_step(step):
            step.setdefault("authorized", False)

    return {
        "name": name,
        "status": "draft",
        "target": {
            "url": url,
            "ports": copy.deepcopy(ports) if ports is not None else [],
            "prerequisites": copy.deepcopy(prerequisites) if prerequisites is not None else [],
        },
        "variables": variables,
        "steps": normalized_steps,
        "pending_human": pending,
        "cleanup": {"close_tabs": True, "stop_ports_started_by_run": True},
        "regression": {
            "enabled": False,
            "schedule": "0 9 * * 1-5",
            "enabled_after_report": "",
        },
    }


def write_draft(case: dict, cases_dir, filename: str) -> Path:
    """把草稿用例写入 cases 目录，返回文件路径。目录不存在则创建。"""
    import yaml

    directory = Path(cases_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / filename
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(case, f, allow_unicode=True, sort_keys=False)
    return path


def is_executable(case: dict) -> bool:
    """是否可执行——与真正的执行门禁同源（P1 修复）。

    直接复用 review_gate.assert_can_execute()，只做布尔化包装，杜绝两套
    判定逻辑分叉：只有 status=solid、无 pending_human、且 schema 校验通过的
    用例才返回 True；空对象/损坏对象一律返回 False。
    """
    from review_gate import assert_can_execute

    try:
        assert_can_execute(case)
        return True
    except ValueError:
        return False
