"""Standard-library HTTP server providing a local Web UI and JSON API."""

from __future__ import annotations

import json
import os
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from .engine import CalculatorEngine
from .errors import CalculatorError
from .operations import format_decimal, validate_precision

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_BODY_BYTES = 16 * 1024

_STATIC_FILES: dict[str, tuple[str, str]] = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}

_SECURITY_HEADERS: tuple[tuple[str, str], ...] = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    (
        "Content-Security-Policy",
        "default-src 'self'; style-src 'self'; script-src 'self'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
    ),
)


class _PayloadTooLargeError(Exception):
    """Raised when an incoming HTTP body exceeds MAX_BODY_BYTES."""


class _InvalidRequestError(Exception):
    """Raised when an incoming HTTP request has malformed headers or JSON."""


class CalculatorWebState:
    """Thread-safe state wrapper around CalculatorEngine for the HTTP server."""

    def __init__(self, engine: CalculatorEngine | None = None) -> None:
        self._engine = engine or CalculatorEngine()
        self._lock = threading.Lock()

    def snapshot(self) -> dict[str, Any]:
        """Return a thread-safe snapshot of precision, last_result, and history."""
        with self._lock:
            return self._snapshot_unlocked()

    def evaluate(self, expression: str, precision: int | None = None) -> tuple[bool, dict[str, Any]]:
        """Evaluate expression with optional precision update and return (ok, payload)."""
        with self._lock:
            if precision is not None:
                self._engine.set_precision(precision)

            try:
                result = self._engine.evaluate(expression)
                formatted = format_decimal(result)
            except CalculatorError as exc:
                payload = self._snapshot_unlocked()
                payload["expression"] = expression
                payload["error"] = str(exc)
                return False, payload

            payload = self._snapshot_unlocked()
            payload["expression"] = expression
            payload["result"] = formatted
            return True, payload

    def clear_history(self) -> dict[str, Any]:
        """Clear saved history while keeping last_result."""
        with self._lock:
            self._engine.clear_history()
            payload = self._snapshot_unlocked()
            payload["status"] = "cleared"
            return payload

    def reset(self) -> dict[str, Any]:
        """Clear saved history and last_result."""
        with self._lock:
            self._engine.reset()
            payload = self._snapshot_unlocked()
            payload["status"] = "reset"
            return payload

    def _snapshot_unlocked(self) -> dict[str, Any]:
        last_result = (
            format_decimal(self._engine.last_result)
            if self._engine.last_result is not None
            else None
        )
        history = [
            {"expression": entry.expression, "result": entry.formatted_result}
            for entry in self._engine.history
        ]
        return {
            "precision": self._engine.precision,
            "last_result": last_result,
            "history": history,
        }


class CalculatorHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer carrying shared CalculatorWebState and logging options."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        state: CalculatorWebState,
        *,
        quiet: bool = False,
    ) -> None:
        self.state = state
        self.quiet = quiet
        super().__init__(server_address, CalculatorRequestHandler)


class CalculatorRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler serving static Web UI assets and calculator JSON API."""

    server: CalculatorHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if not self.server.quiet:
            super().log_message(format, *args)

    def do_GET(self) -> None:
        path = self._clean_path()
        if path in _STATIC_FILES:
            filename, content_type = _STATIC_FILES[path]
            self._serve_static_file(filename, content_type)
            return

        if path == "/api/history":
            self._send_json(HTTPStatus.OK, self.server.state.snapshot())
            return

        if path in ("/api/evaluate", "/api/clear", "/api/reset"):
            self._send_method_not_allowed("POST")
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def do_POST(self) -> None:
        path = self._clean_path()
        if path in _STATIC_FILES or path == "/api/history":
            self._send_method_not_allowed("GET")
            return

        if path == "/api/evaluate":
            self._handle_evaluate()
            return

        if path == "/api/clear":
            try:
                self._drain_limited_body()
            except _PayloadTooLargeError as exc:
                self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
                return
            except _InvalidRequestError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, self.server.state.clear_history())
            return

        if path == "/api/reset":
            try:
                self._drain_limited_body()
            except _PayloadTooLargeError as exc:
                self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
                return
            except _InvalidRequestError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, self.server.state.reset())
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def do_PUT(self) -> None:
        self._reject_unsupported_method()

    def do_DELETE(self) -> None:
        self._reject_unsupported_method()

    def do_PATCH(self) -> None:
        self._reject_unsupported_method()

    def do_OPTIONS(self) -> None:
        self._reject_unsupported_method()

    def _reject_unsupported_method(self) -> None:
        path = self._clean_path()
        if path in _STATIC_FILES or path == "/api/history":
            self._send_method_not_allowed("GET")
        elif path in ("/api/evaluate", "/api/clear", "/api/reset"):
            self._send_method_not_allowed("POST")
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})

    def _clean_path(self) -> str:
        parsed = urlparse(self.path)
        return unquote(parsed.path)

    def _handle_evaluate(self) -> None:
        try:
            data = self._read_json_body()
        except _PayloadTooLargeError as exc:
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": str(exc)})
            return
        except _InvalidRequestError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        expression = data.get("expression")
        if not isinstance(expression, str):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Field 'expression' must be a string."})
            return

        precision_raw = data.get("precision")
        precision: int | None = None
        if precision_raw is not None:
            try:
                precision = validate_precision(precision_raw)
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

        ok, payload = self.server.state.evaluate(expression, precision=precision)
        status = HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST
        self._send_json(status, payload)

    def _drain_limited_body(self) -> bytes:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            return b""
        try:
            content_length = int(raw_len)
        except ValueError as exc:
            raise _InvalidRequestError("Invalid Content-Length header.") from exc

        if content_length < 0:
            raise _InvalidRequestError("Negative Content-Length header is not allowed.")
        if content_length > MAX_BODY_BYTES:
            raise _PayloadTooLargeError(f"Request body exceeds {MAX_BODY_BYTES} bytes limit.")
        if content_length == 0:
            return b""
        return self.rfile.read(content_length)

    def _read_json_body(self) -> dict[str, Any]:
        raw_bytes = self._drain_limited_body()
        if not raw_bytes:
            raise _InvalidRequestError("Request body must be a JSON object.")
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise _InvalidRequestError("Invalid JSON request body.") from exc
        if not isinstance(parsed, dict):
            raise _InvalidRequestError("JSON request body must be an object.")
        return parsed

    def _serve_static_file(self, filename: str, content_type: str) -> None:
        static_root = STATIC_DIR.resolve()
        target = (static_root / filename).resolve()
        if not target.is_relative_to(static_root) or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Static asset not found."})
            return

        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self._write_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _send_method_not_allowed(self, allow: str) -> None:
        self._send_json(
            HTTPStatus.METHOD_NOT_ALLOWED,
            {"error": "Method not allowed."},
            extra_headers=(("Allow", allow),),
        )

    def _send_json(
        self,
        status: HTTPStatus,
        payload: dict[str, Any],
        *,
        extra_headers: tuple[tuple[str, str], ...] = (),
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for header, value in extra_headers:
            self.send_header(header, value)
        self._write_security_headers()
        self.end_headers()
        self.wfile.write(body)

    def _write_security_headers(self) -> None:
        for header, value in _SECURITY_HEADERS:
            self.send_header(header, value)


def create_server(
    engine: CalculatorEngine | None = None,
    *,
    host: str = "127.0.0.1",
    port: int = 8000,
    quiet: bool = False,
) -> CalculatorHTTPServer:
    """Create a configured CalculatorHTTPServer bound to host and port."""
    state = CalculatorWebState(engine)
    return CalculatorHTTPServer((host, port), state, quiet=quiet)


def _has_graphical_environment() -> bool:
    """Return True when a desktop session is likely available to open a browser."""
    if sys.platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def run_web_ui(
    engine: CalculatorEngine | None = None,
    *,
    port: int = 8000,
    open_browser: bool = True,
    quiet: bool = False,
) -> int:
    """Start the local Web UI server and block until interrupted."""
    if isinstance(port, bool) or not isinstance(port, int) or port < 0 or port > 65535:
        print("Error: Port must be an integer between 0 and 65535.", file=sys.stderr)
        return 2

    try:
        server = create_server(engine, port=port, quiet=quiet)
    except OSError as exc:
        print(f"Error: Could not start web server on 127.0.0.1:{port}: {exc}", file=sys.stderr)
        return 1

    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}"
    print(f"Calculator Web UI running at {url} (Press Ctrl+C to stop)", flush=True)

    if open_browser and _has_graphical_environment():
        try:
            webbrowser.open(url)
        except Exception:
            pass

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Web UI server.")
    finally:
        server.server_close()
    return 0
