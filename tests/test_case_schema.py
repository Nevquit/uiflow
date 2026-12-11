"""W03: 用例模板 schema 校验测试。

先于实现编写（单测先行）。校验对象为 assets/case-template.yaml 与任意用例文件，
覆盖三类约束：必填字段、步骤结构、regression 字段类型。
"""

import copy
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "assets" / "case-template.yaml"


def _load_template():
    with open(TEMPLATE, encoding="utf-8") as f:
        return yaml.safe_load(f)


@pytest.fixture
def validator():
    # 实现位于 scripts/case_schema.py（W03 同一切片内编写）
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    from case_schema import validate_case

    return validate_case


# --- 1. 必填字段 ---

def test_template_has_required_top_level_fields():
    data = _load_template()
    for field in ("name", "target", "steps"):
        assert field in data, f"模板缺少必填字段: {field}"


def test_target_requires_url():
    data = _load_template()
    assert "url" in data["target"], "target 缺少 url"


def test_missing_name_is_rejected(validator):
    data = _load_template()
    del data["name"]
    errors = validator(data)
    assert any("name" in e for e in errors), "缺少 name 应被拒绝"


def test_missing_target_is_rejected(validator):
    data = _load_template()
    del data["target"]
    errors = validator(data)
    assert any("target" in e for e in errors), "缺少 target 应被拒绝"


def test_missing_url_is_rejected(validator):
    data = _load_template()
    del data["target"]["url"]
    errors = validator(data)
    assert any("url" in e for e in errors), "target.url 缺失应被拒绝"


# --- 2. 步骤结构 ---

def test_steps_is_nonempty_list():
    data = _load_template()
    assert isinstance(data["steps"], list) and len(data["steps"]) > 0


def test_each_step_has_id_action_expect(validator):
    data = _load_template()
    errors = validator(data)
    for field in ("id", "action", "expect"):
        assert not any(field in e for e in errors), f"模板步骤应包含 {field}"


def test_step_missing_action_is_rejected(validator):
    data = _load_template()
    del data["steps"][0]["action"]
    errors = validator(data)
    assert any("action" in e for e in errors), "步骤缺 action 应被拒绝"


def test_duplicate_step_ids_are_rejected(validator):
    data = _load_template()
    data["steps"][1]["id"] = data["steps"][0]["id"]
    errors = validator(data)
    assert any("id" in e and ("重复" in e or "duplicate" in e.lower()) for e in errors), (
        "重复步骤 id 应被拒绝"
    )


def test_expect_confidence_must_be_valid(validator):
    data = _load_template()
    bad = copy.deepcopy(data)
    bad["steps"][0]["expect"][0]["confidence"] = "Guessed"
    errors = validator(bad)
    assert errors, "非法 confidence 应被拒绝"

    good = copy.deepcopy(data)
    good["steps"][0]["expect"][0]["confidence"] = "Observed"
    assert validator(good) == [], "合法 confidence 应通过"


# --- 3. regression 字段类型 ---

def test_regression_has_enabled_and_schedule():
    data = _load_template()
    assert "regression" in data
    assert "enabled" in data["regression"]
    assert "schedule" in data["regression"]


def test_regression_enabled_must_be_bool(validator):
    data = _load_template()
    bad = copy.deepcopy(data)
    bad["regression"]["enabled"] = "true"
    errors = validator(bad)
    assert any("enabled" in e for e in errors), "enabled 必须是布尔值"


def test_regression_schedule_must_be_string(validator):
    data = _load_template()
    bad = copy.deepcopy(data)
    bad["regression"]["schedule"] = 5
    errors = validator(bad)
    assert any("schedule" in e for e in errors), "schedule 必须是字符串"


def test_valid_template_passes(validator):
    data = _load_template()
    assert validator(data) == [], "合规模板应零错误通过"


def test_expect_missing_confidence_is_rejected(validator):
    """成品用例的 expect 缺 confidence 时不得通过 schema（草稿由组装器补）。"""
    data = _load_template()
    bad = copy.deepcopy(data)
    del bad["steps"][0]["expect"][0]["confidence"]
    errors = validator(bad)
    assert any("confidence" in e for e in errors), "expect 缺 confidence 应被 schema 拒绝"
