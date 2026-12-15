from abc import ABC, abstractmethod

from .ratelimit_result import RateLimitResult


class RateLimitStore(ABC):

    @abstractmethod
    async def consume_many(
        self,
        key: str,
        policies: list[dict],
    ) -> list[RateLimitResult]:
        """
        Atomically evaluate and consume multiple policies.

        If any policy rejects the request, no policy counter is consumed.
        """
        raise NotImplementedError

    async def consume(
        self,
        key: str,
        *,
        limit: int,
        ttl: int,
        strategy: str,
    ) -> RateLimitResult:
        results = await self.consume_many(
            key,
            [{
                "name": "default",
                "limit": limit,
                "ttl": ttl,
                "strategy": strategy,
            }],
        )
        return results[0]