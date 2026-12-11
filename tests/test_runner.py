"""W07: WorkBuddy 执行流程测试。

先于实现编写（单测先行）。用 mock 浏览器驱动校验：按步骤调用、
截图路径生成、断言明细记录、收尾清理。不启动真实浏览器或服务。
"""

import copy
import sys

import pytest

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import draft_case  # noqa: E402
import review_gate  # noqa: E402


@pytest.fixture
def runner():
    import runner as runner_mod

    return runner_mod


class FakeDriver:
    """记录调用轨迹的假浏览器驱动。check_result 可控断言通过/失败。"""

    def __init__(self, check_result=True):
        self.calls = []
        self.check_result = check_result

    def perform(self, action, step):
        self.calls.append(("perform", step["id"], action))

    def check(self, expect):
        self.calls.append(("check", expect.get("type")))
        return self.check_result, "actual-value"

    def screenshot(self, path):
        self.calls.append(("screenshot", path))

    def close_tabs(self):
        self.calls.append(("close_tabs",))


def _solid_case():
    """一份已固化 v1 的可执行用例，含 2 步各 1 个 Observed 预期。"""
    draft = draft_case.build_draft_case(
        "登录流程",
        "http://x",
        [
            {"id": "a", "action": "navigate", "to": "{{target.url}}",
             "expect": [{"type": "visible", "confidence": "Observed", "target": {"role": "heading", "name": "标题"}}]},
            {"id": "b", "action": "click", "target": {"role": "button", "name": "登录"},
             "expect": [{"type": "visible", "confidence": "Observed", "target": {"role": "heading", "name": "列表"}}]},
        ],
    )
    return review_gate.solidify(draft, resolutions={})


# --- 执行门禁 ---

def test_refuses_draft_case(runner):
    draft = draft_case.build_draft_case(
        "t", "http://x",
        [{"id": "a", "action": "navigate", "expect": [{"type": "visible"}]}],
    )
    with pytest.raises(ValueError, match="固化|draft"):
        runner.execute_case(draft, FakeDriver(), run_id="RUN-1")


# --- 按步骤调用 ---

def test_performs_each_step_in_order(runner):
    driver = FakeDriver()
    runner.execute_case(_solid_case(), driver, run_id="RUN-1")
    performs = [c for c in driver.calls if c[0] == "perform"]
    assert [c[1] for c in performs] == ["a", "b"], "应按用例顺序逐步执行"
    assert performs[0][2] == "navigate" and performs[1][2] == "click"


# --- 截图路径 ---

def test_screenshot_per_step_under_run_dir(runner, tmp_path):
    driver = FakeDriver()
    result = runner.execute_case(_solid_case(), driver, run_id="RUN-42", shots_root=tmp_path)
    shots = [c[1] for c in driver.calls if c[0] == "screenshot"]
    assert len(shots) == 2, "每步应截图一次"
    # driver 收到绝对路径，落在隔离目录下，供真实浏览器写文件
    assert all(
        __import__("pathlib").Path(s).is_absolute()
        and str(tmp_path / "shots" / "RUN-42") in s
        and s.endswith(".png")
        for s in shots
    ), "driver 应把截图写到隔离目录的绝对路径"
    # 结果里记录相对路径（报告用，conventions §7：报告可随目录移动）
    rels = [step["screenshot"] for step in result["steps"]]
    assert all(r.startswith("shots/RUN-42/") and r.endswith(".png") for r in rels), (
        "结果应记录 shots/<runId>/<stepId>.png 相对路径"
    )


# --- 断言明细 ---

def test_records_assertion_details(runner, tmp_path):
    result = runner.execute_case(_solid_case(), FakeDriver(check_result=True), run_id="RUN-1", shots_root=tmp_path)
    assertion = result["steps"][0]["assertions"][0]
    for field in ("type", "expected", "actual", "result", "confidence", "evidence"):
        assert field in assertion, f"断言明细缺字段: {field}"
    assert assertion["result"] is True
    assert assertion["confidence"] == "Observed"
    assert assertion["evidence"] == result["steps"][0]["screenshot"]


def test_run_status_passed_when_all_assertions_pass(runner, tmp_path):
    result = runner.execute_case(_solid_case(), FakeDriver(True), run_id="RUN-1", shots_root=tmp_path)
    assert result["status"] == "passed"


def test_run_status_failed_when_assertion_fails(runner, tmp_path):
    result = runner.execute_case(_solid_case(), FakeDriver(False), run_id="RUN-1", shots_root=tmp_path)
    assert result["status"] == "failed"
    assert all(a["result"] is False for s in result["steps"] for a in s["assertions"])


def test_carries_case_identity(runner, tmp_path):
    result = runner.execute_case(_solid_case(), FakeDriver(), run_id="RUN-9", shots_root=tmp_path)
    assert result["run_id"] == "RUN-9"
    assert result["case"]["name"] == "登录流程"
    assert result["case"]["version"] == 1


# --- 收尾清理 ---

def test_closes_tabs_on_finish(runner, tmp_path):
    driver = FakeDriver()
    runner.execute_case(_solid_case(), driver, run_id="RUN-1", shots_root=tmp_path)
    assert any(c[0] == "close_tabs" for c in driver.calls), "收尾应关闭受控标签页"


def test_closes_tabs_even_on_driver_error(runner, tmp_path):
    class BoomDriver(FakeDriver):
        def perform(self, action, step):
            super().perform(action, step)
            raise RuntimeError("boom")

    driver = BoomDriver()
    with pytest.raises(RuntimeError):
        runner.execute_case(_solid_case(), driver, run_id="RUN-1", shots_root=tmp_path)
    assert any(c[0] == "close_tabs" for c in driver.calls), "异常时也必须收尾清理"


def test_records_started_ports_for_cleanup(runner, tmp_path):
    result = runner.execute_case(
        _solid_case(), FakeDriver(), run_id="RUN-1", shots_root=tmp_path,
        started_ports=[8000],
    )
    assert result["cleanup"]["stopped_ports"] == [8000], "应记录本次启动、需关闭的端口"
    assert result["cleanup"]["closed_tabs"] is True


def test_screenshot_is_absolute_without_shots_root(runner, tmp_path, monkeypatch):
    from pathlib import Path

    monkeypatch.chdir(tmp_path)  # 隔离到临时目录，截图不污染仓库
    driver = FakeDriver()
    result = runner.execute_case(_solid_case(), driver, run_id="RUN-7")
    shots = [c[1] for c in driver.calls if c[0] == "screenshot"]
    assert len(shots) == 2, "每步应截图一次"
    assert all(
        Path(s).is_absolute() and str(tmp_path / "shots" / "RUN-7") in s
        for s in shots
    ), "不带 shots_root 时 driver 也应收到绝对路径"
    rels = [step["screenshot"] for step in result["steps"]]
    assert all(r.startswith("shots/RUN-7/") for r in rels), "结果仍记相对路径供报告使用"
