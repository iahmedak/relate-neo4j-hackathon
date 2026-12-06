"""Memory Dial browser UI and local JSON API.

One process, one store. The UI is plain HTML/CSS/JS served from ui/; every
write goes through the same operations the MCP server reads.

Run:
    python -m memdial.app --open
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import ask, db, ops

LOCK = threading.RLock()
STATIC = {
    "index.html": "text/html; charset=utf-8",
    "styles.css": "text/css; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
    "favicon.svg": "image/svg+xml",
}


def as_bool(value) -> bool:
    """Parse a JSON boolean without bool('false') == True surprises."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def error_text(exc: Exception) -> str:
    """KeyError's str() adds quotes; show the message instead."""
    if isinstance(exc, KeyError) and exc.args:
        return str(exc.args[0])
    return str(exc)


def snapshot(conn) -> dict:
    return {
        "status": ops.status(conn),
        "graph": ops.graph(conn),
        "memories": ops.all_memories(conn),
        "sessions": ops.sessions(conn),
        "events": ops.events(conn, 10),
        "reset_report": ops.reset_report(conn),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "MemoryDial/0.1"

    def log_message(self, fmt: str, *args) -> None:
        print(f"[ui] {self.address_string()} {fmt % args}")

    def _host_ok(self) -> bool:
        """Reject DNS rebinding and cross-site writes.

        The UI is a localhost app: Host must be loopback, and a browser-sent
        Origin must match it. Without this a random web page could POST to the
        local server (CSRF) or read it through a rebound hostname.
        """
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
        hosts |= {"127.0.0.1", "localhost", "[::1]"}
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in hosts:
            return False
        origin = (self.headers.get("Origin") or "").strip().lower()
        if origin:
            allowed = {f"http://{value}" for value in hosts}
            if origin not in allowed:
                return False
        return True

    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self._json({"error": f"not found: {path.name}"}, 404)
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            value = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise ValueError("body must be a JSON object")
        return value

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if not self._host_ok():
            self._json({"error": "forbidden host or origin"}, 403)
            return
        try:
            if path in ("/", "/index.html"):
                self._file(db.UI_DIR / "index.html", STATIC["index.html"])
                return
            if path.startswith("/static/"):
                name = path.removeprefix("/static/")
                if name not in STATIC:
                    self._json({"error": "unknown static file"}, 404)
                    return
                self._file(db.UI_DIR / name, STATIC[name])
                return

            if path == "/api/health":
                self._json({"ok": True, "store": str(db.store_path())})
                return

            if path == "/api/bootstrap":
                with LOCK:
                    conn = db.connect(read_only=True)
                    try:
                        payload = snapshot(conn)
                        payload["agents"] = ops.agents(conn)
                        payload["suggestions"] = ask.suggestions()
                        payload["store"] = {
                            "path": str(
                                db.store_path().relative_to(db.ROOT)
                                if db.store_path().is_relative_to(db.ROOT)
                                else db.store_path()
                            ),
                            "mode": "single file",
                            "bytes": db.store_path().stat().st_size,
                        }
                    finally:
                        conn.close()
                self._json(payload)
                return

            if path == "/api/events":
                with LOCK:
                    conn = db.connect(read_only=True)
                    try:
                        self._json(
                            {
                                "events": ops.events(conn, 25),
                                "reset_report": ops.reset_report(conn),
                            }
                        )
                    finally:
                        conn.close()
                return

            if path == "/api/time":
                at = parse_qs(parsed.query).get("at", [""])[0]
                with LOCK:
                    conn = db.connect(read_only=True)
                    try:
                        self._json({"at": at, "memories": ops.time_travel(conn, at)})
                    finally:
                        conn.close()
                return

            if path == "/api/why":
                sha = parse_qs(parsed.query).get("sha", [""])[0]
                with LOCK:
                    conn = db.connect(read_only=True)
                    try:
                        self._json(ops.why_commit(conn, sha))
                    finally:
                        conn.close()
                return

            self._json({"error": "not found"}, 404)
        except (ValueError, KeyError) as exc:
            self._json({"error": error_text(exc)}, 400)
        except Exception as exc:  # keep the UI readable when Relate rejects a query
            self._json({"error": str(exc)}, 500)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if not self._host_ok():
            self._json({"error": "forbidden host or origin"}, 403)
            return
        content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if content_type != "application/json":
            self._json({"error": "Content-Type must be application/json"}, 415)
            return
        try:
            body = self._body()
            if path == "/api/ask":
                question = str(body.get("question", "")).strip()
                agent = str(body.get("agent", "main"))
                if not question:
                    raise ValueError("question is required")
                with LOCK:
                    conn = db.connect(read_only=True)
                    try:
                        result = ask.answer(conn, question, agent)
                    finally:
                        conn.close()
                self._json(result)
                return

            if path == "/api/compare":
                question = str(body.get("question", "")).strip()
                agent = str(body.get("agent", "main"))
                memory_id = body.get("memory_id") or None
                if not question:
                    raise ValueError("question is required")
                with LOCK:
                    conn = db.connect(read_only=True)
                    try:
                        result = ask.compare(conn, question, agent, memory_id)
                    finally:
                        conn.close()
                self._json(result)
                return

            if path == "/api/toggle":
                memory_id = str(body.get("id", ""))
                if not memory_id:
                    raise ValueError("id is required")
                active = as_bool(body.get("active"))
                with LOCK:
                    conn = db.connect()
                    try:
                        result = ops.toggle(conn, memory_id, active)
                        result["snapshot"] = snapshot(conn)
                    finally:
                        conn.close()
                self._json(result)
                return

            if path == "/api/reset":
                with LOCK:
                    conn = db.connect()
                    try:
                        result = ops.reset_all(conn)
                        result["snapshot"] = snapshot(conn)
                    finally:
                        conn.close()
                self._json(result)
                return

            if path == "/api/restore":
                ids = body.get("ids") or []
                if not isinstance(ids, list):
                    raise ValueError("ids must be a list")
                with LOCK:
                    conn = db.connect()
                    try:
                        result = ops.restore(conn, [str(i) for i in ids])
                        result["snapshot"] = snapshot(conn)
                    finally:
                        conn.close()
                self._json(result)
                return

            if path == "/api/query":
                name = str(body.get("name", ""))
                if (
                    not name
                    or ":" in name
                    or "/" in name
                    or "\\" in name
                    or not name.endswith(".cypher")
                ):
                    raise ValueError("name must be a query file")
                query_path = (db.QUERY_DIR / name).resolve()
                if query_path.parent != db.QUERY_DIR.resolve() or not query_path.is_file():
                    raise ValueError(f"unknown query: {name}")
                params = body.get("params") or {}
                if not isinstance(params, dict):
                    raise ValueError("params must be an object")
                with LOCK:
                    conn = db.connect(read_only=True)
                    try:
                        rows = [
                            row.data()
                            for row in conn.execute(
                                query_path.read_text(encoding="utf-8"), params
                            )
                        ]
                    finally:
                        conn.close()
                self._json({"name": name, "rows": rows, "count": len(rows)})
                return

            self._json({"error": "not found"}, 404)
        except (ValueError, KeyError) as exc:
            self._json({"error": str(exc)}, 400)
        except Exception as exc:
            self._json({"error": str(exc)}, 500)


def main() -> int:
    parser = argparse.ArgumentParser(description="Memory Dial UI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="open the browser")
    args = parser.parse_args()

    if not db.store_path().exists():
        raise SystemExit(
            f"missing store {db.store_path()}; run: python scripts/build_store.py"
        )

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    url = f"http://{args.host}:{args.port}"
    print(f"Memory Dial  {url}")
    print(f"Store:       {db.store_path()} (single file)")
    print("MCP:         python -m memdial.mcp_server")
    if args.open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
