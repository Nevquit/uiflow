"""阶段 5 定时回归编排层。

职责：加载 cases/ 下所有用例 → select_for_regression() 只挑已放行用例 →
对每个用例用注入的 driver_factory 建 driver → execute_case() 执行 → render() 出报告。
- 不修改任何用例文件（放行状态由门禁②独占）。
- 单个用例失败不影响其他用例，汇总里如实记录。
- 浏览器驱动由外部注入（driver_factory），本模块不直接依赖 Playwright，便于单测；
  __main__ 提供默认 Playwright factory + 可注入 stabilize，供 automation 无人值守调用。
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from release_gate import select_for_regression
from runner import execute_case
from render_report import render
from ci_config import resolve_target_url, browser_channel, ci_exit_code, TARGET_URL_ENV


def _load_cases(cases_dir: Path) -> list[dict]:
    """加载目录下所有 .yaml/.yml 用例；坏文件跳过，不中断整轮。"""
    cases = []
    for p in sorted(Path(cases_dir).glob("*.y*ml")):
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(data, dict):
            data["_file"] = str(p)
            cases.append(data)
    return cases


def run(*, cases_dir, reports_dir, driver_factory, run_id=None, shots_root=None,
        target_url_override=None) -> dict:
    """执行一轮定时回归，返回结构化汇总。

    driver_factory: 可调用，接受关键字参数（case/target_url/stabilize），返回 driver。
    target_url_override: 非空时覆盖用例的 target.url（CI 指向本地新代码服务），
      只改传给 driver 的值，不改用例文件（fail-closed / 版本链由人工门禁独占）。
    """
    cases_dir = Path(cases_dir)
    reports_dir = Path(reports_dir)
    shots_root = Path(shots_root) if shots_root is not None else reports_dir.parent
    run_id = run_id or f"REG-{datetime.now().strftime('%Y%m%d-%H%M%S')}"

    all_cases = _load_cases(cases_dir)
    selected = select_for_regression(all_cases)
    if target_url_override:
        # 不改 case 本体；只在挑选后记录覆盖值供下面建 driver 使用
        selected = [dict(c, _target_url_override=target_url_override) for c in selected]
    summary = {
        "run_id": run_id,
        "selected": [c.get("name") for c in selected],
        "results": [],
        "overall": "skipped",
    }
    if not selected:
        return summary

    any_failed = False
    for case in selected:
        name = case.get("name", "unnamed")
        try:
            target_url = case.get("_target_url_override") or (case.get("target") or {}).get("url", "")
            driver = driver_factory(case=case, target_url=target_url)
            try:
                result = execute_case(case, driver, run_id, shots_root=str(shots_root))
            finally:
                driver.close_tabs()
        except Exception as e:
            # 环境/驱动失败：如实记录为 failed，不影响其他用例
            result = {
                "run_id": run_id,
                "case": {"name": name, "version": case.get("version")},
                "status": "failed",
                "steps": [],
                "error": f"{type(e).__name__}: {str(e)[:300]}",
                "cleanup": {"closed_tabs": False, "stopped_ports": []},
            }
        if result.get("status") != "passed":
            any_failed = True

        out = reports_dir / run_id
        out.mkdir(parents=True, exist_ok=True)
        (out / f"{run_id}.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        render(result, out_dir=out, secrets=[])
        summary["results"].append({"name": name, "status": result.get("status")})

    summary["overall"] = "failed" if any_failed else "passed"
    return summary


# ---------- 默认 Playwright 驱动（供 automation 无人值守调用） ----------

def _default_stabilize(page):
    """动作后等可观测条件：加载态移除 + 当前步骤目标文本/URL 出现（禁 sleep）。"""
    def stabilize(step):
        try:
            page.wait_for_function(
                "() => !document.body || !document.body.innerText.includes('正在加载')",
                timeout=6000,
            )
        except Exception:
            pass
        for e in step.get("expect", []):
            kind, val = e.get("type"), e.get("value")
            if kind not in ("visible", "url_contains", "title_contains"):
                continue
            try:
                if kind == "url_contains":
                    page.wait_for_function("(v)=>location.href.includes(v)", arg=val, timeout=8000)
                elif kind == "title_contains":
                    page.wait_for_function("(v)=>document.title.includes(v)", arg=val, timeout=8000)
                else:
                    page.wait_for_function(
                        "(v)=>document.body && document.body.innerText.includes(v)",
                        arg=val, timeout=8000,
                    )
            except Exception:
                pass  # 超时交给 check() 如实判定
    return stabilize


def _playwright_driver_factory(*, case, target_url, stabilize=None, channel="msedge"):
    """默认 driver：浏览器 channel 可配置（默认 msedge）+ stabilize 等异步渲染。

    channel="chromium" 供 CI 用 Playwright 自带浏览器；"msedge" 用系统 Edge。
    Playwright 生命周期由模块级单例持有，close_tabs 只关页面（幂等），
    pw.stop() 延后到进程退出。原因：runner 与编排层都会调 close_tabs，
    若在 close_tabs 里 stop，第二次调用或后续截图会遇到 Event loop is closed。
    """
    from playwright.sync_api import sync_playwright
    from playwright_driver import PlaywrightDriver

    global _PW
    if _PW is None:
        _PW = sync_playwright().start()
    browser = _PW.chromium.launch(channel=channel, headless=True)
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    # 站点偶发 ERR_CONNECTION_CLOSED（限流/抖动）：给 goto 加可观测重试
    _orig_goto = page.goto

    def _goto_retry(url, *a, **kw):
        last = None
        for i in range(3):
            try:
                return _orig_goto(url, *a, **kw)
            except Exception as e:
                last = e
                if "ERR_CONNECTION_CLOSED" in str(e) or "ERR_CONNECTION_RESET" in str(e):
                    time.sleep(1.5)
                    continue
                raise
        raise last

    page.goto = _goto_retry
    drv = PlaywrightDriver(
        page, target_url=target_url,
        stabilize=stabilize or _default_stabilize(page),
    )
    orig_close = drv.close_tabs

    def _close_all():
        # 只关页面；browser/pw 留到进程退出统一释放，避免 loop 提前关闭
        orig_close()
        try:
            browser.close()
        except Exception:
            pass

    drv.close_tabs = _close_all
    return drv


_PW = None


def main():
    """命令行入口：automation / CI 里 python run_regression.py 直接跑。

    CI 环境变量（见 scripts/ci_config.py）：
      UIFLOW_TARGET_URL       覆盖用例 target.url（测本地新代码服务时设）
      UIFLOW_BROWSER_CHANNEL  msedge(默认) / chromium(CI runner)
      UIFLOW_FAIL_ON_FAILED   false/0/no/off 可关掉失败非零退出（非阻断模式）
    target_url 只覆盖传给 driver 的值，不改用例文件；退出码供 CI 标红/阻断合并。
    """
    import os

    env = dict(os.environ)
    root = Path(__file__).resolve().parent.parent
    channel = browser_channel(env)
    target_url = (env.get(TARGET_URL_ENV) or "").strip() or None

    def factory(*, case, target_url, stabilize=None):
        return _playwright_driver_factory(
            case=case, target_url=target_url, stabilize=stabilize, channel=channel
        )

    summary = run(
        cases_dir=root / "cases",
        reports_dir=root / "reports",
        driver_factory=factory,
        target_url_override=target_url,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    raise SystemExit(ci_exit_code(summary, env))


if __name__ == "__main__":
    main()
