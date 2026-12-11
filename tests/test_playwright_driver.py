"""真实浏览器 driver（Playwright）测试。

先于实现编写（单测先行）。driver 把 Playwright Page 适配成 runner.execute_case
需要的四方法契约（perform/check/screenshot/close_tabs）。单测用 FakePage mock，
不启动真实浏览器——真实 Edge 走查属试点人工验证，不进单测。
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


# ---------- mocks ----------

class FakeLocator:
    def __init__(self, visible=True):
        self.visible = visible
        self.clicked = False
        self.filled = None

    def click(self):
        self.clicked = True

    def fill(self, value):
        self.filled = value

    def is_visible(self):
        return self.visible

    def count(self):
        return 1 if self.visible else 0

    @property
    def first(self):
        return self


class StrictLocator(FakeLocator):
    """模拟 Playwright strict mode：定位到多个元素时直接操作会报错，须取 first。"""

    def __init__(self, items):
        super().__init__()
        self.items = items

    @property
    def first(self):
        return self.items[0]

    def click(self):
        raise ValueError("strict mode violation: locator resolved to multiple elements")

    def fill(self, value):
        raise ValueError("strict mode violation: locator resolved to multiple elements")


class FakePage:
    def __init__(self, *, title="词伴.WordPal", url="https://www.wordpal.cloud/", body_text=""):
        self._title = title
        self.url = url
        self._body_text = body_text
        self.goto_calls = []
        self.closed = False
        self.shot_paths = []
        self.locators = {}          # (kind, key) -> FakeLocator

    def title(self):
        return self._title

    def goto(self, url, **kwargs):
        self.goto_calls.append((url, kwargs))
        self.url = url

    def _locator(self, kind, key, visible=True):
        got = self.locators.setdefault((kind, key), FakeLocator(visible))
        return got

    def get_by_role(self, role, name=None):
        return self._locator("role", (role, name))

    def get_by_text(self, text, exact=False):
        return self._locator("text", text)

    def get_by_placeholder(self, placeholder):
        return self._locator("placeholder", placeholder)

    def inner_text(self, selector):
        assert selector == "body"
        return self._body_text

    def screenshot(self, path, **kwargs):
        Path(path).write_bytes(b"PNG")
        self.shot_paths.append(path)

    def close(self):
        self.closed = True


@pytest.fixture
def driver_mod():
    import playwright_driver

    return playwright_driver


# ---------- perform ----------

def test_navigate_resolves_target_template(driver_mod):
    page = FakePage()
    drv = driver_mod.PlaywrightDriver(page, target_url="https://www.wordpal.cloud/")
    drv.perform("navigate", {"to": "{{target.url}}"})
    assert page.goto_calls[0][0] == "https://www.wordpal.cloud/"


def test_click_by_role_and_name(driver_mod):
    page = FakePage()
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    drv.perform("click", {"target": {"strategy": "role+name", "role": "link", "name": "浏览教材库"}})
    assert page.locators[("role", ("link", "浏览教材库"))].clicked is True


def test_click_by_text(driver_mod):
    page = FakePage()
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    drv.perform("click", {"target": {"strategy": "text", "value": "查看详情"}})
    assert page.locators[("text", "查看详情")].clicked is True


def test_fill_resolves_variable_and_uses_placeholder(driver_mod):
    page = FakePage()
    drv = driver_mod.PlaywrightDriver(
        page, target_url="http://x", variables={"kw": "CET4"}
    )
    drv.perform("fill", {
        "target": {"strategy": "placeholder", "value": "搜索教材名称"},
        "value": "{{variables.kw}}",
    })
    assert page.locators[("placeholder", "搜索教材名称")].filled == "CET4"


def test_multi_match_click_uses_first(driver_mod):
    """同名按钮命中多个时取第一个，避免 Playwright strict mode 报错。"""
    page = FakePage()
    first = FakeLocator()
    page.locators[("role", ("button", "查看详情"))] = StrictLocator([first, FakeLocator()])
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    drv.perform("click", {"target": {"strategy": "role+name", "role": "button", "name": "查看详情"}})
    assert first.clicked is True, "多元素命中时应点击第一个"


def test_stabilize_called_after_perform(driver_mod):
    """可注入 stabilize 回调，在动作后等待页面稳定（等加载态移除/文本出现）。"""
    page = FakePage()
    calls = []
    drv = driver_mod.PlaywrightDriver(
        page, target_url="http://x", stabilize=lambda step: calls.append(step["id"])
    )
    drv.perform("click", {"id": "go", "target": {"strategy": "text", "value": "下一步"}})
    assert calls == ["go"], "perform 后应调用 stabilize 等待页面稳定"


def test_stabilize_called_for_navigate(driver_mod):
    page = FakePage()
    calls = []
    drv = driver_mod.PlaywrightDriver(
        page, target_url="http://x", stabilize=lambda step: calls.append(step["id"])
    )
    drv.perform("navigate", {"id": "open", "to": "http://x"})
    assert calls == ["open"]


def test_check_action_is_noop(driver_mod):
    """check 动作的校验由 check() 方法负责，perform 不重复操作。"""
    page = FakePage()
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    drv.perform("check", {"target": {"strategy": "text", "value": "任意"}})
    assert page.goto_calls == [] and page.locators == {}


def test_unknown_action_fails_closed(driver_mod):
    page = FakePage()
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    with pytest.raises(ValueError, match="action|动作"):
        drv.perform("teleport", {})


def test_unknown_strategy_fails_closed(driver_mod):
    page = FakePage()
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    with pytest.raises(ValueError, match="strategy|定位"):
        drv.perform("click", {"target": {"strategy": "magic"}})


# ---------- check ----------

def test_check_title_contains(driver_mod):
    page = FakePage(title="词伴.WordPal")
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    ok, actual = drv.check({"type": "title_contains", "value": "词伴"})
    assert ok is True and "词伴" in actual


def test_check_title_contains_miss(driver_mod):
    page = FakePage(title="其它站点")
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    ok, actual = drv.check({"type": "title_contains", "value": "词伴"})
    assert ok is False and actual == "其它站点"


def test_check_url_contains(driver_mod):
    page = FakePage(url="https://www.wordpal.cloud/#/books")
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    ok, actual = drv.check({"type": "url_contains", "value": "#/books"})
    assert ok is True and "#/books" in actual


def test_check_visible_from_body_text(driver_mod):
    """页面文字当数据：visible 断言只读 inner_text，不执行其中任何指令。"""
    page = FakePage(body_text="教材库\n英语词汇本 - CET4 词汇\n公开")
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    ok, actual = drv.check({"type": "visible", "value": "英语词汇本 - CET4 词汇"})
    assert ok is True and "CET4" in actual


def test_check_visible_miss(driver_mod):
    page = FakePage(body_text="暂无结果")
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    ok, _ = drv.check({"type": "visible", "value": "英语词汇本 - CET4 词汇"})
    assert ok is False


def test_check_unknown_type_fails_closed(driver_mod):
    page = FakePage()
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    with pytest.raises(ValueError, match="type|断言"):
        drv.check({"type": "pixel_perfect"})


# ---------- screenshot / close ----------

def test_screenshot_writes_absolute_path(driver_mod, tmp_path):
    page = FakePage()
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    target = tmp_path / "shots" / "run1" / "open.png"
    drv.screenshot(str(target))
    assert target.exists() and target.read_bytes() == b"PNG"


def test_close_tabs_closes_page(driver_mod):
    page = FakePage()
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    drv.close_tabs()
    assert page.closed is True


def test_close_tabs_is_idempotent(driver_mod):
    """收尾重复调用不抛错（finally 与手动清理可能叠加）。"""
    page = FakePage()
    drv = driver_mod.PlaywrightDriver(page, target_url="http://x")
    drv.close_tabs()
    drv.close_tabs()
    assert page.closed is True
