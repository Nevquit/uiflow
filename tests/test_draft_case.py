"""W04: 探索生成草稿用例测试。

先于实现编写（单测先行）。mock 浏览器探索得到的步骤轨迹作为输入，
校验草稿产物的结构、状态、可信度标注与凭证安全。不启动真实浏览器。
"""

import copy
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

# 模拟 WorkBuddy 探索页面后记录的步骤轨迹（不是真实浏览器操作）
SAMPLE_STEPS = [
    {
        "id": "open-page",
        "name": "打开入口页",
        "action": "navigate",
        "to": "{{target.url}}",
        "expect": [
            {
                "type": "visible",
                "target": {"role": "heading", "name": "页面标题"},
                "confidence": "Observed",
            }
        ],
        "evidence": "screenshot",
    },
    {
        "id": "submit-login",
        "name": "提交登录",
        "action": "click",
        "target": {"role": "button", "name": "登录"},
        # 故意缺 confidence —— 探索无法确证的预期，应默认 Unknown
        "expect": [
            {"type": "visible", "target": {"role": "heading", "name": "教材列表"}}
        ],
    },
]


@pytest.fixture
def draft_mod():
    import draft_case

    return draft_case


@pytest.fixture
def validator():
    from case_schema import validate_case

    return validate_case


# --- 草稿产物结构 ---

def test_build_draft_produces_schema_valid_case(draft_mod, validator):
    case = draft_mod.build_draft_case("登录流程", "http://127.0.0.1:8000/#/home", SAMPLE_STEPS)
    assert validator(case) == [], "组装出的草稿必须通过 schema 校验"


def test_write_draft_to_cases_dir(draft_mod, validator, tmp_path):
    case = draft_mod.build_draft_case("登录流程", "http://x", SAMPLE_STEPS)
    path = draft_mod.write_draft(case, tmp_path / "cases", "draft_login.yaml")
    assert path.exists(), "草稿应写入 cases 目录"
    with open(path, encoding="utf-8") as f:
        loaded = yaml.safe_load(f)
    assert validator(loaded) == [], "读回的草稿仍须合规"
    assert loaded["status"] == "draft"


# --- 草稿状态：不可直接执行 ---

def test_draft_status_is_draft(draft_mod):
    case = draft_mod.build_draft_case("登录流程", "http://x", SAMPLE_STEPS)
    assert case["status"] == "draft"


def test_draft_is_not_executable(draft_mod):
    case = draft_mod.build_draft_case("登录流程", "http://x", SAMPLE_STEPS)
    assert draft_mod.is_executable(case) is False, "草稿不可直接执行"


def test_draft_regression_disabled(draft_mod):
    case = draft_mod.build_draft_case("登录流程", "http://x", SAMPLE_STEPS)
    assert case["regression"]["enabled"] is False, "草稿不得进入回归队列"
    assert case["regression"]["enabled_after_report"] == ""


# --- 可信度标注 ---

def test_missing_confidence_defaults_to_unknown(draft_mod):
    case = draft_mod.build_draft_case("登录流程", "http://x", SAMPLE_STEPS)
    exp = case["steps"][1]["expect"][0]
    assert exp["confidence"] == "Unknown", "探索无法确证的预期默认 Unknown"


def test_existing_confidence_preserved(draft_mod):
    case = draft_mod.build_draft_case("登录流程", "http://x", SAMPLE_STEPS)
    assert case["steps"][0]["expect"][0]["confidence"] == "Observed", "已有标注应保留"


def test_unknown_steps_flagged_for_human(draft_mod):
    case = draft_mod.build_draft_case("登录流程", "http://x", SAMPLE_STEPS)
    assert case["pending_human"] == ["submit-login"], "含 Unknown 预期的步骤应标记待人工补全"


def test_invalid_confidence_rejected_by_schema(draft_mod, validator):
    bad = copy.deepcopy(SAMPLE_STEPS)
    bad[0]["expect"][0]["confidence"] = "Guessed"
    case = draft_mod.build_draft_case("登录流程", "http://x", bad)
    assert validator(case) != [], "非法 confidence 应被 schema 拒绝"


# --- 凭证安全 ---

def test_plaintext_password_rejected(draft_mod):
    with pytest.raises(ValueError, match="明文|凭证|password"):
        draft_mod.build_draft_case(
            "登录", "http://x", SAMPLE_STEPS,
            variables={"username": "demo", "password": "secret123"},
        )


def test_password_env_reference_kept(draft_mod):
    case = draft_mod.build_draft_case(
        "登录", "http://x", SAMPLE_STEPS,
        variables={"username": "demo", "password_env": "UIFLOW_PWD"},
    )
    assert case["variables"]["password_env"] == "UIFLOW_PWD"
    assert "password" not in case["variables"], "只保留 env 引用，不落明文"


# --- 不修改输入 ---

def test_input_steps_not_mutated(draft_mod):
    steps = copy.deepcopy(SAMPLE_STEPS)
    draft_mod.build_draft_case("登录", "http://x", steps)
    assert "confidence" not in steps[1]["expect"][0], "组装过程不得修改传入的探索轨迹"
