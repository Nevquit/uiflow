"""W05: 真实操作录制增强测试。

先于实现编写（单测先行）。mock WorkBuddy 逐步真实操作浏览器的步骤流，
校验录制器拼接草稿的字段完整性、实测可信度、凭证安全与顺序保留。
不启动真实浏览器。
"""

import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture
def recorder_mod():
    import recorder

    return recorder


@pytest.fixture
def validator():
    from case_schema import validate_case

    return validate_case


def _record_main_flow(rec):
    """模拟录制一段真实操作：打开页 → 输入 → 提交 → 看列表。"""
    rec.record(
        step_id="open",
        action="navigate",
        to="{{target.url}}",
        expect=[{"type": "visible", "target": {"role": "heading", "name": "登录页"}}],
        evidence="screenshot",
    )
    rec.record(
        step_id="fill-user",
        action="fill",
        target={"role": "textbox", "name": "用户名"},
        value="{{variables.username}}",
    )
    rec.record(
        step_id="submit",
        action="click",
        target={"role": "button", "name": "登录"},
        expect=[{"type": "visible", "target": {"role": "heading", "name": "教材列表"}}],
    )


# --- 录制拼接产物 ---

def test_finish_produces_schema_valid_draft(recorder_mod, validator):
    rec = recorder_mod.Recorder("登录流程", "http://x")
    _record_main_flow(rec)
    case = rec.finish()
    assert validator(case) == [], "录制拼出的草稿必须通过 schema 校验"
    assert case["status"] == "draft"
    assert case["regression"]["enabled"] is False


def test_finished_draft_not_executable(recorder_mod):
    rec = recorder_mod.Recorder("登录流程", "http://x")
    _record_main_flow(rec)
    assert recorder_mod.is_executable(rec.finish()) is False, "录制草稿不可直接执行"


def test_steps_keep_recording_order(recorder_mod):
    rec = recorder_mod.Recorder("登录流程", "http://x")
    _record_main_flow(rec)
    ids = [s["id"] for s in rec.finish()["steps"]]
    assert ids == ["open", "fill-user", "submit"], "录制步骤顺序须保留"


def test_snapshot_is_copy(recorder_mod):
    rec = recorder_mod.Recorder("t", "http://x")
    rec.record(step_id="a", action="navigate", expect=[{"type": "url"}])
    snap = rec.steps
    snap[0]["action"] = "tampered"
    assert rec.finish()["steps"][0]["action"] == "navigate", "快照是副本，不得改内部轨迹"


# --- 实测可信度（录制与探索的关键差异） ---

def test_witnessed_expect_defaults_observed(recorder_mod):
    """录制是真实操作、看到的是实测结果，缺 confidence 默认 Observed。"""
    rec = recorder_mod.Recorder("t", "http://x")
    rec.record(step_id="a", action="navigate", expect=[{"type": "visible"}])
    case = rec.finish()
    assert case["steps"][0]["expect"][0]["confidence"] == "Observed"
    assert "a" not in case["pending_human"], "实测预期不应进待补全清单"


def test_explicit_confidence_preserved(recorder_mod):
    rec = recorder_mod.Recorder("t", "http://x")
    rec.record(
        step_id="a", action="navigate",
        expect=[{"type": "visible", "confidence": "Rule Based"}],
    )
    assert rec.finish()["steps"][0]["expect"][0]["confidence"] == "Rule Based"


def test_step_without_expect_goes_pending(recorder_mod):
    """没记录到实测预期就不能判通过：占位 Unknown，进 pending_human。"""
    rec = recorder_mod.Recorder("t", "http://x")
    rec.record(step_id="fill", action="fill", target={"role": "textbox", "name": "用户名"})
    case = rec.finish()
    assert case["steps"][0]["expect"], "无预期的步骤须补占位预期"
    assert case["steps"][0]["expect"][0]["confidence"] == "Unknown"
    assert "fill" in case["pending_human"], "未观测预期须人工补全"


def test_input_expect_not_mutated(recorder_mod):
    expect = [{"type": "visible"}]
    original = copy.deepcopy(expect)
    rec = recorder_mod.Recorder("t", "http://x")
    rec.record(step_id="a", action="navigate", expect=expect)
    rec.finish()
    assert expect == original, "不得修改传入的预期对象"


# --- id 与安全 ---

def test_duplicate_step_id_rejected(recorder_mod):
    rec = recorder_mod.Recorder("t", "http://x")
    rec.record(step_id="a", action="navigate", expect=[{"type": "visible"}])
    with pytest.raises(ValueError, match="id|重复"):
        rec.record(step_id="a", action="click", expect=[{"type": "visible"}])


def test_plaintext_credential_value_rejected(recorder_mod):
    """录制真实输入时若把明文凭证当字段值记下来，当场拒绝。"""
    rec = recorder_mod.Recorder("t", "http://x")
    with pytest.raises(ValueError, match="明文|凭证|password"):
        rec.record(
            step_id="a", action="fill",
            target={"role": "textbox", "name": "密码"},
            password="secret123",
        )


def test_variables_plaintext_rejected_at_finish(recorder_mod):
    """variables 里的明文凭证由共用组装器在 finish 时拦截。"""
    rec = recorder_mod.Recorder("t", "http://x", variables={"password": "secret123"})
    _record_main_flow(rec)
    with pytest.raises(ValueError, match="明文|凭证|password"):
        rec.finish()


def test_write_step_defaults_unauthorized(recorder_mod):
    """录制中的写操作步骤默认未授权，须门禁①人工写入。"""
    rec = recorder_mod.Recorder("t", "http://x")
    rec.record(step_id="del", action="delete", expect=[{"type": "visible"}])
    step = rec.finish()["steps"][0]
    assert step["authorized"] is False


def test_metadata_carried_into_draft(recorder_mod):
    """元数据（变量引用、前置、端口）传入后带入草稿。"""
    rec = recorder_mod.Recorder(
        "t", "http://x",
        variables={"username": "demo", "password_env": "UIFLOW_PWD"},
        prerequisites=["服务已启动"],
        ports=[8000],
    )
    _record_main_flow(rec)
    case = rec.finish()
    assert case["variables"]["password_env"] == "UIFLOW_PWD"
    assert case["target"]["ports"] == [8000]
    assert case["target"]["prerequisites"] == ["服务已启动"]
