from __future__ import annotations

import hashlib

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import ApiKey, Base, Policy, Route, RoutePolicy, Tenant


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def key_prefix(raw_key: str) -> str:
    return raw_key[:8]


def init_db(engine: Engine, session: Session, settings: Settings) -> None:
    Base.metadata.create_all(bind=engine)

    tenant = session.scalar(select(Tenant).where(Tenant.name == "demo"))
    if tenant is None:
        tenant = Tenant(name="demo", contact_email="demo@example.com")
        session.add(tenant)
        session.flush()

    free_policy = session.scalar(
        select(Policy).where(Policy.tenant_id == tenant.id, Policy.name == "free-tier-default")
    )
    if free_policy is None:
        free_policy = Policy(
            tenant_id=tenant.id,
            name="free-tier-default",
            algorithm="token_bucket",
            limit=100,
            window_seconds=60,
            burst=100,
            fail_open=settings.fail_open_default,
        )
        session.add(free_policy)
        session.flush()

    strict_policy = session.scalar(
        select(Policy).where(Policy.tenant_id == tenant.id, Policy.name == "strict-fixed-window")
    )
    if strict_policy is None:
        strict_policy = Policy(
            tenant_id=tenant.id,
            name="strict-fixed-window",
            algorithm="fixed_window",
            limit=20,
            window_seconds=60,
            burst=20,
            fail_open=False,
        )
        session.add(strict_policy)
        session.flush()

    demo_hash = hash_api_key(settings.demo_api_key)
    api_key = session.scalar(select(ApiKey).where(ApiKey.key_hash == demo_hash))
    if api_key is None:
        session.add(
            ApiKey(
                tenant_id=tenant.id,
                key_hash=demo_hash,
                key_prefix=key_prefix(settings.demo_api_key),
                default_policy_id=free_policy.id,
                active=True,
            )
        )

    service_a = _ensure_route(
        session,
        path_prefix="/api/service-a",
        upstream_url="http://demo-service-a:8000",
        strip_prefix=True,
    )
    service_b = _ensure_route(
        session,
        path_prefix="/api/service-b",
        upstream_url="http://demo-service-b:8000",
        strip_prefix=True,
    )
    session.flush()
    _ensure_route_policy(session, service_a.id, free_policy.id, 10)
    _ensure_route_policy(session, service_b.id, strict_policy.id, 10)


def _ensure_route(
    session: Session, *, path_prefix: str, upstream_url: str, strip_prefix: bool
) -> Route:
    route = session.scalar(select(Route).where(Route.path_prefix == path_prefix))
    if route is None:
        route = Route(
            path_prefix=path_prefix,
            upstream_url=upstream_url,
            strip_prefix=strip_prefix,
            timeout_ms=5_000,
            active=True,
        )
        session.add(route)
        session.flush()
    return route


def _ensure_route_policy(
    session: Session, route_id: int, policy_id: int, priority: int
) -> RoutePolicy:
    route_policy = session.scalar(
        select(RoutePolicy).where(
            RoutePolicy.route_id == route_id,
            RoutePolicy.policy_id == policy_id,
        )
    )
    if route_policy is None:
        route_policy = RoutePolicy(route_id=route_id, policy_id=policy_id, priority=priority)
        session.add(route_policy)
    return route_policy
