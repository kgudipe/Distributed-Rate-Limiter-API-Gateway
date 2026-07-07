from __future__ import annotations

import asyncio
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import structlog
from fastapi import FastAPI, HTTPException, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker
from starlette.responses import JSONResponse, Response

from app.admin.router import router as admin_router
from app.cache import PolicyCache
from app.config import Settings, get_settings
from app.db.seed import init_db
from app.db.session import create_db_engine, create_session_factory
from app.limiter.redis_lua import RedisLuaRateLimiter
from app.metrics import (
    LIMITER_LATENCY_SECONDS,
    REDIS_FAILURES_TOTAL,
    REQUESTS_TOTAL,
    metrics_response,
)
from app.middleware import request_context_middleware
from app.proxy import proxy_request, rate_limited_response

logger = structlog.get_logger()


def configure_logging(settings: Settings) -> None:
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(settings.log_level.upper()),
        cache_logger_on_first_use=True,
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings)
    _ensure_sqlite_parent(settings.database_url)

    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    engine = create_db_engine(settings)
    session_factory = create_session_factory(engine)
    await _init_db_once(redis, engine, session_factory, settings)

    limiter = RedisLuaRateLimiter(redis)
    await limiter.load_scripts()
    policy_cache = PolicyCache(session_factory, redis, settings)
    await policy_cache.load()
    http_client = httpx.AsyncClient(timeout=settings.gateway_request_timeout_seconds)

    app.state.settings = settings
    app.state.redis = redis
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.limiter = limiter
    app.state.policy_cache = policy_cache
    app.state.http_client = http_client

    logger.info("gateway_started", instance=settings.gateway_instance_id)
    try:
        yield
    finally:
        await http_client.aclose()
        await redis.aclose()
        engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Throttled Distributed Rate Limiter Gateway",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/admin/docs",
        openapi_url="/admin/openapi.json",
    )
    app.middleware("http")(request_context_middleware)
    app.include_router(admin_router)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz(request: Request) -> dict[str, str]:
        try:
            await request.app.state.limiter.ping()
        except RedisError as exc:
            raise HTTPException(status_code=503, detail="redis unavailable") from exc
        return {"status": "ready"}

    @app.get("/metrics")
    async def metrics() -> Response:
        return metrics_response()

    @app.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
    )
    async def gateway(path: str, request: Request) -> Response:
        raw_key = request.headers.get("x-api-key")
        if not raw_key:
            return JSONResponse({"error": "missing_api_key"}, status_code=401)

        principal = await request.app.state.policy_cache.authenticate(raw_key)
        if principal is None:
            return JSONResponse({"error": "invalid_api_key"}, status_code=401)

        resolved = await request.app.state.policy_cache.resolve_route(request.url.path, principal)
        if resolved is None:
            return JSONResponse({"error": "route_not_found"}, status_code=404)

        start = time.perf_counter()
        try:
            decision = await request.app.state.limiter.check(principal.cache_key, resolved.policy)
        except RedisError:
            mode = "fail_open" if resolved.policy.fail_open else "fail_closed"
            REDIS_FAILURES_TOTAL.labels(resolved.policy.name, mode).inc()
            logger.exception("redis_limiter_failed", policy=resolved.policy.name, mode=mode)
            if resolved.policy.fail_open:
                from app.limiter.base import RateLimitDecision

                decision = RateLimitDecision(
                    allowed=True,
                    remaining=resolved.policy.limit,
                    retry_after_seconds=0,
                    reset_after_seconds=resolved.policy.window_seconds,
                    algorithm=resolved.policy.algorithm,
                )
            else:
                return JSONResponse({"error": "rate_limiter_unavailable"}, status_code=503)

        limiter_elapsed = time.perf_counter() - start
        LIMITER_LATENCY_SECONDS.labels(resolved.policy.algorithm).observe(limiter_elapsed)

        if not decision.allowed:
            REQUESTS_TOTAL.labels(
                "denied", decision.algorithm, resolved.route.path_prefix, "429"
            ).inc()
            return rate_limited_response(resolved, decision)

        response = await proxy_request(
            request,
            request.app.state.http_client,
            resolved,
            decision,
        )
        REQUESTS_TOTAL.labels(
            "allowed",
            decision.algorithm,
            resolved.route.path_prefix,
            str(response.status_code),
        ).inc()
        return response

    return app


def _ensure_sqlite_parent(database_url: str) -> None:
    if not database_url.startswith("sqlite:///"):
        return
    db_path = database_url.removeprefix("sqlite:///")
    parent = os.path.dirname(db_path)
    if parent:
        os.makedirs(parent, exist_ok=True)


async def _init_db_once(
    redis: Redis,
    engine: Engine,
    session_factory: sessionmaker[Session],
    settings: Settings,
) -> None:
    lock_key = "db:seed:lock"
    done_key = "db:seed:done"
    if await redis.get(done_key):
        return

    acquired = await redis.set(lock_key, settings.gateway_instance_id, nx=True, ex=30)
    if acquired:
        try:
            with session_factory() as session:
                init_db(engine, session, settings)
                session.commit()
            await redis.set(done_key, "1")
            return
        finally:
            await redis.delete(lock_key)

    for _ in range(60):
        if await redis.get(done_key):
            return
        await asyncio.sleep(0.5)

    raise RuntimeError("timed out waiting for database seed lock")


app = create_app()
