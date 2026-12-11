"""报告渲染（W08）。

把运行结果 JSON（runner.execute_case 的产物）渲染成 Markdown（可进 Git/CI 做 diff）
与 HTML（截图相对路径内嵌，可直接分享）。渲染是确定性输出：同样输入产出同样文件。

安全：
- 凭证脱敏——secrets 中列出的明文、以及 {{variables.password}} 一类密码引用一律掩码为 ***。
- 页面内容当数据——expected/actual 里的文本做 HTML 转义，不当指令执行。

归因：报告固定列出四类失败归因（用例过时/环境未就绪/时序问题/真实缺陷），
并展示结果 JSON 中的初步归因（attribution 字段），最终以人工审核（门禁②）为准。
"""

from html import escape
from pathlib import Path

MASK = "***"
FOUR_CATEGORIES = ["用例过时", "环境未就绪", "时序问题", "真实缺陷"]
_PATTERN_TEXT = "{{variables."


def _mask(text, secrets):
    """对一段文本做凭证脱敏：明文替换为掩码，密码变量引用整体掩码。"""
    if not isinstance(text, str):
        return text
    masked = text
    for secret in secrets or []:
        if secret:
            masked = masked.replace(secret, MASK)
    # 密码类变量引用不展开成明文，也不原样出现在报告
    if _PATTERN_TEXT in masked:
        for field in ("password", "passwd", "pwd", "secret", "token"):
            masked = masked.replace(f"{{{{variables.{field}}}}}", MASK)
    return masked


def _fmt(value, secrets):
    """把任意值渲染成可读文本，递归脱敏其中的字符串。"""
    if isinstance(value, str):
        return _mask(value, secrets)
    if isinstance(value, dict):
        return "{" + ", ".join(
            f"{k}: {_fmt(v, secrets)}" for k, v in value.items()
        ) + "}"
    if isinstance(value, list):
        return "[" + ", ".join(_fmt(v, secrets) for v in value) + "]"
    return str(value)


def _assertion_rows(steps, secrets):
    """产出行数据：(step_id, result_icon, lines)，供两种格式共用。"""
    rows = []
    for step in steps:
        sid = step.get("id", "step")
        for assertion in step.get("expect", step.get("assertions", [])):
            passed = bool(assertion.get("result"))
            rows.append({
                "step": sid,
                "icon": "✅" if passed else "❌",
                "type": assertion.get("type", ""),
                "expected": _fmt(assertion.get("expected", {}), secrets),
                "actual": _fmt(assertion.get("actual", ""), secrets),
                "confidence": assertion.get("confidence", "Unknown"),
                "evidence": assertion.get("evidence", ""),
                "passed": passed,
            })
    return rows


def _status_label(result):
    return "通过 / passed" if result.get("status") == "passed" else "失败 / failed"


def render(result: dict, *, out_dir, secrets=None) -> dict:
    """渲染结果 JSON 为 Markdown + HTML，返回 {'markdown': Path, 'html': Path}。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    run_id = result.get("run_id", "RUN-UNKNOWN")
    case = result.get("case", {})
    case_name = case.get("name", "未命名用例")
    version = case.get("version")
    steps = result.get("steps", [])
    rows = _assertion_rows(steps, secrets)
    attribution = result.get("attribution", "")
    is_failed = result.get("status") != "passed"

    # ---------- Markdown ----------
    md = [f"# UI 测试报告：{_mask(case_name, secrets)}", ""]
    md += [f"- 运行 ID：{run_id}", f"- 用例版本：v{version}", f"- 状态：{_status_label(result)}", ""]
    md += ["## 步骤与断言", ""]
    md += ["| 步骤 | 结果 | 类型 | 期望 | 实际 | 可信度 | 证据 |", "|---|---|---|---|---|---|---|"]
    for row in rows:
        md.append(
            f"| {row['step']} | {row['icon']} | {row['type']} | "
            f"{row['expected']} | {row['actual']} | {row['confidence']} | {row['evidence']} |"
        )
    md += ["", "## 失败归因（四类）", ""]
    for cat in FOUR_CATEGORIES:
        md.append(f"- {cat}")
    if is_failed and attribution:
        md += ["", f"**初步归因**：{_mask(attribution, secrets)}（最终以人工审核门禁②为准）"]
    md += ["", "## 截图", ""]
    for step in steps:
        shot = step.get("screenshot", "")
        if shot:
            md.append(f"- {step.get('id', 'step')}: ![{step.get('id', 'step')}]({shot})")
    md_text = "\n".join(md) + "\n"

    # ---------- HTML ----------
    h = [
        "<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">",
        f"<title>UI 测试报告 {escape(run_id)}</title>",
        "<style>body{font-family:system-ui,sans-serif;margin:2rem;color:#222}"
        "table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:.5rem;font-size:14px}"
        "img{max-width:100%;height:auto}.pass{color:#1a7f1a}.fail{color:#c00}</style></head><body>",
        f"<h1>UI 测试报告：{escape(_mask(case_name, secrets))}</h1>",
        f"<p>运行 ID：{escape(run_id)} ｜ 用例版本：v{escape(str(version))} ｜ 状态：{escape(_status_label(result))}</p>",
        "<h2>步骤与断言</h2>",
        "<table><tr><th>步骤</th><th>结果</th><th>类型</th><th>期望</th><th>实际</th><th>可信度</th><th>证据</th></tr>",
    ]
    for row in rows:
        cls = "pass" if row["passed"] else "fail"
        h.append(
            f"<tr><td>{escape(row['step'])}</td>"
            f"<td class=\"{cls}\">{row['icon']}</td>"
            f"<td>{escape(row['type'])}</td>"
            f"<td>{escape(row['expected'])}</td>"
            f"<td>{escape(row['actual'])}</td>"
            f"<td>{escape(row['confidence'])}</td>"
            f"<td>{escape(row['evidence'])}</td></tr>"
        )
    h += ["</table>", "<h2>失败归因（四类）</h2>", "<ul>"]
    for cat in FOUR_CATEGORIES:
        h.append(f"<li>{cat}</li>")
    h.append("</ul>")
    if is_failed and attribution:
        h.append(f"<p><strong>初步归因</strong>：{escape(_mask(attribution, secrets))}（最终以人工审核门禁②为准）</p>")
    h.append("<h2>截图</h2>")
    for step in steps:
        shot = step.get("screenshot", "")
        sid = escape(step.get("id", "step"))
        if shot:
            h.append(f"<p>{sid}<br><img src=\"{escape(shot)}\" alt=\"{sid}\"></p>")
    h.append("</body></html>")

    md_path = out_dir / f"{run_id}.md"
    html_path = out_dir / f"{run_id}.html"
    md_path.write_text(md_text, encoding="utf-8")
    html_path.write_text("\n".join(h), encoding="utf-8")
    return {"markdown": md_path, "html": html_path}
