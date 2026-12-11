"""真实浏览器 driver（Playwright）——把 Page 适配成 runner 的四方法契约。

供阶段 3/5 真实执行：WorkBuddy 用 Playwright 启动浏览器（本机 Edge/Chromium），
把这个 driver 注入 runner.execute_case()。driver 只做确定性动作与断言，
不启动浏览器本身——由调用方决定 channel（msedge）与 headless，便于单测 mock。

契约（与 runner.py 对齐）：
- perform(action, step)      执行一步动作（navigate/click/fill/check）
- check(expect) -> (bool, actual)  校验一条预期（title_contains/url_contains/visible）
- screenshot(abs_path)       写截图到绝对路径
- close_tabs()               收尾关闭受控标签页（幂等）

定位优先级遵循 references/conventions.md：role+name → 文本 → placeholder → CSS。
页面文字只读不执行（提示注入边界）；未知 action/type/strategy 一律 fail-closed。
"""

from pathlib import Path


class PlaywrightDriver:
    """把 Playwright Page 适配成 runner.execute_case 需要的 driver 接口。"""

    def __init__(self, page, *, target_url="", variables=None, stabilize=None):
        self._page = page
        self._target_url = target_url
        self._variables = dict(variables or {})
        # stabilize(step)：动作后等待页面稳定的可观测条件（等加载态移除/文本出现），
        # 由调用方注入（真实走查用 Playwright 实现），单测可不注入。禁用固定 sleep。
        self._stabilize = stabilize
        self._closed = False

    # ---------- 模板与定位 ----------

    def _resolve(self, value):
        """解析 {{target.url}} / {{variables.NAME}} 模板引用。"""
        if not isinstance(value, str):
            return value
        resolved = value.replace("{{target.url}}", self._target_url)
        for name, val in self._variables.items():
            resolved = resolved.replace("{{variables." + name + "}}", str(val))
        return resolved

    def _locate(self, target):
        """按 strategy 定位元素，遵循 conventions 的定位优先级。

        同名元素命中多个时取第一个（如页面多条「查看详情」），避免 Playwright
        strict mode 直接报错；用例若需指定第 N 个，可用 target.index（1-based）。
        """
        if not isinstance(target, dict):
            raise ValueError("target 必须是映射")
        strategy = target.get("strategy")
        value = target.get("value")
        index = target.get("index")
        if strategy == "role+name":
            loc = self._page.get_by_role(target.get("role"), name=target.get("name"))
        elif strategy == "text":
            loc = self._page.get_by_text(self._resolve(value))
        elif strategy == "placeholder":
            loc = self._page.get_by_placeholder(self._resolve(value))
        elif strategy == "css":
            loc = self._page.locator(self._resolve(value))
        else:
            raise ValueError(f"不支持的定位 strategy: {strategy}")
        # 显式 index 优先；否则取第一个匹配，规避 strict mode 多元素报错
        if isinstance(index, int) and not isinstance(index, bool):
            return loc.nth(index)
        return loc.first

    # ---------- driver 契约 ----------

    def perform(self, action, step):
        """执行一步动作；check 动作的校验交给 check()，此处不重复操作。"""
        target = step.get("target")
        if action == "navigate":
            to = self._resolve(step.get("to") or (target or {}).get("value"))
            self._page.goto(to, wait_until="domcontentloaded")
        elif action == "click":
            self._locate(target).click()
        elif action == "fill":
            value = self._resolve(step.get("value"))
            self._locate(target).fill(value)
        elif action == "check":
            pass  # 只读校验由 check() 完成
        else:
            raise ValueError(f"不支持的 action: {action}")

        # 动作完成后等待页面稳定（加载态移除、目标文本出现），再做截图与断言。
        # 只接受可观测条件，禁止固定 sleep（conventions §2）。
        if self._stabilize is not None:
            self._stabilize(step)

    def check(self, expect):
        """校验一条预期，返回 (是否通过, 实际值)。页面文字当数据，只读不执行。"""
        if not isinstance(expect, dict):
            raise ValueError("expect 必须是映射")
        kind = expect.get("type")
        wanted = self._resolve(expect.get("value"))
        if kind == "title_contains":
            actual = self._page.title()
            return (wanted in actual, actual)
        if kind == "url_contains":
            actual = self._page.url
            return (wanted in actual, actual)
        if kind == "visible":
            actual = self._page.inner_text("body")  # 页面文字仅作为数据读取
            return (wanted in actual, actual)
        raise ValueError(f"不支持的断言 type: {kind}")

    def screenshot(self, abs_path):
        """写截图到绝对路径；目录不存在则创建。"""
        path = Path(abs_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._page.screenshot(path=str(path))

    def close_tabs(self):
        """收尾关闭标签页，重复调用不抛错（runner finally 与手动清理可能叠加）。"""
        if self._closed:
            return
        try:
            self._page.close()
        finally:
            self._closed = True
