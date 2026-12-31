"""Real Redis checks; set PYNEST_REDIS_URL to enable these tests."""

import asyncio
import os

import pytest

from pynest.core.websocket_rooms import WebSocketManager
from pynest.integrations.redis.websocket_adapter import RedisWebSocketAdapter


REDIS_URL = os.environ.get("PYNEST_REDIS_URL")
pytestmark = pytest.mark.skipif(
    not REDIS_URL,
    reason="Set PYNEST_REDIS_URL to run real Redis Pub/Sub integration tests.",
)


class Socket:
    def __init__(self):
        self.messages = []

    async def send_json(self, value):
        self.messages.append(value)


@pytest.mark.asyncio
async def test_two_managers_exchange_redis_broadcast_without_duplicates():
    redis = pytest.importorskip("redis.asyncio")
    client_a = redis.Redis.from_url(REDIS_URL)
    client_b = redis.Redis.from_url(REDIS_URL)
    namespace = f"pynest-test:{os.getpid()}:{id(client_a)}"
    manager_a = WebSocketManager(RedisWebSocketAdapter(client_a, namespace=namespace))
    manager_b = WebSocketManager(RedisWebSocketAdapter(client_b, namespace=namespace))
    socket_a, socket_b = Socket(), Socket()

    await manager_a.initialize()
    await manager_b.initialize()
    await manager_a.register_connection(socket_a)
    await manager_b.register_connection(socket_b)
    try:
        await manager_a.broadcast_to_all("integration", {"ok": True})
        for _ in range(100):
            if socket_b.messages:
                break
            await asyncio.sleep(0.01)
        assert socket_a.messages == [{"event": "integration", "data": {"ok": True}}]
        assert socket_b.messages == [{"event": "integration", "data": {"ok": True}}]
    finally:
        await manager_a.shutdown()
        await manager_b.shutdown()
        await client_a.aclose()
        await client_b.aclose()
