"""安全门禁测试（修复 CODE-REVIEW.md 的 P7 / P8）。

- P7：写操作须在门禁①由人工标注 authorized，未授权的执行时被拒绝。
- P8：regression.schedule 须为合法的 5 段 cron。

先于实现编写：当前版本应为红灯。
"""

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import case_schema
import draft_case
import review_gate


# ---------- P7：写操作授权 ----------

def _case_with_step(action, **extra):
    step = {"id": "s1", "action": action,
            "expect": [{"type": "visible", "confidence": "Observed"}]}
    step.update(extra)
    draft = draft_case.build_draft_case("t", "http://x", [step])
    return review_gate.solidify(draft, resolutions={}, authorizations={})


def _handmade_solid_case(action, *, authorized=False, write=False):
    """直接构造已固化用例，绕过 solidify 以测试执行门禁自身的兜底校验。"""
    step = {"id": "s1", "action": action,
            "expect": [{"type": "visible", "confidence": "Observed"}],
            "authorized": authorized}
    if write:
        step["write"] = True
    return {
        "name": "t", "status": "solid", "version": 1, "pending_human": [],
        "target": {"url": "http://x", "ports": [], "prerequisites": []},
        "variables": {}, "steps": [step],
        "cleanup": {"close_tabs": True, "stop_ports_started_by_run": True},
        "regression": {"enabled": False, "schedule": "0 9 * * 1-5", "enabled_after_report": ""},
    }


def test_write_action_without_authorization_is_rejected():
    """即使绕过固化门禁，执行期也必须拒绝未授权的写操作。"""
    case = _handmade_solid_case("submit", authorized=False)
    with pytest.raises(ValueError, match="授权|写操作|authorized"):
        review_gate.assert_can_execute(case)


def test_write_action_with_authorization_passes():
    case = _case_with_step("submit", authorized=True)
    review_gate.assert_can_execute(case)  # 不抛错


@pytest.mark.parametrize("action", ["navigate", "click", "fill", "read", "scroll"])
def test_readonly_actions_need_no_authorization(action):
    case = _case_with_step(action)
    review_gate.assert_can_execute(case)


def test_click_marked_as_write_needs_authorization():
    """click 默认不算写，但人工标 write:true 后必须授权。"""
    case = _handmade_solid_case("click", authorized=False, write=True)
    with pytest.raises(ValueError, match="授权|写操作|authorized"):
        review_gate.assert_can_execute(case)


def test_draft_marks_write_actions_unauthorized_by_default():
    """草稿组装时写操作默认标 authorized=false，fail-closed。"""
    draft = draft_case.build_draft_case(
        "t", "http://x",
        [{"id": "s1", "action": "submit",
          "expect": [{"type": "visible", "confidence": "Observed"}]}],
    )
    assert draft["steps"][0]["authorized"] is False


def test_solidify_writes_authorizations():
    """门禁①固化时把人工授权写入对应写步骤。"""
    draft = draft_case.build_draft_case(
        "t", "http://x",
        [{"id": "s1", "action": "submit",
          "expect": [{"type": "visible", "confidence": "Observed"}]}],
    )
    solid = review_gate.solidify(draft, resolutions={}, authorizations={"s1": True})
    assert solid["steps"][0]["authorized"] is True
    review_gate.assert_can_execute(solid)


def test_solidify_rejects_unauthorized_write_step():
    """固化时写操作未授权应当场拒绝，而非留到执行期。"""
    draft = draft_case.build_draft_case(
        "t", "http://x",
        [{"id": "s1", "action": "delete",
          "expect": [{"type": "visible", "confidence": "Observed"}]}],
    )
    with pytest.raises(ValueError, match="授权|写操作|authorized"):
        review_gate.solidify(draft, resolutions={}, authorizations={})


def test_revise_clears_write_authorization():
    """改动后写操作授权失效，须重新走门禁①（fail-closed）。"""
    case = _case_with_step("submit", authorized=True)
    revised = review_gate.revise(case, changes={"name": "t2"})
    assert revised["steps"][0].get("authorized", False) is False, "改动后授权应被清空"
    assert draft_case.is_executable(revised) is False, "清空授权后不可执行"


# ---------- P8：cron 校验 ----------

def _case_with_schedule(schedule):
    return {
        "name": "t", "target": {"url": "http://x"},
        "steps": [{"id": "a", "action": "navigate",
                   "expect": [{"type": "visible", "confidence": "Observed"}]}],
        "regression": {"enabled": False, "schedule": schedule},
    }


@pytest.mark.parametrize("valid", ["0 9 * * 1-5", "*/5 * * * *", "0 0 1 * *", "15,45 8-10 * * 0,6"])
def test_valid_cron_passes(valid):
    assert case_schema.validate_case(_case_with_schedule(valid)) == []


@pytest.mark.parametrize("invalid", ["不合法的cron", "0 9 * *", "0 9 * * * *", "61 9 * * *", "* * * * MON-FRI extra"])
def test_invalid_cron_is_rejected(invalid):
    errors = case_schema.validate_case(_case_with_schedule(invalid))
    assert any("schedule" in e for e in errors), f"非法 cron 应被拒绝: {invalid}"


def test_missing_schedule_still_allowed():
    """schedule 非必填，缺失不报错（保持宽松，定时配置时才用）。"""
    case = _case_with_schedule("0 9 * * 1-5")
    del case["regression"]["schedule"]
    assert case_schema.validate_case(case) == []
