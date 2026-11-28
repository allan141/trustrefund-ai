"""Content-free request and dependency telemetry."""

import inspect
import json
import logging
import os
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import wraps
from time import perf_counter
from uuid import uuid4

from langchain_core.callbacks import BaseCallbackHandler
from starlette.responses import JSONResponse

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
logger = logging.getLogger("trustrefund.telemetry")
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.setLevel(logging.INFO)
logger.propagate = False


def emit(event, operation, outcome, **fields):
    logger.info("%s", json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(), "request_id": request_id.get(),
        "event": event, "operation": operation, "outcome": outcome, **fields,
    }, separators=(",", ":")))


@contextmanager
def span(kind, operation):
    start = perf_counter()
    outcome = "ok"
    try:
        yield
    except BaseException:
        outcome = "error"
        raise
    finally:
        emit(kind, operation, outcome, duration_ms=round((perf_counter() - start) * 1000, 3))


def measured(kind, operation):
    def decorate(fn):
        if inspect.iscoroutinefunction(fn):
            @wraps(fn)
            async def asynchronous(*args, **kwargs):
                with span(kind, operation):
                    return await fn(*args, **kwargs)
            return asynchronous

        @wraps(fn)
        def synchronous(*args, **kwargs):
            with span(kind, operation):
                return fn(*args, **kwargs)
        return synchronous
    return decorate


class RequestTelemetry:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        correlation = uuid4().hex
        context = request_id.set(correlation)
        started = perf_counter()
        status = None

        async def correlated(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message = {**message, "headers": [
                    *message.get("headers", []), (b"x-request-id", correlation.encode("ascii")),
                ]}
            await send(message)

        try:
            await self.app(scope, receive, correlated)
        except Exception:
            if status is None:
                await JSONResponse({"detail": "Service unavailable."}, status_code=500)(
                    scope, receive, correlated,
                )
            # Transport failures after response start cannot be replaced.
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            status = status or 500
            emit("request", route, "error" if status >= 500 else "complete",
                 status=status, worker_pid=os.getpid(), duration_ms=round((perf_counter() - started) * 1000, 3))
            request_id.reset(context)


def token_cost(input_count, output_count):
    try:
        rates = [Decimal(os.environ[name]) for name in (
            "TRUSTREFUND_MODEL_INPUT_USD_PER_MILLION", "TRUSTREFUND_MODEL_OUTPUT_USD_PER_MILLION",
        )]
        if not all(rate.is_finite() and 0 <= rate <= 10000 for rate in rates):
            return None
        return str((input_count * rates[0] + output_count * rates[1]) / 1_000_000)
    except (KeyError, InvalidOperation):
        return None


class ModelTelemetry(BaseCallbackHandler):
    def __init__(self):
        self.started = {}

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        self.started[run_id] = perf_counter()

    def on_llm_end(self, response, *, run_id, **kwargs):
        usage = [getattr(getattr(generation, "message", None), "usage_metadata", None)
                 for group in response.generations for generation in group[:1]]
        valid = [item for item in usage if isinstance(item, dict)
                 and all(type(item.get(key)) is int and item[key] >= 0 for key in ("input_tokens", "output_tokens"))]
        fields = {"input_tokens": None, "output_tokens": None, "estimated_cost_usd": None}
        if valid:
            inputs = sum(item["input_tokens"] for item in valid)
            outputs = sum(item["output_tokens"] for item in valid)
            fields = {"input_tokens": inputs, "output_tokens": outputs, "estimated_cost_usd": token_cost(inputs, outputs)}
        self.finish(run_id, "ok", **fields)

    def on_llm_error(self, error, *, run_id, **kwargs):
        self.finish(run_id, "error")

    def finish(self, run_id, outcome, **fields):
        started = self.started.pop(run_id, None)
        if started is not None:
            emit("model", "gemini_chat", outcome, duration_ms=round((perf_counter() - started) * 1000, 3), **fields)
