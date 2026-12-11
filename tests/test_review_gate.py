"""W06: Review 固化门禁（门禁①）测试。

先于实现编写（单测先行）。覆盖：Unknown 预期必须人工补全、未固化不可执行、
固化生成 v1、改动生成新版本并取消放行（门禁②）。不启动浏览器。
"""

import copy
import sys

import pytest

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import draft_case  # noqa: E402


@pytest.fixture
def gate():
    import review_gate

    return review_gate


@pytest.fixture
def validator():
    from case_schema import validate_case

    return validate_case


def _draft():
    """一份含 1 个 Unknown 预期的草稿，pending_human=['b']。"""
    return draft_case.build_draft_case(
        "登录流程",
        "http://x",
        [
            {
                "id": "a",
                "action": "navigate",
                "expect": [
                    {"type": "visible", "confidence": "Observed", "target": {"role": "heading", "name": "标题"}}
                ],
            },
            {
                "id": "b",
                "action": "click",
                "expect": [{"type": "visible", "target": {"role": "heading", "name": "教材列表"}}],
            },
        ],
    )


def _all_resolutions():
    return {
        "b": [
            {
                "type": "visible",
                "target": {"role": "heading", "name": "教材列表"},
                "confidence": "Rule Based",
            }
        ]
    }


def _solid_released(gate):
    """已固化 v1 且已被门禁②放行的用例。"""
    case = gate.solidify(_draft(), resolutions=_all_resolutions())
    case["regression"]["enabled"] = True
    case["regression"]["enabled_after_report"] = "RUN-001"
    return case


# --- 固化：Unknown 必须补全 ---

def test_solidify_rejects_unfilled_unknown(gate):
    with pytest.raises(ValueError, match="Unknown|补全|pending"):
        gate.solidify(_draft(), resolutions={})


def test_solidify_with_human_resolutions(gate, validator):
    resolved = gate.solidify(_draft(), resolutions=_all_resolutions())
    assert validator(resolved) == [], "固化后仍须通过 schema"
    assert resolved["status"] == "solid"
    assert resolved["pending_human"] == [], "补全后待办清空"
    assert resolved["steps"][1]["expect"][0]["confidence"] == "Rule Based", "人工补全应写入预期"


def test_solidify_assigns_version_one(gate):
    resolved = gate.solidify(_draft(), resolutions=_all_resolutions())
    assert resolved["version"] == 1, "首次固化版本为 v1"


def test_solidify_does_not_mutate_input(gate):
    case = _draft()
    before = copy.deepcopy(case)
    gate.solidify(case, resolutions=_all_resolutions())
    assert case == before, "固化返回新对象，不修改传入草稿"


# --- 执行门禁 ---

def test_draft_cannot_execute(gate):
    with pytest.raises(ValueError, match="固化|draft|execute"):
        gate.assert_can_execute(_draft())


def test_solidified_can_execute(gate):
    gate.assert_can_execute(gate.solidify(_draft(), resolutions=_all_resolutions()))


def test_solidify_rejects_still_unknown_resolution(gate):
    """人工补全仍留 Unknown，固化应拒绝。"""
    with pytest.raises(ValueError):
        gate.solidify(
            _draft(),
            resolutions={"b": [{"type": "visible", "confidence": "Unknown"}]},
        )


# --- 改动生成新版本 + 取消放行 ---

def test_revision_bumps_version(gate):
    revised = gate.revise(_solid_released(gate), changes={"name": "登录流程（更新）"})
    assert revised["version"] == 2, "改动后版本递增"


def test_revision_cancels_release(gate):
    revised = gate.revise(_solid_released(gate), changes={"name": "x"})
    assert revised["regression"]["enabled"] is False, "改动后取消门禁②放行"
    assert revised["regression"]["enabled_after_report"] == "", "改动后清空放行报告引用"


def test_revision_returns_to_draft(gate):
    revised = gate.revise(_solid_released(gate), changes={"name": "x"})
    assert revised["status"] == "draft", "改动后须重新走门禁①"


def test_revision_not_silent_overwrite(gate):
    case = _solid_released(gate)
    before = copy.deepcopy(case)
    revised = gate.revise(case, changes={"name": "x"})
    assert case == before, "改动返回新对象，原用例不被静默覆盖"
    assert revised is not case


def test_revision_redetects_unknown(gate):
    """改动若引入新的 Unknown 预期，应重新进入 pending_human。"""
    revised = gate.revise(
        _solid_released(gate),
        changes={"steps": [
            {"id": "a", "action": "navigate", "expect": [{"type": "visible", "confidence": "Observed"}]},
            {"id": "b", "action": "click", "expect": [{"type": "visible"}]},  # 缺 confidence -> Unknown
        ]},
    )
    assert "b" in revised["pending_human"], "改动引入的 Unknown 须重新标记待补全"
