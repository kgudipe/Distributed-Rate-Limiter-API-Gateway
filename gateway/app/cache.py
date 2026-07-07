from __future__ import annotations

import hmac
from dataclasses import dataclass

from cachetools import TTLCache
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, sessionmaker

from app.config import Settings
from app.db.models import ApiKey, Policy, Route, RoutePolicy
from app.db.seed import hash_api_key, key_prefix


@dataclass(frozen=True)
class Principal:
    api_key_id: int
    tenant_id: int
    cache_key: str
    default_policy: Policy


@dataclass(frozen=True)
class ResolvedRoute:
    route: Route
    policy: Policy


class PolicyCache:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        redis: Redis,
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._redis = redis
        self._api_keys: TTLCache[str, Principal] = TTLCache(
            maxsize=settings.policy_cache_max_entries,
            ttl=settings.policy_cache_ttl_seconds,
        )
        self._routes: list[Route] = []
        self._version = -1

    async def load(self) -> None:
        await self._refresh_routes(force=True)

    async def authenticate(self, raw_key: str) -> Principal | None:
        await self._refresh_routes()
        hashed = hash_api_key(raw_key)
        cached = self._api_keys.get(hashed)
        if cached is not None:
            return cached

        with self._session_factory() as session:
            candidates = session.scalars(
                select(ApiKey)
                .options(joinedload(ApiKey.default_policy))
                .where(ApiKey.key_prefix == key_prefix(raw_key), ApiKey.active.is_(True))
            ).all()
            for candidate in candidates:
                if hmac.compare_digest(candidate.key_hash, hashed):
                    principal = Principal(
                        api_key_id=candidate.id,
                        tenant_id=candidate.tenant_id,
                        cache_key=str(candidate.id),
                        default_policy=candidate.default_policy,
                    )
                    self._api_keys[hashed] = principal
                    return principal
        return None

    async def resolve_route(self, path: str, principal: Principal) -> ResolvedRoute | None:
        await self._refresh_routes()
        match = None
        for route in self._routes:
            if path == route.path_prefix or path.startswith(f"{route.path_prefix}/"):
                if match is None or len(route.path_prefix) > len(match.path_prefix):
                    match = route
        if match is None:
            return None

        with self._session_factory() as session:
            route_policy = session.scalar(
                select(RoutePolicy)
                .options(joinedload(RoutePolicy.policy))
                .where(RoutePolicy.route_id == match.id)
                .order_by(RoutePolicy.priority.asc())
                .limit(1)
            )
            policy = route_policy.policy if route_policy is not None else principal.default_policy
            return ResolvedRoute(route=match, policy=policy)

    async def bump_version(self) -> None:
        await self._redis.incr("policies:version")
        self._api_keys.clear()
        await self._refresh_routes(force=True)

    async def _refresh_routes(self, force: bool = False) -> None:
        version_raw = await self._redis.get("policies:version")
        version = int(version_raw or 0)
        if not force and version == self._version:
            return
        with self._session_factory() as session:
            self._routes = list(
                session.scalars(
                    select(Route).where(Route.active.is_(True)).order_by(Route.path_prefix.desc())
                ).all()
            )
        self._api_keys.clear()
        self._version = version
