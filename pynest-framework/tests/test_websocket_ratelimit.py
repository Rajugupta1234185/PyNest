
import pytest
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Module,
    UseGuards,
    create_fastapi_app,
    WebSocketGateway,
    WebSocketGatewayBase,
    SubscribeMessage,
)

from pynest.integrations.ratelimit import (
    RateLimitModule,
    RateLimitGuard,
    Throttle,
    SkipThrottle,
)


# ============================================================
# Gateway-level rate limiting
# ============================================================

@UseGuards(RateLimitGuard)
@Throttle(limit=2, ttl=60)
@WebSocketGateway("/gateway-limit")
class GatewayLimitGateway(WebSocketGatewayBase):

    @SubscribeMessage("first")
    async def first(self):
        return {"accepted": True}

    @SubscribeMessage("second")
    async def second(self):
        return {"accepted": True}


# ============================================================
# Handler-level rate limiting
# ============================================================

@UseGuards(RateLimitGuard)
@WebSocketGateway("/handler-limit")
class HandlerLimitGateway(WebSocketGatewayBase):

    @Throttle(limit=1, ttl=60)
    @SubscribeMessage("limited")
    async def limited(self):
        return {"accepted": True}

    @SubscribeMessage("unlimited")
    async def unlimited(self):
        return {"accepted": True}


# ============================================================
# Skip throttle
# ============================================================

@UseGuards(RateLimitGuard)
@Throttle(limit=1, ttl=60)
@WebSocketGateway("/skip-limit")
class SkipLimitGateway(WebSocketGatewayBase):

    @SubscribeMessage("limited")
    async def limited(self):
        return {"accepted": True}

    @SkipThrottle()
    @SubscribeMessage("skipped")
    async def skipped(self):
        return {"accepted": True}


# ============================================================
# Client identification
# ============================================================

@UseGuards(RateLimitGuard)
@Throttle(limit=1, ttl=60)
@WebSocketGateway("/client-limit")
class ClientLimitGateway(WebSocketGatewayBase):

    @SubscribeMessage("ping")
    async def ping(self):
        return {"accepted": True}


# ============================================================
# Test application factory
# ============================================================

def create_test_client(
    gateways,
    limit=100,
    ttl=60,
    key_func=None,
):
    rate_limit_module = RateLimitModule.for_root(
        limit=limit,
        ttl=ttl,
        storage="memory",
        key_func=key_func,
    )

    @Module(
        imports=[rate_limit_module],
        gateways=list(gateways),
    )
    class TestModule:
        pass

    app = create_fastapi_app(
        container=Container(),
        modules=[TestModule],
    )

    return TestClient(app)


# ============================================================
# Helpers
# ============================================================

def send_message(websocket, event, data=None):
    websocket.send_json({
        "event": event,
        "data": data if data is not None else {},
    })

    return websocket.receive_json()


def assert_accepted(response):
    assert response["event"] != "error", response


def assert_rate_limited(response):
    assert response["event"] == "error", response


# ============================================================
# Gateway-level tests
# ============================================================

def test_gateway_throttle_applies_across_all_messages():
    with create_test_client(
        [GatewayLimitGateway],
    ) as client:

        with client.websocket_connect("/gateway-limit") as websocket:
            assert_accepted(send_message(websocket, "first"))
            assert_accepted(send_message(websocket, "second"))
            assert_rate_limited(send_message(websocket, "first"))


def test_websocket_limit_error_has_structured_details():
    with create_test_client([GatewayLimitGateway]) as client:
        with client.websocket_connect("/gateway-limit") as websocket:
            send_message(websocket, "first")
            send_message(websocket, "second")
            response = send_message(websocket, "first")

    assert response["event"] == "error"
    assert response["data"]["code"] == "RATE_LIMIT_EXCEEDED"
    assert response["data"]["limit"] == 2
    assert response["data"]["remaining"] == 0
    assert response["data"]["retry_after"] > 0


def test_gateway_throttle_is_shared_between_connections():
    with create_test_client(
        [GatewayLimitGateway],
    ) as client:

        with client.websocket_connect("/gateway-limit") as first:
            assert_accepted(send_message(first, "first"))

            with client.websocket_connect("/gateway-limit") as second:
                assert_accepted(send_message(second, "second"))
                assert_rate_limited(send_message(second, "first"))


# ============================================================
# Handler-level tests
# ============================================================

def test_handler_throttle_limits_only_its_event():
    with create_test_client(
        [HandlerLimitGateway],
    ) as client:

        with client.websocket_connect("/handler-limit") as websocket:
            assert_accepted(send_message(websocket, "limited"))
            assert_rate_limited(send_message(websocket, "limited"))

            # The unlimited event should remain accessible.
            assert_accepted(send_message(websocket, "unlimited"))


def test_different_handler_policies_are_independent():
    with create_test_client(
        [HandlerLimitGateway],
    ) as client:

        with client.websocket_connect("/handler-limit") as websocket:
            assert_accepted(send_message(websocket, "limited"))
            assert_rate_limited(send_message(websocket, "limited"))

            assert_accepted(send_message(websocket, "unlimited"))
            assert_accepted(send_message(websocket, "unlimited"))


# ============================================================
# Skip throttle tests
# ============================================================

def test_skip_throttle_bypasses_gateway_policy_for_handler():
    with create_test_client(
        [SkipLimitGateway],
    ) as client:

        with client.websocket_connect("/skip-limit") as websocket:
            assert_accepted(send_message(websocket, "limited"))

            # Gateway policy should be bypassed for this handler.
            assert_accepted(send_message(websocket, "skipped"))
            assert_accepted(send_message(websocket, "skipped"))


def test_skip_throttle_does_not_disable_other_handlers():
    with create_test_client(
        [SkipLimitGateway],
    ) as client:

        with client.websocket_connect("/skip-limit") as websocket:
            assert_accepted(send_message(websocket, "skipped"))
            assert_accepted(send_message(websocket, "skipped"))

            # The limited handler should still be throttled.
            assert_accepted(send_message(websocket, "limited"))
            assert_rate_limited(send_message(websocket, "limited"))


# ============================================================
# Client IP tests
# ============================================================

def test_websocket_rate_limit_uses_client_ip_by_default():
    with create_test_client(
        [ClientLimitGateway],
    ) as client:

        with client.websocket_connect("/client-limit") as websocket:
            assert_accepted(send_message(websocket, "ping"))
            assert_rate_limited(send_message(websocket, "ping"))


def test_custom_key_function_is_used_for_websocket_clients():
    key_func = lambda websocket: websocket.query_params.get(
        "client",
        "unknown",
    )

    with create_test_client(
        [ClientLimitGateway],
        key_func=key_func,
    ) as client:

        with client.websocket_connect(
            "/client-limit?client=alice",
        ) as alice:

            assert_accepted(send_message(alice, "ping"))
            assert_rate_limited(send_message(alice, "ping"))

        with client.websocket_connect(
            "/client-limit?client=bob",
        ) as bob:

            # Different key should have an independent limit.
            assert_accepted(send_message(bob, "ping"))


def test_custom_key_function_can_be_async():
    async def key_func(websocket):
        return websocket.query_params.get(
            "client",
            "unknown",
        )

    with create_test_client(
        [ClientLimitGateway],
        key_func=key_func,
    ) as client:

        with client.websocket_connect(
            "/client-limit?client=async-user",
        ) as websocket:

            assert_accepted(send_message(websocket, "ping"))
            assert_rate_limited(send_message(websocket, "ping"))
