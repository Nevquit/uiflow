"""跨模块契约一致性测试（修复 CODE-REVIEW.md 的 P1 / P2）。

- P2：revise 后重新固化的版本号必须连续，不得倒退到 v1。
- P1：draft_case.is_executable() 与 review_gate.assert_can_execute()
  必须对同一用例给出一致结论——快速判断不得比真正的执行门禁更宽松。

先于实现编写：当前版本应为红灯。
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import draft_case
import review_gate


def _make_case():
    """一份最小可固化用例（两个 expect 均为 Observed）。"""
    return draft_case.build_draft_case(
        "登录流程",
        "http://localhost:8000",
        [
            {
                "id": "open",
                "action": "navigate",
                "to": "{{target.url}}",
                "expect": [
                    {
                        "type": "visible",
                        "confidence": "Observed",
                        "target": {"role": "heading", "name": "标题"},
                    }
                ],
            },
            {
                "id": "submit",
                "action": "click",
                "target": {"role": "button", "name": "登录"},
                "expect": [
                    {
                        "type": "visible",
                        "confidence": "Observed",
                        "target": {"role": "heading", "name": "列表"},
                    }
                ],
            },
        ],
    )


def _can_execute(case):
    """以真正的执行门禁为准，返回布尔。"""
    try:
        review_gate.assert_can_execute(case)
        return True
    except ValueError:
        return False


# ---------- P1：两个执行判定同源 ----------

@pytest.mark.parametrize(
    "case",
    [
        {},
        {"steps": []},
        None,
        "not-a-dict",
        {"status": "draft", "steps": []},
    ],
)
def test_non_solid_objects_are_not_executable_by_both(case):
    assert draft_case.is_executable(case) is False, "非 solid 对象不得被快速判断为可执行"
    assert _can_execute(case) is False, "非 solid 对象不得被执行门禁放行"


def test_solid_with_pending_is_not_executable_by_both():
    case = _make_case()
    case["status"] = "solid"
    case["version"] = 1
    case["pending_human"] = ["submit"]
    assert draft_case.is_executable(case) is False
    assert _can_execute(case) is False


def test_valid_solid_case_is_executable_by_both():
    solid = review_gate.solidify(_make_case(), resolutions={})
    assert draft_case.is_executable(solid) is True
    assert _can_execute(solid) is True


@pytest.mark.parametrize(
    "case",
    [
        {},
        {"steps": []},
        {"status": "solid", "pending_human": ["x"]},
        {"status": "draft"},
    ],
)
def test_is_executable_matches_assert_gate(case):
    """核心契约：快速判断与执行门禁结论必须完全一致。"""
    assert draft_case.is_executable(case) == _can_execute(case)


# ---------- P2：固化版本号连续 ----------

def test_first_solidify_sets_v1():
    solid = review_gate.solidify(_make_case(), resolutions={})
    assert solid["version"] == 1, "首次固化版本为 v1"


def test_revise_then_solidify_keeps_version_sequence():
    s1 = review_gate.solidify(_make_case(), resolutions={})
    assert s1["version"] == 1

    r1 = review_gate.revise(s1, changes={"name": "登录流程（改）"})
    assert r1["version"] == 2
    assert r1["status"] == "draft"

    s2 = review_gate.solidify(r1, resolutions={})
    assert s2["version"] == 2, "revise 后重新固化不得倒退到 v1"

    r2 = review_gate.revise(s2, changes={"name": "登录流程（再改）"})
    assert r2["version"] == 3
    s3 = review_gate.solidify(r2, resolutions={})
    assert s3["version"] == 3, "版本链须连续递增"


def test_revise_cancels_release_then_resolidify_keeps_version():
    """版本连续的同时，门禁②放行标记仍被 revise 清空且不会自动恢复。"""
    s1 = review_gate.solidify(_make_case(), resolutions={})
    s1["regression"]["enabled"] = True
    s1["regression"]["enabled_after_report"] = "RUN-1"

    r1 = review_gate.revise(s1, changes={"name": "登录流程（改）"})
    assert r1["regression"]["enabled"] is False
    assert r1["regression"]["enabled_after_report"] == ""

    s2 = review_gate.solidify(r1, resolutions={})
    assert s2["version"] == 2
    assert s2["regression"]["enabled"] is False, "重新固化不得自动恢复回归放行"
    assert s2["regression"]["enabled_after_report"] == ""
