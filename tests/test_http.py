"""HTTP layer: localhost guard, JSON-only writes, input validation."""

from __future__ import annotations

import http.client
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from memdial import app


@pytest.fixture()
def server(store, monkeypatch):
    monkeypatch.setenv("MEMORY_DIAL_DB", str(store))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def request(server, path, *, method="GET", body=None, headers=None):
    data = None
    hdrs = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(
        f"http://{server}{path}", data=data, headers=hdrs, method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def test_health_and_bootstrap(server):
    status, payload = request(server, "/api/health")
    assert status == 200 and payload["ok"] is True
    status, payload = request(server, "/api/bootstrap")
    assert status == 200
    assert payload["status"]["memories"] == 9


def test_ask_and_toggle_accept_json(server):
    status, payload = request(
        server,
        "/api/ask",
        method="POST",
        body={"question": "How should the export endpoint paginate large results?", "agent": "main"},
    )
    assert status == 200
    assert {m["id"] for m in payload["used"]} == {"m-ck-2-1", "m-ck-2-2"}

    # The string "false" must switch the memory off, not coerce to True.
    status, payload = request(
        server, "/api/toggle", method="POST", body={"id": "m-ck-2-1", "active": "false"}
    )
    assert status == 200
    assert payload["active"] is False
    assert payload["snapshot"]["status"]["active"] == 7


def test_lineage_endpoint_walks_variable_hops(server):
    status, payload = request(server, "/api/lineage?id=m-ck-2-1")
    assert status == 200
    assert payload["count"] == len(payload["nearby"]) == 3
    hops = {row["nearby_id"]: row["hops"] for row in payload["nearby"]}
    assert hops == {"m-ck-2-2": 2, "m-ck-1-1": 4, "m-ck-3-1": 4}
    assert payload["nearby"][0]["via_checkpoints"] == ["ck-2"]


def test_supersession_endpoint_returns_chain(server):
    status, payload = request(server, "/api/supersession?id=m-ck-1-1")
    assert status == 200
    assert payload["count"] == 1
    chain = payload["chains"][0]
    assert chain["chain"] == ["m-ck-2-1", "m-ck-1-1"]
    assert chain["hops"] == 1
    assert chain["older_active"] is False

    status, payload = request(server, "/api/supersession")
    assert status == 200 and payload["count"] == 1

    status, payload = request(server, "/api/lineage")
    assert status == 400 and "id is required" in payload["error"]


def test_unknown_memory_is_a_400(server):
    status, payload = request(
        server, "/api/toggle", method="POST", body={"id": "m-nope", "active": True}
    )
    assert status == 400
    assert "unknown memory" in payload["error"]


def test_query_path_cannot_escape(server):
    for name in ("C:x.cypher", "../ops.py.cypher", "nope.cypher", ""):
        status, payload = request(
            server, "/api/query", method="POST", body={"name": name, "params": {}}
        )
        assert status == 400, name


def test_writes_require_json_content_type(server):
    status, payload = request(
        server,
        "/api/toggle",
        method="POST",
        body={"id": "m-ck-2-1", "active": False},
        headers={"Content-Type": "text/plain"},
    )
    assert status == 415


def test_cross_site_origin_is_rejected(server):
    status, payload = request(
        server,
        "/api/toggle",
        method="POST",
        body={"id": "m-ck-2-1", "active": False},
        headers={"Origin": "http://evil.example"},
    )
    assert status == 403


def test_rebound_host_is_rejected(server):
    host, port = server.split(":")
    conn = http.client.HTTPConnection(host, int(port), timeout=10)
    try:
        conn.putrequest("GET", "/api/health", skip_host=True)
        conn.putheader("Host", "evil.example")
        conn.endheaders()
        response = conn.getresponse()
        assert response.status == 403
    finally:
        conn.close()
