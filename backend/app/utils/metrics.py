"""Prometheus metrics for call pipeline observability."""
import time
from functools import wraps

from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

CALLS_STARTED = Counter(
    "voice_agent_calls_started_total",
    "Total calls started",
    ["source"],
)
CALLS_ENDED = Counter(
    "voice_agent_calls_ended_total",
    "Total calls ended",
)
STT_LATENCY = Histogram(
    "voice_agent_stt_seconds",
    "Speech-to-text latency",
    buckets=(0.5, 1, 2, 5, 10, 30),
)
AGENT_LATENCY = Histogram(
    "voice_agent_agent_seconds",
    "LLM agent response latency",
    buckets=(0.5, 1, 2, 5, 10, 30),
)
TTS_LATENCY = Histogram(
    "voice_agent_tts_seconds",
    "Text-to-speech latency",
    buckets=(0.5, 1, 2, 5, 10, 30),
)
PIPELINE_ERRORS = Counter(
    "voice_agent_pipeline_errors_total",
    "Pipeline errors",
    ["stage"],
)


def timed(metric: Histogram):
    def decorator(fn):
        @wraps(fn)
        async def wrapper(*args, **kwargs):
            start = time.perf_counter()
            try:
                return await fn(*args, **kwargs)
            finally:
                metric.observe(time.perf_counter() - start)

        return wrapper

    return decorator


def metrics_response():
    return generate_latest(), CONTENT_TYPE_LATEST
