"""Memory Dial browser UI and local JSON API.

One process, one store. The UI is plain HTML/CSS/JS served from ui/; every
write goes through the same operations the MCP server reads.

Two front doors share one dispatch core: the stdlib HTTP server below
(`python -m memdial.app`, localhost only) and `application`, a WSGI callable
used by the Vercel deployment (see index.py at the repo root).

Run:
    python -m memdial.app --open
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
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


def _json(payload: dict, status: int = 200) -> tuple[int, str, bytes]:
    body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    return status, "application/json; charset=utf-8", body


def _file(path: Path, content_type: str) -> tuple[int, str, bytes]:
    if not path.exists():
        return _json({"error": f"not found: {path.name}"}, 404)
    return 200, content_type, path.read_bytes()


def _host_ok(headers: dict, port: int | None = None) -> bool:
    """Reject DNS rebinding and cross-site writes.

    Locally the UI is a loopback app: Host must be loopback and a
    browser-sent Origin must match it, so a random web page cannot POST to
    the local server (CSRF) or read it through a rebound hostname. On
    Vercel (VERCEL=1) the host is the public deployment domain instead, so
    any host is accepted but browser writes must be same-origin.
    """
    host = (headers.get("host") or "").strip().lower()
    origin = (headers.get("origin") or "").strip().lower()
    if not host:
        return False
    if os.environ.get("VERCEL"):
        if origin:
            return origin in (f"https://{host}", f"http://{host}")
        return True
    hosts = {"127.0.0.1", "localhost", "[::1]"}
    if port:
        hosts |= {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
    if host not in hosts:
        return False
    if origin:
        return origin in {f"http://{value}" for value in hosts}
    return True


def _parse_body(body: bytes) -> dict:
    if not body:
        return {}
    try:
        value = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("body must be a JSON object")
    return value


def dispatch(
    method: str, raw_path: str, headers: dict, body: bytes = b"", port: int | None = None
) -> tuple[int, str, bytes]:
    """Route one request. Returns (status, content_type, body_bytes)."""
    parsed = urlparse(raw_path)
    path = parsed.path
    if not _host_ok(headers, port):
        return _json({"error": "forbidden host or origin"}, 403)
    try:
        if method == "GET":
            return _dispatch_get(path, parsed.query)
        if method == "POST":
            return _dispatch_post(path, headers, body)
        return _json({"error": "method not allowed"}, 405)
    except (ValueError, KeyError) as exc:
        return _json({"error": error_text(exc)}, 400)
    except Exception as exc:  # keep the UI readable when Relate rejects a query
        return _json({"error": str(exc)}, 500)


def _dispatch_get(path: str, query: str) -> tuple[int, str, bytes]:
    if path in ("/", "/index.html"):
        return _file(db.UI_DIR / "index.html", STATIC["index.html"])
    if path.startswith("/static/"):
        name = path.removeprefix("/static/")
        if name not in STATIC:
            return _json({"error": "unknown static file"}, 404)
        return _file(db.UI_DIR / name, STATIC[name])

    if path == "/api/health":
        return _json({"ok": True, "store": str(db.store_path())})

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
        return _json(payload)

    if path == "/api/events":
        with LOCK:
            conn = db.connect(read_only=True)
            try:
                return _json(
                    {
                        "events": ops.events(conn, 25),
                        "reset_report": ops.reset_report(conn),
                    }
                )
            finally:
                conn.close()

    if path == "/api/time":
        at = parse_qs(query).get("at", [""])[0]
        with LOCK:
            conn = db.connect(read_only=True)
            try:
                return _json({"at": at, "memories": ops.time_travel(conn, at)})
            finally:
                conn.close()

    if path == "/api/why":
        sha = parse_qs(query).get("sha", [""])[0]
        with LOCK:
            conn = db.connect(read_only=True)
            try:
                return _json(ops.why_commit(conn, sha))
            finally:
                conn.close()

    if path == "/api/lineage":
        memory_id = parse_qs(query).get("id", [""])[0].strip()
        if not memory_id:
            raise ValueError("id is required")
        with LOCK:
            conn = db.connect(read_only=True)
            try:
                rows = ops.memory_lineage(conn, memory_id)
            finally:
                conn.close()
        return _json({"id": memory_id, "nearby": rows, "count": len(rows)})

    if path == "/api/supersession":
        memory_id = parse_qs(query).get("id", [""])[0].strip() or None
        with LOCK:
            conn = db.connect(read_only=True)
            try:
                rows = ops.supersession_chain(conn, memory_id)
            finally:
                conn.close()
        return _json({"id": memory_id, "chains": rows, "count": len(rows)})

    return _json({"error": "not found"}, 404)


def _dispatch_post(path: str, headers: dict, body: bytes) -> tuple[int, str, bytes]:
    content_type = (headers.get("content-type") or "").split(";")[0].strip().lower()
    if content_type != "application/json":
        return _json({"error": "Content-Type must be application/json"}, 415)
    payload = _parse_body(body)

    if path == "/api/ask":
        question = str(payload.get("question", "")).strip()
        agent = str(payload.get("agent", "main"))
        if not question:
            raise ValueError("question is required")
        with LOCK:
            conn = db.connect(read_only=True)
            try:
                result = ask.answer(conn, question, agent)
            finally:
                conn.close()
        return _json(result)

    if path == "/api/compare":
        question = str(payload.get("question", "")).strip()
        agent = str(payload.get("agent", "main"))
        memory_id = payload.get("memory_id") or None
        if not question:
            raise ValueError("question is required")
        with LOCK:
            conn = db.connect(read_only=True)
            try:
                result = ask.compare(conn, question, agent, memory_id)
            finally:
                conn.close()
        return _json(result)

    if path == "/api/toggle":
        memory_id = str(payload.get("id", ""))
        if not memory_id:
            raise ValueError("id is required")
        active = as_bool(payload.get("active"))
        with LOCK:
            conn = db.connect()
            try:
                result = ops.toggle(conn, memory_id, active)
                result["snapshot"] = snapshot(conn)
            finally:
                conn.close()
        return _json(result)

    if path == "/api/reset":
        with LOCK:
            conn = db.connect()
            try:
                result = ops.reset_all(conn)
                result["snapshot"] = snapshot(conn)
            finally:
                conn.close()
        return _json(result)

    if path == "/api/restore":
        ids = payload.get("ids") or []
        if not isinstance(ids, list):
            raise ValueError("ids must be a list")
        with LOCK:
            conn = db.connect()
            try:
                result = ops.restore(conn, [str(i) for i in ids])
                result["snapshot"] = snapshot(conn)
            finally:
                conn.close()
        return _json(result)

    if path == "/api/query":
        name = str(payload.get("name", ""))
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
        params = payload.get("params") or {}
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
        return _json({"name": name, "rows": rows, "count": len(rows)})

    return _json({"error": "not found"}, 404)


class Handler(BaseHTTPRequestHandler):
    server_version = "MemoryDial/0.1"

    def log_message(self, fmt: str, *args) -> None:
        print(f"[ui] {self.address_string()} {fmt % args}")

    def _serve(self) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        body = self.rfile.read(length) if length > 0 else b""
        headers = {key.lower(): value for key, value in self.headers.items()}
        status, content_type, payload = dispatch(
            self.command,
            self.path,
            headers,
            body,
            port=self.server.server_address[1],
        )
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    do_GET = _serve  # noqa: N802
    do_POST = _serve  # noqa: N802


def application(environ, start_response):
    """WSGI entrypoint used by the Vercel deployment (see root index.py)."""
    headers = {}
    for key, value in environ.items():
        if key.startswith("HTTP_"):
            headers[key[5:].replace("_", "-").lower()] = value
    if environ.get("CONTENT_TYPE"):
        headers["content-type"] = environ["CONTENT_TYPE"]
    if environ.get("HTTP_HOST"):
        headers.setdefault("host", environ["HTTP_HOST"])

    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except (TypeError, ValueError):
        length = 0
    body = environ["wsgi.input"].read(length) if length > 0 else b""

    raw_path = environ.get("PATH_INFO") or "/"
    if environ.get("QUERY_STRING"):
        raw_path += "?" + environ["QUERY_STRING"]

    status, content_type, payload = dispatch(
        environ.get("REQUEST_METHOD", "GET"), raw_path, headers, body
    )
    reason = http.client.responses.get(status, "")
    start_response(
        f"{status} {reason}",
        [
            ("Content-Type", content_type),
            ("Content-Length", str(len(payload))),
            ("Cache-Control", "no-store"),
        ],
    )
    return [payload]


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
