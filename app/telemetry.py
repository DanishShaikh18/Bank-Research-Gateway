"""Request-scoped timing and usage without storing request or response content."""
from contextlib import contextmanager
from contextvars import ContextVar
import json
import logging
from time import perf_counter
from uuid import uuid4


logger = logging.getLogger("gateway.audit")
current_audit = ContextVar("gateway_audit", default=None)


@contextmanager
def request_audit(route, research_mode):
    event = {
        "request_id": uuid4().hex, "route": route, "research_mode": research_mode,
        "provider": None, "provider_calls": 0, "outbound_blocked": False,
        "blocking_reason": None, "embedding_input_tokens": None,
        "generation_usage": {"source": "no_generation", "input_tokens": 0, "output_tokens": 0,
                             "thought_tokens": 0, "total_tokens": 0},
        "stage_ms": {},
    }
    start = perf_counter()
    token = current_audit.set(event)
    try:
        yield event
    finally:
        event["total_ms"] = round((perf_counter() - start) * 1000, 3)
        current_audit.reset(token)
        logger.info(json.dumps(event, separators=(",", ":")))


@contextmanager
def stage(name):
    audit = current_audit.get()
    if audit is None:
        yield
        return
    start = perf_counter()
    try:
        yield
    finally:
        audit["stage_ms"][name] = round((perf_counter() - start) * 1000, 3)


def record(**fields):
    audit = current_audit.get()
    if audit is not None:
        audit.update(fields)


def block(reason):
    record(outbound_blocked=True, blocking_reason=reason)


def provider_attempt(provider):
    audit = current_audit.get()
    if audit is not None:
        audit["provider"] = provider
        audit["provider_calls"] += 1
        if provider == "gemini":
            record_generation_usage({})


def record_generation_usage(metadata):
    keys = {
        "input_tokens": "promptTokenCount", "output_tokens": "candidatesTokenCount",
        "thought_tokens": "thoughtsTokenCount", "total_tokens": "totalTokenCount",
    }
    values = {}
    for label, key in keys.items():
        value = metadata.get(key) if isinstance(metadata, dict) else None
        values[label] = value if type(value) is int and value >= 0 else None
    record(generation_usage={
        "source": "provider_reported" if any(value is not None for value in values.values()) else "unknown",
        **values,
    })
