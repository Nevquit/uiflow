"""CI 配置覆盖层（W13）——让同一份已放行用例跑在不同环境。

CI（GitHub Actions 等）通过环境变量覆盖目标 URL 与浏览器 channel，
**不修改用例文件**（fail-closed 与版本链由人工门禁独占，CI 无权改）。
- target_url 覆盖：case 里 navigate 用 {{target.url}} 模板，driver 收到覆盖后的
  target_url 即可整份用例指向新地址（线上 / 本地起的新代码服务）。
- channel 覆盖：本机 automation 默认 msedge；CI 的 ubuntu runner 用 chromium。
- 退出码：CI 据此标红/阻断合并，默认 failed 非零，可显式关掉（非阻断模式）。

本模块全是纯函数，不启动浏览器、不发网络请求，便于单测。
"""

TARGET_URL_ENV = "UIFLOW_TARGET_URL"
CHANNEL_ENV = "UIFLOW_BROWSER_CHANNEL"
FAIL_ENV = "UIFLOW_FAIL_ON_FAILED"

_ALLOWED_CHANNELS = {"msedge", "chromium"}


def resolve_target_url(case: dict, env: dict) -> str:
    """CI 环境变量覆盖用例的 target.url；空值/缺失则用用例原值。

    不修改传入的 case。目标 URL 的校验交给 driver/navigate（fail-closed），
    这里只做"取哪个值"的决策。
    """
    override = (env.get(TARGET_URL_ENV) or "").strip()
    if override:
        return override
    return ((case.get("target") or {}).get("url") or "") if isinstance(case, dict) else ""


def browser_channel(env: dict) -> str:
    """浏览器 channel：默认 msedge；env 指定必须在允许集合内，否则 fail-closed。"""
    raw = (env.get(CHANNEL_ENV) or "").strip()
    if not raw:
        return "msedge"
    if raw not in _ALLOWED_CHANNELS:
        raise ValueError(
            f"不支持的浏览器 channel: {raw!r}，允许: {sorted(_ALLOWED_CHANNELS)}"
        )
    return raw


def _env_bool_false(env: dict, key: str) -> bool:
    """env 显式为 false/0/no 时返回 True（用于关掉失败阻断）。"""
    return (env.get(key) or "").strip().lower() in {"false", "0", "no", "off"}


def ci_exit_code(summary: dict, env: dict | None = None) -> int:
    """据回归汇总决定进程退出码：passed/skipped→0，failed→1（可关闭）。

    overall 取值非法时 fail-closed 抛错，避免拼错的状态被当成成功。
    """
    overall = (summary or {}).get("overall")
    if overall not in {"passed", "failed", "skipped"}:
        raise ValueError(f"未知的回归汇总状态: {overall!r}")
    if overall != "failed":
        return 0
    if _env_bool_false(env or {}, FAIL_ENV):
        return 0
    return 1
