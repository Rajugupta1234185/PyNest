import inspect
import math
import time

from fastapi import HTTPException

from pynest.core.guards import CanActivate


class RateLimitGuard(CanActivate):
    def __init__(self, service):
        self.service = service

    @staticmethod
    def _metadata(target):
        return getattr(target, "__pynest_metadata__", {}) or {}

    async def can_activate(self, context) -> bool:
        handler = context.get_handler()
        controller = context.get_class()

        handler_metadata = self._metadata(handler)
        controller_metadata = self._metadata(controller)

        # A handler can explicitly override controller-level skip metadata.
        if handler_metadata.get(
            "ratelimit_skip",
            controller_metadata.get("ratelimit_skip", False),
        ):
            return True

        request = context.switch_to_http().get_request()

        if request is None:
            raise RuntimeError(
                "RateLimitGuard requires an HTTP request context."
            )

        options = self.service.options

        client_key = None

        if options.key_func is not None:
            client_key = options.key_func(request)

            if inspect.isawaitable(client_key):
                client_key = await client_key
        else:
            client = getattr(request, "client", None)
            client_key = getattr(client, "host", None) or "unknown"

        if not isinstance(client_key, str) or not client_key:
            raise ValueError(
                "Rate-limit key function must return a non-empty string."
            )

        # The module-level policy is always present.
        policies_by_name = {
            "default": {
                "name": "default",
                "limit": options.limit,
                "ttl": options.ttl,
                "strategy": options.strategy,
            }
        }

        # Controller policies augment or override module defaults.
        for policy in controller_metadata.get(
            "ratelimit_policies", ()
        ):
            policies_by_name[policy["name"]] = policy

        # Handler policies augment or override controller policies.
        for policy in handler_metadata.get(
            "ratelimit_policies", ()
        ):
            policies_by_name[policy["name"]] = policy

        policies = list(policies_by_name.values())

        results = await self.service.consume_many(
            client_key,
            policies,
        )

        rejected = [
            result
            for result in results
            if not result.allowed
        ]

        if rejected:
            retry_after = max(
                1,
                math.ceil(
                    max(result.retry_after for result in rejected)
                ),
            )

            # Report the most restrictive remaining quota.
            limiting_result = min(
                rejected,
                key=lambda result: (
                    result.remaining,
                    -result.retry_after,
                ),
            )

            headers = {
                "Retry-After": str(retry_after),
                "X-RateLimit-Limit": str(limiting_result.limit),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(
                    int(time.time() + retry_after)
                ),
            }

            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please try again later.",
                headers=headers,
            )

        return True