"""Demo exposure boundary, equivalent to a restrictive reverse-proxy route allowlist.

All allowed requests and lifespan events go unchanged to the genuine Gateway.
No authentication, run, approval, or tool business logic is implemented here.
"""
import re
from uuid import uuid4

from app.gateway.app import app as native_app
from starlette.datastructures import Headers
from deerflow.trace_context import normalize_trace_id, request_trace_context

from gateway_demo.events import emit

_ID = r"[0-9a-fA-F-]{36}"
_RULES = [
    ({"GET"}, r"/health(?:/ready)?"),
    ({"POST"}, r"/api/v1/auth/(?:initialize|register|login/local|logout)"),
    ({"GET"}, r"/api/v1/auth/me"),
    ({"GET", "POST"}, r"/api/threads"),
    ({"GET"}, rf"/api/threads/{_ID}(?:/state)?"),
    ({"GET", "POST"}, rf"/api/threads/{_ID}/runs"),
    ({"POST"}, rf"/api/threads/{_ID}/runs/wait"),
    ({"GET"}, rf"/api/threads/{_ID}/runs/{_ID}"),
    ({"POST"}, rf"/api/threads/{_ID}/runs/{_ID}/cancel"),
]


async def app(scope, receive, send):
    if scope["type"] == "websocket":
        await send({"type": "websocket.close", "code": 1008})
        return
    if scope["type"] == "http" and not any(scope["method"] in methods and re.fullmatch(pattern, scope["path"])
                                            for methods, pattern in _RULES):
        trace_id = normalize_trace_id(Headers(scope=scope).get("X-Trace-Id")) or uuid4().hex
        with request_trace_context(trace_id):
            emit("edge_denied")
        trace = trace_id.encode("ascii")
        await send({"type": "http.response.start", "status": 404,
                    "headers": [(b"content-type", b"application/json"), (b"x-trace-id", trace)]})
        await send({"type": "http.response.body", "body": b'{"detail":"Disabled in offline demo"}'})
        return
    await native_app(scope, receive, send)
