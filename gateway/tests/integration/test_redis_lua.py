import os
import uuid

import pytest
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.db.models import Policy
from app.limiter.redis_lua import RedisLuaRateLimiter


@pytest.mark.integration
async def test_token_bucket_allows_no_more_than_capacity() -> None:
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    redis = Redis.from_url(redis_url, decode_responses=True)
    try:
        await redis.ping()
    except RedisError:
        pytest.skip("Redis is not available")

    limiter = RedisLuaRateLimiter(redis)
    await limiter.load_scripts()
    policy = Policy(
        id=1001,
        tenant_id=1,
        name="test-token-bucket",
        algorithm="token_bucket",
        limit=5,
        window_seconds=60,
        burst=5,
        fail_open=False,
    )
    key = f"test:{uuid.uuid4()}"

    decisions = [await limiter.check(key, policy) for _ in range(10)]

    assert sum(1 for decision in decisions if decision.allowed) == 5
    assert sum(1 for decision in decisions if not decision.allowed) == 5
    await redis.aclose()
