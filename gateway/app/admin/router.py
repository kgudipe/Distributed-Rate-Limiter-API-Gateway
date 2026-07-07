from __future__ import annotations

import secrets
from collections.abc import Generator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.admin.auth import issue_token, require_admin, verify_password
from app.admin.schemas import (
    ApiKeyCreate,
    ApiKeyCreateResponse,
    LoginRequest,
    LoginResponse,
    PolicyCreate,
    PolicyResponse,
    PolicyUpdate,
    RouteCreate,
    RouteResponse,
    TenantCreate,
    TenantResponse,
)
from app.db.models import ApiKey, Policy, Route, RoutePolicy, Tenant
from app.db.seed import hash_api_key, key_prefix

router = APIRouter(prefix="/admin", tags=["admin"])


def get_session(request: Request) -> Generator[Session]:
    factory: sessionmaker[Session] = request.app.state.session_factory
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


SessionDep = Annotated[Session, Depends(get_session)]
AdminDep = Annotated[str, Depends(require_admin)]


@router.post("/login", response_model=LoginResponse)
async def login(request: Request, body: LoginRequest) -> LoginResponse:
    settings = request.app.state.settings
    if body.username != settings.admin_username or not verify_password(
        body.password, settings.admin_password_hash
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials")
    token, expires_in = issue_token(settings, body.username)
    return LoginResponse(access_token=token, expires_in=expires_in)


@router.get("/tenants", response_model=list[TenantResponse])
async def list_tenants(_: AdminDep, session: SessionDep) -> list[TenantResponse]:
    rows = session.execute(
        select(Tenant, func.count(ApiKey.id))
        .outerjoin(ApiKey, ApiKey.tenant_id == Tenant.id)
        .group_by(Tenant.id)
        .order_by(Tenant.id)
    ).all()
    return [
        TenantResponse(
            id=tenant.id,
            name=tenant.name,
            contact_email=tenant.contact_email,
            key_count=key_count,
        )
        for tenant, key_count in rows
    ]


@router.post("/tenants", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
async def create_tenant(
    _: AdminDep, session: SessionDep, request: Request, body: TenantCreate
) -> TenantResponse:
    tenant = Tenant(name=body.name, contact_email=str(body.contact_email))
    session.add(tenant)
    session.flush()
    await request.app.state.policy_cache.bump_version()
    return TenantResponse(id=tenant.id, name=tenant.name, contact_email=tenant.contact_email)


@router.post(
    "/tenants/{tenant_id}/keys",
    response_model=ApiKeyCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_api_key(
    tenant_id: int,
    _: AdminDep,
    session: SessionDep,
    request: Request,
    body: ApiKeyCreate,
) -> ApiKeyCreateResponse:
    policy = session.get(Policy, body.default_policy_id)
    if policy is None or policy.tenant_id != tenant_id:
        raise HTTPException(status_code=404, detail="policy not found for tenant")
    raw_key = "rl_" + secrets.token_urlsafe(32)
    api_key = ApiKey(
        tenant_id=tenant_id,
        key_hash=hash_api_key(raw_key),
        key_prefix=key_prefix(raw_key),
        default_policy_id=policy.id,
        active=True,
    )
    session.add(api_key)
    session.flush()
    await request.app.state.policy_cache.bump_version()
    return ApiKeyCreateResponse(id=api_key.id, raw_key=raw_key, key_prefix=api_key.key_prefix)


@router.delete("/keys/{api_key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    api_key_id: int, _: AdminDep, session: SessionDep, request: Request
) -> Response:
    api_key = session.get(ApiKey, api_key_id)
    if api_key is None:
        raise HTTPException(status_code=404, detail="api key not found")
    api_key.active = False
    await request.app.state.policy_cache.bump_version()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/policies", response_model=list[PolicyResponse])
async def list_policies(_: AdminDep, session: SessionDep) -> list[PolicyResponse]:
    policies = session.scalars(select(Policy).order_by(Policy.id)).all()
    return [_policy_response(policy) for policy in policies]


@router.post("/policies", response_model=PolicyResponse, status_code=status.HTTP_201_CREATED)
async def create_policy(
    _: AdminDep, session: SessionDep, request: Request, body: PolicyCreate
) -> PolicyResponse:
    if session.get(Tenant, body.tenant_id) is None:
        raise HTTPException(status_code=404, detail="tenant not found")
    policy = Policy(**body.model_dump())
    session.add(policy)
    session.flush()
    await request.app.state.policy_cache.bump_version()
    return _policy_response(policy)


@router.put("/policies/{policy_id}", response_model=PolicyResponse)
async def update_policy(
    policy_id: int,
    _: AdminDep,
    session: SessionDep,
    request: Request,
    body: PolicyUpdate,
) -> PolicyResponse:
    policy = session.get(Policy, policy_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="policy not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(policy, field, value)
    session.flush()
    await request.app.state.policy_cache.bump_version()
    return _policy_response(policy)


@router.get("/routes", response_model=list[RouteResponse])
async def list_routes(_: AdminDep, session: SessionDep) -> list[RouteResponse]:
    routes = session.scalars(select(Route).order_by(Route.path_prefix)).all()
    return [_route_response(route) for route in routes]


@router.post("/routes", response_model=RouteResponse, status_code=status.HTTP_201_CREATED)
async def create_route(
    _: AdminDep, session: SessionDep, request: Request, body: RouteCreate
) -> RouteResponse:
    route = Route(
        path_prefix=body.path_prefix.rstrip("/") or "/",
        upstream_url=body.upstream_url,
        strip_prefix=body.strip_prefix,
        timeout_ms=body.timeout_ms,
        active=body.active,
    )
    session.add(route)
    session.flush()
    if body.policy_id is not None:
        if session.get(Policy, body.policy_id) is None:
            raise HTTPException(status_code=404, detail="policy not found")
        session.add(RoutePolicy(route_id=route.id, policy_id=body.policy_id, priority=10))
    await request.app.state.policy_cache.bump_version()
    return _route_response(route)


def _policy_response(policy: Policy) -> PolicyResponse:
    return PolicyResponse(
        id=policy.id,
        tenant_id=policy.tenant_id,
        name=policy.name,
        algorithm=policy.algorithm,
        limit=policy.limit,
        window_seconds=policy.window_seconds,
        burst=policy.burst,
        fail_open=policy.fail_open,
    )


def _route_response(route: Route) -> RouteResponse:
    return RouteResponse(
        id=route.id,
        path_prefix=route.path_prefix,
        upstream_url=route.upstream_url,
        strip_prefix=route.strip_prefix,
        timeout_ms=route.timeout_ms,
        active=route.active,
    )
