
import inspect
import math
import time

from fastapi import HTTPException

from pynest.core.guards import CanActivate
from pynest.core.exceptions import WebSocketRateLimitExceeded

from .ratelimit_service import RateLimitService


class RateLimitGuard(CanActivate):
    """
    Enforces rate limits for HTTP requests and WebSocket messages.

    HTTP:
        Raises HTTP 429 when the client exceeds a configured policy.

    WebSocket:
        Returns False when the client exceeds a configured policy.
        The WebSocket gateway handles the denied message.

    Gateway-level rate limits execute for every incoming message.
    """

    # Required by WebSocketGatewayManager:
    # gateway-level rate limits must execute for every message,
    # not only during the initial connection handshake.
    __pynest_websocket_per_message__ = True

    def __init__(self, service: RateLimitService):
        self.service = service

    @staticmethod
    def _metadata(target):
        if target is None:
            return {}

        return getattr(target, "__pynest_metadata__", {}) or {}

    @staticmethod
    def _get_transport_context(context):
        """
        Resolve the current HTTP or WebSocket execution context.
        """

        if hasattr(context, "switch_to_http"):
            http_host = context.switch_to_http()

            if http_host is not None:
                request = http_host.get_request()

                if request is not None:
                    return "http", request

        if hasattr(context, "switch_to_websocket"):
            websocket_host = context.switch_to_websocket()

            if websocket_host is not None:
                websocket = websocket_host.get_client()

                if websocket is not None:
                    return "websocket", websocket

        raise RuntimeError(
            "RateLimitGuard requires an HTTP or WebSocket execution context."
        )

    @staticmethod
    async def _resolve_client_key(options, source):
        """
        Resolve the client identifier.

        Custom key functions receive the original HTTP Request or
        WebSocket object.
        """

        if options.key_func is not None:
            client_key = options.key_func(source)

            if inspect.isawaitable(client_key):
                client_key = await client_key

        elif options.client_identifier == "connection":
            # The WebSocket object is framework-owned and unique to this
            # accepted connection; it is never taken from message payload.
            client_key = f"connection:{id(source)}"
        elif options.client_identifier == "user":
            user = getattr(source, "user", None)
            if user is None:
                user = getattr(getattr(source, "state", None), "user", None)
            authenticated = bool(getattr(user, "is_authenticated", False))
            user_id = None
            if authenticated:
                user_id = getattr(user, "id", None)
                if user_id is None:
                    user_id = getattr(user, "sub", None)
            if user_id is None:
                # Safely isolate unauthenticated sockets by connection.
                client_key = f"anonymous:{id(source)}"
            else:
                client_key = f"user:{user_id}"
        else:
            client = getattr(source, "client", None)
            client_key = f"ip:{getattr(client, 'host', None) or 'unknown'}"

        if not isinstance(client_key, str) or not client_key.strip():
            raise ValueError(
                "Rate-limit key function must return a non-empty string."
            )

        return client_key

    @staticmethod
    def _resolve_policies(
        options,
        controller_metadata,
        handler_metadata,
    ):
        """
        Combine default, controller-level and handler-level policies.

        Policy precedence:
            Handler > Controller > Default

        Policies with different names remain independent.
        """

        policies_by_name = {
            "default": {
                "name": "default",
                "limit": options.limit,
                "ttl": options.ttl,
                "strategy": options.strategy,
            }
        }

        for policy in controller_metadata.get(
            "ratelimit_policies",
            (),
        ):
            policies_by_name[policy["name"]] = policy

        for policy in handler_metadata.get(
            "ratelimit_policies",
            (),
        ):
            policies_by_name[policy["name"]] = policy

        return list(policies_by_name.values())

    @staticmethod
    def _raise_http_rate_limit_error(rejected):
        """
        Raise HTTP 429 with rate-limit response headers.
        """

        retry_after = max(
            1,
            math.ceil(
                max(result.retry_after for result in rejected)
            ),
        )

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

    async def can_activate(self, context) -> bool:
        handler = context.get_handler()
        controller = context.get_class()

        handler_metadata = self._metadata(handler)
        controller_metadata = self._metadata(controller)

        # Handler-level SkipThrottle takes precedence.
        # A skipped handler does not consume gateway-level policies.
        if handler_metadata.get(
            "ratelimit_skip",
            controller_metadata.get("ratelimit_skip", False),
        ):
            return True

        transport, source = self._get_transport_context(context)

        options = self.service.options

        client_key = await self._resolve_client_key(
            options,
            source,
        )

        policies = self._resolve_policies(
            options=options,
            controller_metadata=controller_metadata,
            handler_metadata=handler_metadata,
        )

        results = await self.service.consume_many(
            client_key,
            policies,
        )

        rejected = [
            result
            for result in results
            if not result.allowed
        ]

        if not rejected:
            return True

        if transport == "http":
            self._raise_http_rate_limit_error(rejected)

        # GuardConsumer returns False to stop handler execution.
        # WebSocketGatewayManager then sends the error event and
        # continues receiving messages on the existing connection.
        limiting = min(
            rejected,
            key=lambda result: (result.remaining, -result.retry_after),
        )
        raise WebSocketRateLimitExceeded(
            retry_after=max(0, math.ceil(limiting.retry_after)),
            limit=limiting.limit,
        )
