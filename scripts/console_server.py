"""HTML 控制台的本地 HTTP server（只绑 127.0.0.1，不暴露公网）。

薄封装：把 HTTP 路由转给 console_api 纯函数，JSON 化结果。
业务逻辑与门禁校验全在 console_api / 现有门禁函数里，本文件不含业务判断。
执行操作（run）放后台线程，避免 Playwright 阻塞导致请求超时。

启动：python scripts/console_server.py  →  浏览器打开 http://127.0.0.1:<port>/
"""

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import console_api

ROOT = Path(__file__).resolve().parent.parent
CASES = ROOT / "cases"
REPORTS = ROOT / "reports"
CONSOLE = ROOT / "assets" / "console"

# 后台执行状态
_RUN = {"running": False, "last": None, "error": None}
_RUN_LOCK = threading.Lock()


def _json(obj, status=200):
    return status, json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")


def _start_run(run_id=None):
    """后台启动一轮回归；重复调用时若已在跑则拒绝。"""
    with _RUN_LOCK:
        if _RUN["running"]:
            return False
        _RUN["running"] = True
        _RUN["error"] = None
    import run_regression

    def worker():
        try:
            summary = console_api.run_cases(
                CASES, REPORTS,
                driver_factory=run_regression._playwright_driver_factory,
                run_id=run_id,
            )
            with _RUN_LOCK:
                _RUN["last"] = summary
        except Exception as e:
            with _RUN_LOCK:
                _RUN["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        finally:
            with _RUN_LOCK:
                _RUN["running"] = False

    threading.Thread(target=worker, daemon=True).start()
    return True


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _handle_error(self, e):
        if isinstance(e, FileNotFoundError):
            self._send(*_json({"error": str(e)}, 404))
        elif isinstance(e, ValueError):
            self._send(*_json({"error": str(e)}, 400))
        else:
            self._send(*_json({"error": f"{type(e).__name__}: {str(e)[:300]}"}, 500))

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)
        try:
            if path in ("/", "/index.html"):
                page = CONSOLE / "index.html"
                if not page.exists():
                    self._send(*_json({"error": "控制台页面不存在"}, 404))
                    return
                self._send(200, page.read_bytes(), "text/html; charset=utf-8")
                return
            if path == "/api/workflow":
                self._send(*_json(console_api.workflow_status(CASES)))
            elif path == "/api/cases":
                self._send(*_json(console_api.list_cases(CASES)))
            elif path == "/api/reports":
                self._send(*_json(console_api.list_reports(REPORTS)))
            elif path == "/api/case":
                f = qs.get("file", [""])[0]
                self._send(*_json(console_api.get_case(CASES, f)))
            elif path == "/api/report":
                rid = qs.get("run_id", [""])[0]
                self._send(*_json(console_api.get_report(REPORTS, rid)))
            elif path == "/api/run/status":
                with _RUN_LOCK:
                    state = dict(_RUN)
                self._send(*_json(state))
            else:
                self._send(*_json({"error": "未知路径"}, 404))
        except Exception as e:
            self._handle_error(e)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            self._send(*_json({"error": "请求体不是合法 JSON"}, 400))
            return
        try:
            if path == "/api/release":
                result = console_api.release_case(
                    CASES, REPORTS,
                    data.get("file", ""), data.get("run_id", ""),
                    reviewer=data.get("reviewer", ""),
                )
                self._send(*_json(result))
            elif path == "/api/solidify":
                result = console_api.solidify_case(
                    CASES, data.get("file", ""),
                    resolutions=data.get("resolutions"),
                    authorizations=data.get("authorizations"),
                )
                self._send(*_json(result))
            elif path == "/api/run":
                started = _start_run(data.get("run_id"))
                self._send(*_json({"started": started,
                                   "message": "已启动" if started else "已有回归在运行"}))
            else:
                self._send(*_json({"error": "未知路径"}, 404))
        except Exception as e:
            self._handle_error(e)

    def log_message(self, fmt, *args):
        # 精简日志，避免刷屏
        pass


def main():
    ap = argparse.ArgumentParser(description="uiflow HTML 控制台本地服务")
    ap.add_argument("--host", default="127.0.0.1", help="只绑本机，默认 127.0.0.1")
    ap.add_argument("--port", type=int, default=8765, help="端口，默认 8765")
    args = ap.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"uiflow 控制台已启动: http://{args.host}:{args.port}/")
    print("按 Ctrl+C 停止服务")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        print("服务已停止")


if __name__ == "__main__":
    main()
