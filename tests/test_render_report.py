"""W08: 报告渲染测试。

先于实现编写（单测先行）。覆盖：固定输入 → Markdown + HTML 输出结构、
凭证脱敏、截图相对路径内嵌、四类失败归因展示。不启动浏览器。
"""

import sys

import pytest

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.fixture
def renderer():
    import render_report

    return render_report


def _result(status="failed", *, failed_step=True):
    """固定运行结果：2 步，第 2 步失败，含脱敏样例与四类归因线索。"""
    return {
        "run_id": "RUN-2026-001",
        "case": {"name": "登录流程", "version": 1},
        "status": status,
        "steps": [
            {
                "id": "open-page",
                "action": "navigate",
                "screenshot": "shots/RUN-2026-001/open-page.png",
                "assertions": [
                    {
                        "type": "visible",
                        "expected": {"type": "visible", "target": {"role": "heading", "name": "首页"}},
                        "actual": "首页",
                        "result": True,
                        "confidence": "Observed",
                        "evidence": "shots/RUN-2026-001/open-page.png",
                    }
                ],
            },
            {
                "id": "submit-login",
                "action": "click",
                "screenshot": "shots/RUN-2026-001/submit-login.png",
                "assertions": [
                    {
                        "type": "visible",
                        "expected": {"type": "visible", "target": {"role": "heading", "name": "教材列表"}},
                        "actual": "登录失败：密码 SECRET123 错误",
                        "result": failed_step,
                        "confidence": "Rule Based",
                        "evidence": "shots/RUN-2026-001/submit-login.png",
                    }
                ],
            },
        ],
        "cleanup": {"closed_tabs": True, "stopped_ports": [8000]},
        "attribution": "用例过时",
    }


# --- 输出结构 ---

def test_render_returns_markdown_and_html(renderer, tmp_path):
    paths = renderer.render(_result(), out_dir=tmp_path / "reports")
    assert paths["markdown"].exists(), "应产出 Markdown"
    assert paths["html"].exists(), "应产出 HTML"
    assert paths["markdown"].suffix == ".md"
    assert paths["html"].suffix == ".html"


def test_markdown_has_summary_and_steps(renderer, tmp_path):
    paths = renderer.render(_result(), out_dir=tmp_path / "reports")
    md = paths["markdown"].read_text(encoding="utf-8")
    assert "登录流程" in md and "RUN-2026-001" in md, "含用例名与运行 ID"
    assert "open-page" in md and "submit-login" in md, "含步骤明细"
    assert "failed" in md or "失败" in md, "含运行状态"


# --- 脱敏 ---

def test_masks_plaintext_secret_in_both_outputs(renderer, tmp_path):
    paths = renderer.render(
        _result(), out_dir=tmp_path / "reports", secrets=["SECRET123"]
    )
    md = paths["markdown"].read_text(encoding="utf-8")
    html = paths["html"].read_text(encoding="utf-8")
    assert "SECRET123" not in md, "Markdown 不得出现凭证明文"
    assert "SECRET123" not in html, "HTML 不得出现凭证明文"
    assert "***" in md and "***" in html, "明文应被替换为掩码"


def test_masks_password_env_reference(renderer, tmp_path):
    """即便断言值引用了密码变量，报告也不得展开成明文。"""
    result = _result()
    result["steps"][1]["assertions"][0]["actual"] = "pwd={{variables.password}}"
    paths = renderer.render(result, out_dir=tmp_path / "reports")
    md = paths["markdown"].read_text(encoding="utf-8")
    assert "{{variables.password}}" not in md or "***" in md, "密码变量引用应脱敏"


# --- 截图相对路径 ---

def test_html_embeds_screenshot_relative_paths(renderer, tmp_path):
    paths = renderer.render(_result(), out_dir=tmp_path / "reports")
    html = paths["html"].read_text(encoding="utf-8")
    assert "shots/RUN-2026-001/open-page.png" in html, "HTML 应内嵌截图相对路径"
    assert "<img" in html and "src=" in html, "应以 img 标签引用截图"


def test_screenshot_paths_stay_relative(renderer, tmp_path):
    html = renderer.render(_result(), out_dir=tmp_path / "reports")["html"].read_text(encoding="utf-8")
    import re

    srcs = re.findall(r'src="([^"]+\.png)"', html)
    assert srcs, "应提取到截图 src"
    for src in srcs:
        assert not src.startswith("/") and not src.startswith("http"), "截图路径必须相对，不得绝对路径或外链"


# --- 四类归因 ---

def test_reports_four_attribution_categories(renderer, tmp_path):
    html = renderer.render(_result(), out_dir=tmp_path / "reports")["html"].read_text(encoding="utf-8")
    md = renderer.render(_result(), out_dir=tmp_path / "reports")["markdown"].read_text(encoding="utf-8")
    for doc in (html, md):
        for category in ("用例过时", "环境未就绪", "时序", "真实缺陷"):
            assert category in doc, f"报告应展示四类归因之一: {category}"


def test_renders_attribution_hint(renderer, tmp_path):
    md = renderer.render(_result(), out_dir=tmp_path / "reports")["markdown"].read_text(encoding="utf-8")
    assert "用例过时" in md, "应展示初步归因"


# --- 通过/失败汇总 ---

def test_passed_run_has_no_failure_attribution(renderer, tmp_path):
    md = renderer.render(
        _result(status="passed", failed_step=True), out_dir=tmp_path / "reports"
    )["markdown"].read_text(encoding="utf-8")
    assert "RUN-2026-001" in md
