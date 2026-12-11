"""W13: HTML 控制台 API 层测试（单测先行）。

console_api 是纯函数层：列出用例/报告、聚合工作流、放行、执行、固化。
HTTP server 只做薄封装。本测试 mock 门禁函数与执行器，不启动服务、不启动浏览器。
重点：放行必须走 release 门禁、路径穿越防护、返回结构化结果。
"""

import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def _case(name="测试用例", status="solid", version=1, enabled=False, report=""):
    return {
        "name": name,
        "status": status,
        "version": version,
        "target": {"url": "http://x", "ports": []},
        "variables": {},
        "steps": [{"id": "s1", "action": "navigate", "to": "http://x",
                   "target": {"strategy": "url"},
                   "expect": [{"type": "title_contains", "value": "X", "confidence": "Observed"}]}],
        "regression": {"enabled": enabled, "schedule": "0 9 * * 1-5", "enabled_after_report": report},
    }


def _report(name="测试用例", version=1, status="passed", run_id="RUN1"):
    return {
        "run_id": run_id,
        "case": {"name": name, "version": version},
        "status": status,
        "steps": [],
    }


def _write_case(d, filename, case):
    (d / filename).write_text(yaml.safe_dump(case, allow_unicode=True), encoding="utf-8")


def _write_report(reports, run_id, report):
    out = reports / run_id
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{run_id}.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def api():
    import console_api
    return console_api


def test_list_cases_summarizes_status(tmp_path, api):
    cases = tmp_path / "cases"
    cases.mkdir()
    _write_case(cases, "a.yaml", _case(name="A", enabled=True, report="RUN1"))
    b = _case(name="B", status="draft")
    _write_case(cases, "b.yaml", b)
    items = api.list_cases(cases)
    assert {c["name"]: c for c in items}["A"]["released"] is True
    assert {c["name"]: c for c in items}["B"]["released"] is False
    assert {c["name"]: c for c in items}["A"]["version"] == 1


def test_list_reports_reads_json(tmp_path, api):
    reports = tmp_path / "reports"
    _write_report(reports, "RUN1", _report(run_id="RUN1", status="passed"))
    items = api.list_reports(reports)
    assert len(items) == 1
    assert items[0]["run_id"] == "RUN1"
    assert items[0]["status"] == "passed"


def test_workflow_status(tmp_path, api):
    cases = tmp_path / "cases"
    cases.mkdir()
    _write_case(cases, "a.yaml", _case(enabled=True, report="RUN1"))
    statuses = api.workflow_status(cases)
    assert statuses["solid"] == 1
    assert statuses["draft"] == 0
    assert statuses["released"] == 1
    assert statuses["total"] == 1


def test_release_uses_gate_and_writes_back(tmp_path, api):
    """放行必须调 release 门禁：passed + 版本一致 + reviewer，成功后写回归属。"""
    cases = tmp_path / "cases"
    cases.mkdir()
    reports = tmp_path / "reports"
    p = cases / "a.yaml"
    _write_case(cases, "a.yaml", _case(enabled=False))
    _write_report(reports, "RUN1", _report(run_id="RUN1", status="passed"))

    ok = api.release_case(cases, reports, "a.yaml", "RUN1", reviewer="Nevquit")
    assert ok["ok"] is True
    reread = yaml.safe_load(p.read_text(encoding="utf-8"))
    assert reread["regression"]["enabled"] is True
    assert reread["regression"]["enabled_after_report"] == "RUN1"


def test_release_rejects_failed_report(tmp_path, api):
    """报告 failed 不得放行。"""
    cases = tmp_path / "cases"
    cases.mkdir()
    reports = tmp_path / "reports"
    p = cases / "a.yaml"
    _write_case(cases, "a.yaml", _case(enabled=False))
    _write_report(reports, "RUN1", _report(run_id="RUN1", status="failed"))
    before = p.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="passed|未通过"):
        api.release_case(cases, reports, "a.yaml", "RUN1", reviewer="Nevquit")
    assert p.read_text(encoding="utf-8") == before, "放行失败不得改用例"


def test_release_rejects_version_mismatch(tmp_path, api):
    cases = tmp_path / "cases"
    cases.mkdir()
    reports = tmp_path / "reports"
    _write_case(cases, "a.yaml", _case(version=2, enabled=False))
    _write_report(reports, "RUN1", _report(version=1, run_id="RUN1"))
    with pytest.raises(ValueError, match="版本|version"):
        api.release_case(cases, reports, "a.yaml", "RUN1", reviewer="Nevquit")


def test_release_requires_reviewer(tmp_path, api):
    cases = tmp_path / "cases"
    cases.mkdir()
    reports = tmp_path / "reports"
    _write_case(cases, "a.yaml", _case(enabled=False))
    _write_report(reports, "RUN1", _report(run_id="RUN1"))
    with pytest.raises(ValueError, match="reviewer|审核"):
        api.release_case(cases, reports, "a.yaml", "RUN1", reviewer="")


def test_path_traversal_rejected(tmp_path, api):
    """用例文件名不得越界（防路径穿越）。"""
    cases = tmp_path / "cases"
    cases.mkdir()
    reports = tmp_path / "reports"
    with pytest.raises(ValueError, match="文件名|path|越界"):
        api.release_case(cases, reports, "../secret.yaml", "RUN1", reviewer="Nevquit")


def test_release_missing_report_rejected(tmp_path, api):
    cases = tmp_path / "cases"
    cases.mkdir()
    reports = tmp_path / "reports"
    _write_case(cases, "a.yaml", _case(enabled=False))
    with pytest.raises(FileNotFoundError, match="报告|RUN1"):
        api.release_case(cases, reports, "a.yaml", "RUN1", reviewer="Nevquit")


def test_run_cases_delegates_to_runner(tmp_path, api, monkeypatch):
    """执行委托给 run_regression.run，返回汇总；传 fake driver_factory。"""
    cases = tmp_path / "cases"
    cases.mkdir()
    _write_case(cases, "a.yaml", _case(enabled=True, report="RUN1"))
    import run_regression
    calls = []

    def fake_run(**kw):
        calls.append(kw)
        return {"run_id": "REGX", "selected": ["A"], "results": [], "overall": "passed"}

    monkeypatch.setattr(run_regression, "run", fake_run)
    summary = api.run_cases(cases, tmp_path / "reports", driver_factory=lambda **k: None, run_id="REGX")
    assert summary["overall"] == "passed"
    assert calls and calls[0]["run_id"] == "REGX"


def test_solidify_uses_gate(tmp_path, api):
    """固化走 solidify 门禁：补全 Unknown 后成功，写回 status=solid。"""
    cases = tmp_path / "cases"
    cases.mkdir()
    draft = _case(status="draft")
    draft["steps"][0]["expect"][0]["confidence"] = "Unknown"
    p = cases / "a.yaml"
    _write_case(cases, "a.yaml", draft)
    resolutions = {"s1": [{"type": "title_contains", "value": "X", "confidence": "Observed"}]}
    ok = api.solidify_case(cases, "a.yaml", resolutions=resolutions)
    assert ok["ok"] is True
    reread = yaml.safe_load(p.read_text(encoding="utf-8"))
    assert reread["status"] == "solid"
