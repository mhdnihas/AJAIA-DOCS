"""Vercel serverless entrypoint.

vercel.json rewrites /api/<rest> -> /api/index?__path=<rest>. Vercel then
invokes this function with scope path "/api/index", so this thin ASGI
wrapper restores the original path before FastAPI routes the request.
"""

from urllib.parse import parse_qsl, urlencode

from app.main import app as fastapi_app

PATH_PARAM = "__path"


async def app(scope, receive, send):
    if scope["type"] == "http" and scope.get("path") in ("/api/index", "/api/index.py"):
        query = parse_qsl(scope.get("query_string", b"").decode(), keep_blank_values=True)
        original = next((v for k, v in query if k == PATH_PARAM), None)
        if original is not None:
            path = "/api/" + original.lstrip("/")
            rest = urlencode([(k, v) for k, v in query if k != PATH_PARAM])
            scope = {**scope, "path": path, "raw_path": path.encode(), "query_string": rest.encode()}
    await fastapi_app(scope, receive, send)
