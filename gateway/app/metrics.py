from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.responses import Response

REQUESTS_TOTAL = Counter(
    "gateway_requests_total",
    "Gateway requests by decision, algorithm, route, and status.",
    ("decision", "algorithm", "route", "status"),
)

LIMITER_LATENCY_SECONDS = Histogram(
    "gateway_limiter_latency_seconds",
    "Latency added by the Redis rate-limit check.",
    ("algorithm",),
    buckets=(0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1),
)

UPSTREAM_LATENCY_SECONDS = Histogram(
    "gateway_upstream_latency_seconds",
    "Gateway-to-upstream request latency.",
    ("route", "status"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)

REDIS_FAILURES_TOTAL = Counter(
    "gateway_redis_failures_total",
    "Rate-limit checks that failed because Redis was unavailable.",
    ("policy", "mode"),
)


def metrics_response() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
