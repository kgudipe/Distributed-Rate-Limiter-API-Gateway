from __future__ import annotations

import time

import httpx
from fastapi import Request
from starlette.background import BackgroundTask
from starlette.responses import Response, StreamingResponse

from app.cache import ResolvedRoute
from app.limiter.base import RateLimitDecision
from app.metrics import UPSTREAM_LATENCY_SECONDS

HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "host",
}


async def proxy_request(
    request: Request,
    client: httpx.AsyncClient,
    resolved: ResolvedRoute,
    decision: RateLimitDecision,
) -> Response:
    upstream_url = _build_upstream_url(request, resolved)
    headers = {
        name: value
        for name, value in request.headers.items()
        if name.lower() not in HOP_BY_HOP_HEADERS
    }
    headers["x-forwarded-host"] = request.headers.get("host", "")
    headers["x-forwarded-proto"] = request.url.scheme

    body = await request.body()
    start = time.perf_counter()
    try:
        upstream_response = await client.send(
            client.build_request(
                request.method,
                upstream_url,
                headers=headers,
                content=body,
            ),
            stream=True,
        )
    except httpx.RequestError as exc:
        elapsed = time.perf_counter() - start
        UPSTREAM_LATENCY_SECONDS.labels(resolved.route.path_prefix, "502").observe(elapsed)
        return Response(
            content=f'{{"error":"upstream_unavailable","detail":"{exc.__class__.__name__}"}}',
            status_code=502,
            media_type="application/json",
        )

    elapsed = time.perf_counter() - start
    status_label = str(upstream_response.status_code)
    UPSTREAM_LATENCY_SECONDS.labels(resolved.route.path_prefix, status_label).observe(elapsed)

    response_headers = {
        name: value
        for name, value in upstream_response.headers.items()
        if name.lower() not in HOP_BY_HOP_HEADERS
    }
    _add_rate_limit_headers(response_headers, resolved.policy.limit, decision)

    return StreamingResponse(
        upstream_response.aiter_bytes(),
        status_code=upstream_response.status_code,
        headers=response_headers,
        background=BackgroundTask(upstream_response.aclose),
    )


def rate_limited_response(resolved: ResolvedRoute, decision: RateLimitDecision) -> Response:
    body = {
        "error": "rate_limit_exceeded",
        "limit": resolved.policy.limit,
        "window_seconds": resolved.policy.window_seconds,
        "retry_after_seconds": decision.retry_after_seconds,
        "policy": resolved.policy.name,
    }
    headers: dict[str, str] = {"Retry-After": str(decision.retry_after_seconds)}
    _add_rate_limit_headers(headers, resolved.policy.limit, decision)
    return Response(
        content=_json(body),
        status_code=429,
        headers=headers,
        media_type="application/json",
    )


def _build_upstream_url(request: Request, resolved: ResolvedRoute) -> str:
    path = request.url.path
    if resolved.route.strip_prefix:
        path = path.removeprefix(resolved.route.path_prefix) or "/"
    query = f"?{request.url.query}" if request.url.query else ""
    return f"{resolved.route.upstream_url.rstrip('/')}/{path.lstrip('/')}{query}"


def _add_rate_limit_headers(
    headers: dict[str, str], limit: int, decision: RateLimitDecision
) -> None:
    headers["X-RateLimit-Limit"] = str(limit)
    headers["X-RateLimit-Remaining"] = str(decision.remaining)
    headers["X-RateLimit-Reset"] = str(decision.reset_after_seconds)


def _json(body: dict[str, object]) -> str:
    import json

    return json.dumps(body, separators=(",", ":"))
