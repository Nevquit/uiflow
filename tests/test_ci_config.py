"""W13: CI 配置覆盖层测试（单测先行）。

CI（GitHub Actions 等）通过环境变量覆盖目标 URL 与浏览器 channel，
不改用例文件（保持 fail-closed），并据汇总决定进程退出码。
纯函数测试，不启动浏览器、不发网络请求。
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))


@pytest.fixture
def ci():
    import ci_config
    return ci_config


def _case(url="https://www.wordpal.cloud/"):
    return {"name": "browse", "target": {"url": url}}


# ---------- resolve_target_url ----------

def test_default_uses_case_url(ci):
    assert ci.resolve_target_url(_case("https://www.wordpal.cloud/"), {}) == "https://www.wordpal.cloud/"


def test_env_overrides_case_url(ci):
    case = _case("https://www.wordpal.cloud/")
    env = {"UIFLOW_TARGET_URL": "http://127.0.0.1:8000/"}
    assert ci.resolve_target_url(case, env) == "http://127.0.0.1:8000/"


def test_empty_env_value_falls_back_to_case(ci):
    assert ci.resolve_target_url(_case("https://x/"), {"UIFLOW_TARGET_URL": ""}) == "https://x/"


def test_case_without_target_and_no_env_is_empty(ci):
    assert ci.resolve_target_url({"name": "x"}, {}) == ""


def test_override_does_not_mutate_case(ci):
    case = _case("https://www.wordpal.cloud/")
    ci.resolve_target_url(case, {"UIFLOW_TARGET_URL": "http://127.0.0.1:8000/"})
    assert case["target"]["url"] == "https://www.wordpal.cloud/"


# ---------- browser_channel ----------

def test_default_channel_is_msedge(ci):
    assert ci.browser_channel({}) == "msedge"


def test_env_channel_chromium(ci):
    assert ci.browser_channel({"UIFLOW_BROWSER_CHANNEL": "chromium"}) == "chromium"


def test_empty_channel_falls_back_to_msedge(ci):
    assert ci.browser_channel({"UIFLOW_BROWSER_CHANNEL": "   "}) == "msedge"


def test_unknown_channel_fails_closed(ci):
    with pytest.raises(ValueError):
        ci.browser_channel({"UIFLOW_BROWSER_CHANNEL": "safari"})


# ---------- ci_exit_code ----------

def test_passed_summary_exits_zero(ci):
    assert ci.ci_exit_code({"overall": "passed"}) == 0


def test_skipped_summary_exits_zero(ci):
    assert ci.ci_exit_code({"overall": "skipped"}) == 0


def test_failed_summary_exits_one_by_default(ci):
    assert ci.ci_exit_code({"overall": "failed"}) == 1


def test_failed_summary_can_be_nonblocking(ci):
    assert ci.ci_exit_code({"overall": "failed"}, {"UIFLOW_FAIL_ON_FAILED": "false"}) == 0


def test_unknown_overall_fails_closed(ci):
    with pytest.raises(ValueError):
        ci.ci_exit_code({"overall": "weird"})


# ---------- 环境变量名契约（供 workflow 模板引用）----------

def test_env_keys_are_stable(ci):
    assert ci.TARGET_URL_ENV == "UIFLOW_TARGET_URL"
    assert ci.CHANNEL_ENV == "UIFLOW_BROWSER_CHANNEL"
    assert ci.FAIL_ENV == "UIFLOW_FAIL_ON_FAILED"
