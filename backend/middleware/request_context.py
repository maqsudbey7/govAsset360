"""Request ID, structured access log and baseline security headers."""

import json
import logging
import time
import uuid

from fastapi import Request

from utils.context import request_meta

log = logging.getLogger("govasset.access")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        meta = request_meta.get()
        if meta:
            entry["request_id"] = meta["request_id"]
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger("govasset")
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    root.propagate = False


async def request_context(request: Request, call_next):
    request_id = str(uuid.uuid4())
    token = request_meta.set(
        {
            "request_id": request_id,
            "ip": request.client.host if request.client else None,
            "user_agent": request.headers.get("user-agent", "")[:300],
        }
    )
    started = time.perf_counter()
    try:
        response = await call_next(request)
        log.info(
            "request",
            extra={
                "fields": {
                    "method": request.method,
                    "path": request.url.path,  # never the query string: it may carry tokens
                    "status": response.status_code,
                    "ms": round((time.perf_counter() - started) * 1000, 1),
                }
            },
        )
    finally:
        request_meta.reset(token)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response
