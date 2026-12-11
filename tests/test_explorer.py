"""阶段 1 探索线轨迹记录器（Explorer）测试。

先于实现编写（单测先行）。探索线与录制线对称：录制实测预期默认 Observed，
探索拿不准的预期默认 Unknown。两者共用 build_draft_case 组装与凭证安全。
不启动真实浏览器。
"""

import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture
def explorer_mod():
    import explorer

    return explorer


@pytest.fixture
def validator():
    from case_schema import validate_case

    return validate_case


def _explore_main_flow(exp):
    """模拟探索一段主流程：打开 → 看列表 → 点详情。"""
    exp.observe(
        step_id="open",
        action="navigate",
        to="{{target.url}}",
        expect=[{"type": "url", "value": "{{target.url}}"}],
        evidence="page title + hero banner",
    )
    exp.observe(
        step_id="books",
        action="click",
        target={"role": "link", "name": "浏览教材库"},
        expect=[{"type": "visible", "value": "搜索教材名称 / 副标题"}],
    )
    exp.observe(
        step_id="detail",
        action="click",
        target={"role": "button", "name": "查看详情"},
        # 探索时对结果拿不准，不标 confidence -> 应默认 Unknown
        expect=[{"type": "visible", "value": "教材详情"}],
    )


# --- 探索拼接产物 ---

def test_finish_produces_schema_valid_draft(explorer_mod, validator):
    exp = explorer_mod.Explorer("WordPal 教材库浏览", "https://www.wordpal.cloud")
    _explore_main_flow(exp)
    case = exp.finish()
    assert validator(case) == [], "探索拼出的草稿必须通过 schema 校验"
    assert case["status"] == "draft"
    assert case["regression"]["enabled"] is False


def test_finished_draft_not_executable(explorer_mod):
    exp = explorer_mod.Explorer("t", "http://x")
    _explore_main_flow(exp)
    assert explorer_mod.is_executable(exp.finish()) is False, "探索草稿不可直接执行"


def test_steps_keep_explore_order(explorer_mod):
    exp = explorer_mod.Explorer("t", "http://x")
    _explore_main_flow(exp)
    ids = [s["id"] for s in exp.finish()["steps"]]
    assert ids == ["open", "books", "detail"], "探索步骤顺序须保留"


def test_snapshot_is_copy(explorer_mod):
    exp = explorer_mod.Explorer("t", "http://x")
    exp.observe(step_id="a", action="navigate", expect=[{"type": "url"}])
    snap = exp.steps
    snap[0]["action"] = "tampered"
    assert exp.finish()["steps"][0]["action"] == "navigate", "快照是副本，不得改内部轨迹"


# --- 探索可信度（与录制线的关键差异） ---

def test_explored_expect_defaults_unknown(explorer_mod):
    """探索拿不准就标 Unknown，不擅自判通过。"""
    exp = explorer_mod.Explorer("t", "http://x")
    exp.observe(step_id="a", action="navigate", expect=[{"type": "visible"}])
    case = exp.finish()
    assert case["steps"][0]["expect"][0]["confidence"] == "Unknown"
    assert "a" in case["pending_human"], "Unknown 预期须进待人工补全清单"


def test_explicit_confidence_preserved(explorer_mod):
    exp = explorer_mod.Explorer("t", "http://x")
    exp.observe(
        step_id="a", action="navigate",
        expect=[{"type": "visible", "confidence": "Rule Based"}],
    )
    assert exp.finish()["steps"][0]["expect"][0]["confidence"] == "Rule Based"


def test_step_without_expect_goes_pending(explorer_mod):
    """探索中没记录到预期就不能判通过：占位 Unknown，进 pending_human。"""
    exp = explorer_mod.Explorer("t", "http://x")
    exp.observe(step_id="fill", action="fill", target={"role": "textbox", "name": "用户名"})
    case = exp.finish()
    assert case["steps"][0]["expect"], "无预期的步骤须补占位预期"
    assert case["steps"][0]["expect"][0]["confidence"] == "Unknown"
    assert "fill" in case["pending_human"], "未确证预期须人工补全"


def test_input_expect_not_mutated(explorer_mod):
    expect = [{"type": "visible"}]
    original = copy.deepcopy(expect)
    exp = explorer_mod.Explorer("t", "http://x")
    exp.observe(step_id="a", action="navigate", expect=expect)
    exp.finish()
    assert expect == original, "不得修改传入的预期对象"


def test_vs_recorder_default_divergence(explorer_mod):
    """核心差异：同一缺 confidence 预期，探索默认 Unknown、录制默认 Observed。"""
    import recorder

    exp = explorer_mod.Explorer("t", "http://x")
    exp.observe(step_id="a", action="navigate", expect=[{"type": "visible"}])
    rec = recorder.Recorder("t", "http://x")
    rec.record(step_id="a", action="navigate", expect=[{"type": "visible"}])
    assert exp.finish()["steps"][0]["expect"][0]["confidence"] == "Unknown"
    assert rec.finish()["steps"][0]["expect"][0]["confidence"] == "Observed"


# --- id 与安全 ---

def test_duplicate_step_id_rejected(explorer_mod):
    exp = explorer_mod.Explorer("t", "http://x")
    exp.observe(step_id="a", action="navigate", expect=[{"type": "url"}])
    with pytest.raises(ValueError, match="id|重复"):
        exp.observe(step_id="a", action="click", expect=[{"type": "visible"}])


def test_plaintext_credential_field_rejected(explorer_mod):
    exp = explorer_mod.Explorer("t", "http://x")
    with pytest.raises(ValueError, match="明文|凭证|password"):
        exp.observe(
            step_id="a", action="fill",
            target={"role": "textbox", "name": "密码"},
            password="secret123",
        )


def test_variables_plaintext_rejected_at_finish(explorer_mod):
    exp = explorer_mod.Explorer("t", "http://x", variables={"password": "secret123"})
    _explore_main_flow(exp)
    with pytest.raises(ValueError, match="明文|凭证|password"):
        exp.finish()


def test_write_step_defaults_unauthorized(explorer_mod):
    exp = explorer_mod.Explorer("t", "http://x")
    exp.observe(step_id="del", action="delete", expect=[{"type": "visible"}])
    step = exp.finish()["steps"][0]
    assert step["authorized"] is False, "探索遇到的写操作默认未授权"


def test_metadata_carried_into_draft(explorer_mod):
    exp = explorer_mod.Explorer(
        "t", "http://x",
        variables={"username": "demo", "password_env": "UIFLOW_PWD"},
        prerequisites=["服务已启动"],
        ports=[8000],
    )
    _explore_main_flow(exp)
    case = exp.finish()
    assert case["variables"]["password_env"] == "UIFLOW_PWD"
    assert case["target"]["ports"] == [8000]
    assert case["target"]["prerequisites"] == ["服务已启动"]
