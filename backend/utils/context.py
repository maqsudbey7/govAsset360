from contextvars import ContextVar

# Set per request by the logging middleware; read by audit and log records.
request_meta: ContextVar[dict | None] = ContextVar("request_meta", default=None)
