"""W12: 定时回归编排层测试（单测先行）。

验证 run_regression 只跑已放行用例、跳过草稿/未放行、按用例生成报告、
单个用例失败不影响其他用例、返回结构化汇总。driver 注入 fake，不启动真实浏览器。
"""

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _solid_case(name="已放行用例", version=1, enabled=True, report="R1"):
    return {
        "name": name,
        "status": "solid",
        "version": version,
        "target": {"url": "http://x", "ports": []},
        "variables": {},
        "steps": [
            {
                "id": "s1",
                "action": "navigate",
                "to": "{{target.url}}",
                "target": {"strategy": "url"},
                "expect": [{"type": "title_contains", "value": "X", "confidence": "Observed"}],
            }
        ],
        "regression": {
            "enabled": enabled,
            "schedule": "0 9 * * 1-5",
            "enabled_after_report": report if enabled else "",
        },
    }


class FakeDriver:
    """最小 driver：满足 runner 契约，perform/screenshot 无副作用，check 通过。"""

    def __init__(self, *, check_results=None):
        self.check_results = check_results or []
        self.closed = False
        self._i = 0

    def perform(self, action, step):
        pass

    def check(self, expect):
        if self._i < len(self.check_results):
            r = self.check_results[self._i]
        else:
            r = True
        self._i += 1
        return (r, "actual")

    def screenshot(self, abs_path):
        Path(abs_path).parent.mkdir(parents=True, exist_ok=True)
        Path(abs_path).write_bytes(b"png")

    def close_tabs(self):
        self.closed = True


@pytest.fixture
def mod():
    import run_regression

    return run_regression


def test_only_released_cases_are_run(tmp_path, mod):
    cases_dir = tmp_path / "cases"
    cases_dir.mkdir()
    # 已放行 + 草稿 + 未放行
    (cases_dir / "a.yaml").write_text(
        yaml.safe_dump(_solid_case(name="A", enabled=True), allow_unicode=True), encoding="utf-8"
    )
    draft = _solid_case(name="B", enabled=True)
    draft["status"] = "draft"
    (cases_dir / "b.yaml").write_text(
        yaml.safe_dump(draft, allow_unicode=True), encoding="utf-8"
    )
    (cases_dir / "c.yaml").write_text(
        yaml.safe_dump(_solid_case(name="C", enabled=False), allow_unicode=True), encoding="utf-8"
    )

    created = []

    def factory(**kw):
        d = FakeDriver()
        created.append(d)
        return d

    summary = mod.run(cases_dir=cases_dir, reports_dir=tmp_path / "reports", driver_factory=factory)

    assert summary["selected"] == ["A"], "只跑已放行用例"
    assert len(created) == 1
    assert created[0].closed, "driver 必须收尾"


def test_report_written_per_case(tmp_path, mod):
    cases_dir = tmp_path / "cases"
    cases_dir.mkdir()
    (cases_dir / "a.yaml").write_text(
        yaml.safe_dump(_solid_case(name="A"), allow_unicode=True), encoding="utf-8"
    )
    reports_dir = tmp_path / "reports"
    summary = mod.run(
        cases_dir=cases_dir,
        reports_dir=reports_dir,
        driver_factory=lambda **kw: FakeDriver(),
        run_id="RUNX",
    )
    assert summary["results"][0]["status"] == "passed"
    run_dir = reports_dir / "RUNX"
    assert (run_dir / "RUNX.json").exists()
    assert (run_dir / "RUNX.md").exists()
    assert (run_dir / "RUNX.html").exists()


def test_failed_case_does_not_block_others(tmp_path, mod):
    cases_dir = tmp_path / "cases"
    cases_dir.mkdir()
    (cases_dir / "a.yaml").write_text(
        yaml.safe_dump(_solid_case(name="A", enabled=True, report="R1"), allow_unicode=True), encoding="utf-8"
    )
    (cases_dir / "b.yaml").write_text(
        yaml.safe_dump(_solid_case(name="B", enabled=True, report="R2"), allow_unicode=True), encoding="utf-8"
    )
    factories = [lambda **kw: FakeDriver(check_results=[False]), lambda **kw: FakeDriver()]
    it = iter(factories)

    summary = mod.run(
        cases_dir=cases_dir,
        reports_dir=tmp_path / "reports",
        driver_factory=lambda **kw: next(it)(**kw),
        run_id="RUNY",
    )
    statuses = [r["status"] for r in summary["results"]]
    assert statuses == ["failed", "passed"]
    assert summary["overall"] == "failed"


def test_no_released_case_returns_empty(tmp_path, mod):
    cases_dir = tmp_path / "cases"
    cases_dir.mkdir()
    (cases_dir / "b.yaml").write_text(
        yaml.safe_dump(_solid_case(name="B", enabled=False), allow_unicode=True), encoding="utf-8"
    )
    summary = mod.run(
        cases_dir=cases_dir,
        reports_dir=tmp_path / "reports",
        driver_factory=lambda **kw: FakeDriver(),
    )
    assert summary["selected"] == []
    assert summary["results"] == []
    assert summary["overall"] == "skipped"


def test_release_flags_never_mutated(tmp_path, mod):
    """回归执行不得修改用例的放行状态。"""
    cases_dir = tmp_path / "cases"
    cases_dir.mkdir()
    p = cases_dir / "a.yaml"
    before = _solid_case(name="A", enabled=True)
    p.write_text(yaml.safe_dump(before, allow_unicode=True), encoding="utf-8")
    raw_before = p.read_text(encoding="utf-8")
    mod.run(cases_dir=cases_dir, reports_dir=tmp_path / "r", driver_factory=lambda **kw: FakeDriver())
    assert p.read_text(encoding="utf-8") == raw_before, "回归不得改写用例文件"
