"""HTML 控制台的业务逻辑层（纯函数，不含 HTTP）。

HTTP server 只做薄封装：把路由参数转给这里的函数，把结果 JSON 化。
所有写操作（放行、固化、执行）复用现有门禁函数，页面无法绕过校验。
"""

import json
from pathlib import Path

import yaml

from release_gate import is_released, release
from review_gate import solidify

_YAML_SUFFIXES = (".yaml", ".yml")


def _safe_case_path(cases_dir: Path, filename: str) -> Path:
    """只接受纯文件名，杜绝 ../ 路径穿越。"""
    if not filename or Path(filename).name != filename or filename in (".", ".."):
        raise ValueError("用例文件名非法（不允许路径分隔符或越界）")
    if not filename.lower().endswith(_YAML_SUFFIXES):
        raise ValueError("用例文件名须以 .yaml/.yml 结尾")
    p = Path(cases_dir) / filename
    return p


def _load_case(path: Path) -> dict:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"用例文件内容非法: {path.name}")
    return data


def _write_case(path: Path, case: dict) -> None:
    path.write_text(yaml.safe_dump(case, allow_unicode=True, sort_keys=False), encoding="utf-8")


def list_cases(cases_dir) -> list[dict]:
    """列出用例摘要：名称/版本/状态/放行/步骤数/待人工项。"""
    out = []
    for p in sorted(Path(cases_dir).glob("*.y*ml")):
        try:
            c = _load_case(p)
        except Exception:
            continue
        reg = c.get("regression") if isinstance(c.get("regression"), dict) else {}
        out.append({
            "file": p.name,
            "name": c.get("name", ""),
            "version": c.get("version", 1),
            "status": c.get("status", ""),
            "released": is_released(c),
            "schedule": reg.get("schedule", ""),
            "enabled_after_report": reg.get("enabled_after_report", ""),
            "steps": len(c.get("steps", []) or []),
            "pending_human": list(c.get("pending_human", []) or []),
            "target_url": (c.get("target") or {}).get("url", ""),
        })
    return out


def list_reports(reports_dir) -> list[dict]:
    """列出报告摘要：run_id/状态/用例归属/时间，按 run_id 倒序。"""
    out = []
    reports = Path(reports_dir)
    if not reports.exists():
        return out
    for d in sorted(reports.iterdir(), reverse=True):
        if not d.is_dir():
            continue
        rp = d / f"{d.name}.json"
        if not rp.exists():
            continue
        try:
            r = json.loads(rp.read_text(encoding="utf-8"))
        except Exception:
            continue
        case = r.get("case") if isinstance(r.get("case"), dict) else {}
        assertions = [a for s in r.get("steps", []) or [] for a in s.get("assertions", []) or []]
        out.append({
            "run_id": r.get("run_id", d.name),
            "status": r.get("status", "unknown"),
            "case_name": case.get("name", ""),
            "case_version": case.get("version"),
            "steps": len(r.get("steps", []) or []),
            "assertions": len(assertions),
            "passed": sum(1 for a in assertions if a.get("result")),
            "error": r.get("error", ""),
            "dir": d.name,
        })
    return sorted(out, key=lambda x: x["run_id"], reverse=True)


def workflow_status(cases_dir) -> dict:
    """五阶段工作流计数：草稿/已固化/已放行/总数。"""
    items = list_cases(cases_dir)
    return {
        "total": len(items),
        "draft": sum(1 for c in items if c["status"] == "draft"),
        "solid": sum(1 for c in items if c["status"] == "solid"),
        "released": sum(1 for c in items if c["released"]),
    }


def get_case(cases_dir, filename: str) -> dict:
    """读取单个用例全文（供页面查看详情）。"""
    return _load_case(_safe_case_path(cases_dir, filename))


def get_report(reports_dir, run_id: str) -> dict:
    """读取单个报告全文。"""
    if not run_id or Path(run_id).name != run_id:
        raise ValueError("run_id 非法")
    rp = Path(reports_dir) / run_id / f"{run_id}.json"
    if not rp.exists():
        raise FileNotFoundError(f"报告不存在: {run_id}")
    return json.loads(rp.read_text(encoding="utf-8"))


def release_case(cases_dir, reports_dir, filename: str, run_id: str, *, reviewer: str) -> dict:
    """门禁②放行：加载用例与报告，调 release() 校验，通过才写回。"""
    cpath = _safe_case_path(cases_dir, filename)
    rpath = Path(reports_dir) / run_id / f"{run_id}.json"
    if not run_id or Path(run_id).name != run_id or not rpath.exists():
        raise FileNotFoundError(f"报告不存在: {run_id}")
    case = _load_case(cpath)
    report = json.loads(rpath.read_text(encoding="utf-8"))
    released = release(case, report=report, reviewer=reviewer)  # 门禁校验全在这里
    _write_case(cpath, released)
    return {"ok": True, "file": filename, "version": released.get("version"), "reviewer": reviewer}


def solidify_case(cases_dir, filename: str, *, resolutions: dict | None = None,
                  authorizations: dict | None = None) -> dict:
    """门禁①固化：调 solidify() 校验，通过才写回。"""
    cpath = _safe_case_path(cases_dir, filename)
    case = _load_case(cpath)
    solid = solidify(case, resolutions=resolutions or {}, authorizations=authorizations or {})
    _write_case(cpath, solid)
    return {"ok": True, "file": filename, "version": solid.get("version"), "status": solid.get("status")}


def run_cases(cases_dir, reports_dir, *, driver_factory, run_id=None):
    """执行定时回归：委托 run_regression.run，只跑已放行用例。"""
    import run_regression
    return run_regression.run(
        cases_dir=Path(cases_dir),
        reports_dir=Path(reports_dir),
        driver_factory=driver_factory,
        run_id=run_id,
    )
