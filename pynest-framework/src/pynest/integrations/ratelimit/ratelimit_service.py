from .ratelimit_options import RateLimitOptions
from .ratelimit_store import RateLimitStore


class RateLimitService:
    def __init__(
        self,
        store: RateLimitStore,
        options: RateLimitOptions,
    ):
        if not isinstance(store, RateLimitStore):
            raise TypeError("store must implement RateLimitStore.")

        self.store = store
        self.options = options

    async def consume_many(
        self,
        key: str,
        policies: list[dict],
    ):
        if not isinstance(key, str) or not key:
            raise ValueError("Rate-limit key must be a non-empty string.")

        if not policies:
            raise ValueError("At least one policy is required.")

        normalized = []
        names = set()

        for policy in policies:
            name = policy.get("name")
            limit = policy.get("limit")
            ttl = policy.get("ttl")
            strategy = policy.get(
                "strategy",
                self.options.strategy,
            )

            if not isinstance(name, str) or not name.strip():
                raise ValueError("Policy name must be non-empty.")

            if name in names:
                raise ValueError(
                    f"Duplicate rate-limit policy name: {name}"
                )

            names.add(name)

            if (
                isinstance(limit, bool)
                or not isinstance(limit, int)
                or limit <= 0
            ):
                raise ValueError(
                    "Policy limit must be a positive integer."
                )

            if (
                isinstance(ttl, bool)
                or not isinstance(ttl, int)
                or ttl <= 0
            ):
                raise ValueError(
                    "Policy TTL must be a positive integer."
                )

            if strategy not in {"fixed", "sliding"}:
                raise ValueError(
                    "Policy strategy must be 'fixed' or 'sliding'."
                )

            normalized.append({
                "name": name,
                "limit": limit,
                "ttl": ttl,
                "strategy": strategy,
            })

        return await self.store.consume_many(key, normalized)

    async def consume(
        self,
        key: str,
        *,
        limit: int | None = None,
        ttl: int | None = None,
        strategy: str | None = None,
    ):
        policy = {
            "name": "default",
            "limit": self.options.limit if limit is None else limit,
            "ttl": self.options.ttl if ttl is None else ttl,
            "strategy": (
                self.options.strategy if strategy is None else strategy
            ),
        }

        results = await self.consume_many(key, [policy])
        return results[0]