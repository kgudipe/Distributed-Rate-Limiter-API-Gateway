from dataclasses import dataclass
from typing import Protocol

from app.db.models import Policy


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    remaining: int
    retry_after_seconds: int
    reset_after_seconds: int
    algorithm: str


class RateLimiter(Protocol):
    async def check(self, key: str, policy: Policy, cost: int = 1) -> RateLimitDecision: ...
