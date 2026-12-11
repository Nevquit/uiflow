"""W09: 报告审核放行门禁（门禁②）测试。

先于实现编写（单测先行）。覆盖：审核通过才写 regression.enabled、
未审核不进回归、改动自动取消放行、放行绑定报告与版本。不启动浏览器。
"""

import copy
import sys

import pytest

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import draft_case  # noqa: E402
import review_gate  # noqa: E402
from case_schema import validate_case  # noqa: E402


@pytest.fixture
def gate():
    import release_gate

    return release_gate


def _solid_case():
    """已固化 v1、未放行的用例。"""
    draft = draft_case.build_draft_case(
        "登录流程",
        "http://x",
        [
            {
                "id": "a",
                "action": "navigate",
                "expect": [{"type": "visible", "confidence": "Observed", "target": {"role": "heading", "name": "标题"}}],
            }
        ],
    )
    return review_gate.solidify(draft, resolutions={})


def _passed_report(run_id="RUN-001"):
    return {"run_id": run_id, "status": "passed", "case": {"name": "登录流程", "version": 1}}


# --- 放行写入 ---

def test_release_sets_enabled_after_review(gate):
    released = gate.release(_solid_case(), report=_passed_report(), reviewer="human")
    assert released["regression"]["enabled"] is True, "审核通过写放行标记"
    assert released["regression"]["enabled_after_report"] == "RUN-001", "绑定放行报告 ID"


def test_release_rejects_draft(gate):
    draft = draft_case.build_draft_case(
        "t", "http://x",
        [{"id": "a", "action": "navigate", "expect": [{"type": "visible"}]}],
    )
    with pytest.raises(ValueError, match="固化|draft"):
        gate.release(draft, report=_passed_report(), reviewer="human")


def test_release_rejects_failed_report(gate):
    with pytest.raises(ValueError, match="失败|passed|通过"):
        gate.release(
            _solid_case(),
            report={"run_id": "RUN-X", "status": "failed", "case": {"name": "登录流程", "version": 1}},
            reviewer="human",
        )


def test_release_requires_reviewer(gate):
    """门禁②只能由人工确认，缺 reviewer 应拒绝。"""
    with pytest.raises(ValueError, match="reviewer|人工|审核"):
        gate.release(_solid_case(), report=_passed_report(), reviewer="")


def test_release_does_not_mutate_input(gate):
    case = _solid_case()
    before = copy.deepcopy(case)
    gate.release(case, report=_passed_report(), reviewer="human")
    assert case == before, "放行返回新对象，不修改入参"


def test_released_case_still_valid(gate):
    released = gate.release(_solid_case(), report=_passed_report(), reviewer="human")
    assert validate_case(released) == [], "放行后用例仍须合规"


def test_release_does_not_bump_version(gate):
    released = gate.release(_solid_case(), report=_passed_report(), reviewer="human")
    assert released["version"] == 1, "放行不改变用例版本"


# --- 回归筛选（未放行不进回归）---

def test_only_released_cases_enter_regression(gate):
    released = gate.release(_solid_case(), report=_passed_report(), reviewer="human")
    unreleased = _solid_case()
    selected = gate.select_for_regression([released, unreleased])
    assert len(selected) == 1 and selected[0]["regression"]["enabled"] is True, (
        "只有放行用例进入回归"
    )


def test_release_rejects_stale_version_report(gate):
    """报告版本与用例版本不符时，应在放行门禁当场拒绝（fail-closed）。"""
    case = _solid_case()
    stale = {"run_id": "RUN-OLD", "status": "passed", "case": {"name": "登录流程", "version": 0}}
    with pytest.raises(ValueError, match="版本"):
        gate.release(case, report=stale, reviewer="human")


# --- 改动自动取消放行 ---

def test_revision_cancels_release(gate):
    released = gate.release(_solid_case(), report=_passed_report(), reviewer="human")
    revised = review_gate.revise(released, changes={"name": "登录流程（改）"})
    assert revised["regression"]["enabled"] is False, "改动后取消放行"
    assert revised["regression"]["enabled_after_report"] == "", "改动后清空报告引用"
    assert gate.select_for_regression([revised]) == [], "改动后不进回归"


def test_is_released(gate):
    case = _solid_case()
    assert gate.is_released(case) is False
    assert gate.is_released(gate.release(case, report=_passed_report(), reviewer="human")) is True


def test_draft_with_enabled_flag_is_not_released(gate):
    """畸形用例（status=draft 但 enabled=true）不得算放行、不得进回归（fail-closed）。"""
    released = gate.release(_solid_case(), report=_passed_report(), reviewer="human")
    malformed = copy.deepcopy(released)
    malformed["status"] = "draft"  # 模拟被外部误改/手工篡改
    assert gate.is_released(malformed) is False
    assert gate.select_for_regression([malformed]) == []


def test_release_rejects_report_of_another_case(gate):
    """门禁②不得用 A 用例的通过报告放行 B 用例。"""
    other = {
        "run_id": "RUN-OTHER",
        "status": "passed",
        "case": {"name": "完全不同的用例", "version": 1},
    }
    with pytest.raises(ValueError, match="用例|归属|不符"):
        gate.release(_solid_case(), report=other, reviewer="human")


def test_release_rejects_report_without_case_identity(gate):
    """报告缺少 case 归属信息时 fail-closed 拒绝。"""
    report = {"run_id": "RUN-X", "status": "passed"}
    with pytest.raises(ValueError, match="case|归属"):
        gate.release(_solid_case(), report=report, reviewer="human")
