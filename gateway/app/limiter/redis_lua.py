from __future__ import annotations

import time
from pathlib import Path
from typing import cast

from redis.asyncio import Redis
from redis.exceptions import NoScriptError, RedisError

from app.db.models import Algorithm, Policy
from app.limiter.base import RateLimitDecision

type RedisArg = bytes | str | memoryview | int | float


class RedisLuaRateLimiter:
    def __init__(self, redis: Redis) -> None:
        self.redis = redis
        self._scripts: dict[str, str] = {}
        self._shas: dict[str, str] = {}

    async def load_scripts(self) -> None:
        script_dir = Path(__file__).parent / "lua"
        for name in ("fixed_window", "token_bucket", "sliding_window"):
            source = (script_dir / f"{name}.lua").read_text(encoding="utf-8")
            self._scripts[name] = source
            self._shas[name] = await self.redis.script_load(source)

    async def check(self, key: str, policy: Policy, cost: int = 1) -> RateLimitDecision:
        now_ms = int(time.time() * 1000)
        algorithm = policy.algorithm

        try:
            if algorithm == Algorithm.FIXED_WINDOW:
                return await self._fixed_window(key, policy, now_ms)
            if algorithm == Algorithm.SLIDING_WINDOW:
                return await self._sliding_window(key, policy, now_ms)
            if algorithm == Algorithm.TOKEN_BUCKET:
                return await self._token_bucket(key, policy, now_ms, cost)
        except NoScriptError:
            await self.load_scripts()
            return await self.check(key, policy, cost)

        raise ValueError(f"unsupported rate-limit algorithm: {algorithm}")

    async def ping(self) -> bool:
        return bool(await self.redis.ping())

    async def _fixed_window(self, key: str, policy: Policy, now_ms: int) -> RateLimitDecision:
        window = now_ms // (policy.window_seconds * 1000)
        redis_key = f"rl:{policy.id}:{key}:fw:{window}"
        result = await self._eval(
            "fixed_window", [redis_key], [policy.limit, policy.window_seconds]
        )
        allowed, remaining, ttl = _coerce_ints(result)
        return RateLimitDecision(
            allowed=allowed == 1,
            remaining=remaining,
            retry_after_seconds=0 if allowed == 1 else ttl,
            reset_after_seconds=ttl,
            algorithm=policy.algorithm,
        )

    async def _token_bucket(
        self, key: str, policy: Policy, now_ms: int, cost: int
    ) -> RateLimitDecision:
        redis_key = f"rl:{policy.id}:{key}:tb"
        capacity = max(policy.burst, policy.limit)
        refill_rate = policy.limit / policy.window_seconds
        result = await self._eval(
            "token_bucket",
            [redis_key],
            [capacity, refill_rate, now_ms, cost],
        )
        allowed, remaining, retry_after_ms = _coerce_ints(result)
        reset_after = policy.window_seconds
        return RateLimitDecision(
            allowed=allowed == 1,
            remaining=remaining,
            retry_after_seconds=ceil_ms_to_seconds(retry_after_ms),
            reset_after_seconds=reset_after,
            algorithm=policy.algorithm,
        )

    async def _sliding_window(self, key: str, policy: Policy, now_ms: int) -> RateLimitDecision:
        window_ms = policy.window_seconds * 1000
        current_window = now_ms // window_ms
        current_key = f"rl:{policy.id}:{key}:sw:{current_window}"
        previous_key = f"rl:{policy.id}:{key}:sw:{current_window - 1}"
        result = await self._eval(
            "sliding_window",
            [current_key, previous_key],
            [policy.limit, policy.window_seconds, now_ms],
        )
        allowed, remaining, retry_after_ms = _coerce_ints(result)
        retry_after = ceil_ms_to_seconds(retry_after_ms)
        return RateLimitDecision(
            allowed=allowed == 1,
            remaining=remaining,
            retry_after_seconds=retry_after,
            reset_after_seconds=retry_after or policy.window_seconds,
            algorithm=policy.algorithm,
        )

    async def _eval(self, name: str, keys: list[str], args: list[RedisArg]) -> list[object]:
        if name not in self._shas:
            raise RedisError(f"script not loaded: {name}")
        result = await self.redis.evalsha(self._shas[name], len(keys), *keys, *args)
        return cast(list[object], result)


def ceil_ms_to_seconds(ms: int) -> int:
    if ms <= 0:
        return 0
    return max(1, (ms + 999) // 1000)


def _coerce_ints(result: object) -> tuple[int, int, int]:
    if not isinstance(result, list | tuple) or len(result) != 3:
        raise RedisError(f"unexpected limiter result: {result!r}")
    return int(result[0]), int(result[1]), int(result[2])
