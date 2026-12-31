import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from pynest import Container, Module, WebSocketModule, create_fastapi_app
from pynest.core.websocket_adapter import WebSocketAdapter
from pynest.core.websocket_rooms import WebSocketManager
from pynest.integrations.redis.websocket_adapter import RedisWebSocketAdapter
from pynest.integrations.redis import RedisModule
import pynest.integrations.redis.redis_module as redis_module_impl


class FakePubSub:
    def __init__(self, bus):
        self.bus = bus
        self.queue = asyncio.Queue()
        self.channels = set()
        self.closed = False

    async def subscribe(self, channel):
        self.channels.add(channel)
        self.bus.setdefault(channel, set()).add(self)

    async def unsubscribe(self, channel):
        self.channels.discard(channel)
        self.bus.get(channel, set()).discard(self)

    async def get_message(self, *, ignore_subscribe_messages=True, timeout=1.0):
        try:
            return await asyncio.wait_for(self.queue.get(), timeout)
        except asyncio.TimeoutError:
            return None

    async def aclose(self):
        self.closed = True
        for channel in tuple(self.channels):
            self.bus.get(channel, set()).discard(self)


class FakeRedis:
    def __init__(self, bus):
        self.bus = bus
        self.published = []

    def pubsub(self):
        return FakePubSub(self.bus)

    async def publish(self, channel, payload):
        self.published.append((channel, payload))
        for subscriber in tuple(self.bus.get(channel, ())):
            await subscriber.queue.put({"type": "message", "data": payload})
        return len(self.bus.get(channel, ()))


class FakeSocket:
    def __init__(self):
        self.messages = []

    async def send_json(self, message):
        self.messages.append(message)


async def wait_for_messages(socket, expected, timeout=1):
    async def ready():
        while len(socket.messages) < expected:
            await asyncio.sleep(0.005)
    await asyncio.wait_for(ready(), timeout)


@pytest.mark.asyncio
async def test_redis_adapter_broadcasts_between_managers_once():
    bus = {}
    first = WebSocketManager(RedisWebSocketAdapter(FakeRedis(bus), namespace="app"))
    second = WebSocketManager(RedisWebSocketAdapter(FakeRedis(bus), namespace="app"))
    socket_a, socket_b = FakeSocket(), FakeSocket()
    await first.initialize()
    await second.initialize()
    await first.register_connection(socket_a)
    await second.register_connection(socket_b)

    try:
        assert await first.broadcast_to_all("notice", {"text": "hello"}) == 1
        await wait_for_messages(socket_b, 1)
        await asyncio.sleep(0.03)
        assert socket_a.messages == [{"event": "notice", "data": {"text": "hello"}}]
        assert socket_b.messages == [{"event": "notice", "data": {"text": "hello"}}]
    finally:
        await first.shutdown()
        await second.shutdown()


@pytest.mark.asyncio
async def test_room_and_user_events_reach_only_matching_remote_connections():
    bus = {}
    first = WebSocketManager(RedisWebSocketAdapter(FakeRedis(bus), namespace="app"))
    second = WebSocketManager(RedisWebSocketAdapter(FakeRedis(bus), namespace="app"))
    room_socket, user_socket, other_socket = FakeSocket(), FakeSocket(), FakeSocket()
    second_user_socket = FakeSocket()
    await first.initialize()
    await second.initialize()
    room_id = await first.register_connection(room_socket, namespace="/chat")
    user_id = await second.register_connection(user_socket, user_id="u-7", namespace="/chat")
    await second.register_connection(other_socket, namespace="/chat")
    await first.register_connection(second_user_socket, user_id="u-7", namespace="/chat")
    await first.join_room(room_id, "chat_123", namespace="/chat")
    await second.join_room(user_id, "chat_123", namespace="/chat")

    try:
        await first.emit_to_room("chat_123", "message", {"v": 1}, namespace="/chat")
        await wait_for_messages(user_socket, 1)
        assert len(other_socket.messages) == 0

        await first.emit_to_user("u-7", "notification", {"v": 2})
        await wait_for_messages(user_socket, 2)
        assert second_user_socket.messages == [
            {"event": "notification", "data": {"v": 2}}
        ]
        assert len(other_socket.messages) == 0
        assert [item["event"] for item in user_socket.messages] == ["message", "notification"]
    finally:
        await first.shutdown()
        await second.shutdown()


@pytest.mark.asyncio
async def test_connection_target_is_local_only_and_memory_adapter_works():
    manager = WebSocketManager()
    socket = FakeSocket()
    connection_id = await manager.register_connection(socket)
    assert await manager.emit_to_connection(connection_id, "direct", 1) is True
    assert socket.messages == [{"event": "direct", "data": 1}]
    await manager.initialize()
    await manager.shutdown()


def test_envelope_validation_and_namespaced_channel():
    adapter = RedisWebSocketAdapter(FakeRedis({}), namespace="stage:chat")
    assert adapter.channel == "stage:chat:ws:events"
    RedisWebSocketAdapter._validate_envelope({
        "version": 1,
        "id": "e1",
        "publisher": "p1",
        "type": "broadcast",
        "target": {},
        "payload": {"event": "ready", "data": None},
    })
    with pytest.raises(ValueError, match="Unsupported"):
        RedisWebSocketAdapter._validate_envelope({
            "version": 2, "id": "e1", "publisher": "p1", "type": "broadcast",
            "target": {}, "payload": {"event": "ready"},
        })


@pytest.mark.asyncio
async def test_adapter_serializes_versioned_envelope_and_cleans_up_task():
    redis = FakeRedis({})
    adapter = RedisWebSocketAdapter(redis, namespace="test")
    manager = WebSocketManager(adapter)
    await manager.initialize()
    await adapter.publish("broadcast", {}, {"event": "ready", "data": None})
    channel, raw = redis.published[0]
    envelope = json.loads(raw)
    assert channel == "test:ws:events"
    assert envelope["version"] == 1
    assert envelope["publisher"] == adapter.instance_id
    assert envelope["payload"]["event"] == "ready"
    task = adapter._task
    await manager.shutdown()
    assert task.done()


@pytest.mark.asyncio
async def test_malformed_pubsub_message_does_not_stop_listener():
    bus = {}
    redis = FakeRedis(bus)
    adapter = RedisWebSocketAdapter(redis, namespace="test")
    socket = FakeSocket()
    manager = WebSocketManager(adapter)
    await manager.initialize()
    await manager.register_connection(socket)
    try:
        await redis.publish(adapter.channel, "not-json")
        await redis.publish(adapter.channel, json.dumps({
            "version": 1,
            "id": "remote-event",
            "publisher": "another-instance",
            "type": "broadcast",
            "target": {"namespace": None},
            "payload": {"event": "still-alive", "data": None},
        }))
        await wait_for_messages(socket, 1)
        assert socket.messages == [{"event": "still-alive", "data": None}]
    finally:
        await manager.shutdown()


@pytest.mark.asyncio
async def test_publish_failure_keeps_local_delivery_available():
    class BrokenRedis(FakeRedis):
        async def publish(self, channel, payload):
            raise ConnectionError("redis unavailable")

    manager = WebSocketManager(RedisWebSocketAdapter(BrokenRedis({})))
    socket = FakeSocket()
    await manager.initialize()
    await manager.register_connection(socket)
    try:
        assert await manager.broadcast_to_all("local", {"ok": True}) == 1
        assert socket.messages == [{"event": "local", "data": {"ok": True}}]
    finally:
        await manager.shutdown()


@pytest.mark.asyncio
async def test_subscription_start_failure_does_not_fail_manager_startup():
    class UnavailablePubSubRedis(FakeRedis):
        def pubsub(self):
            raise ConnectionError("redis unavailable")

    manager = WebSocketManager(RedisWebSocketAdapter(UnavailablePubSubRedis({})))
    await manager.initialize()
    assert manager._adapter_initialized is True
    await manager.shutdown()


def test_adapter_requires_managed_client_and_valid_namespace():
    with pytest.raises(ValueError):
        RedisWebSocketAdapter(None)
    with pytest.raises(ValueError):
        RedisWebSocketAdapter(FakeRedis({}), namespace="::")


def test_memory_adapter_implements_public_interface():
    from pynest.core.websocket_adapter import MemoryWebSocketAdapter

    assert isinstance(MemoryWebSocketAdapter(), WebSocketAdapter)


def test_websocket_module_injects_managed_redis_client(monkeypatch):
    clients = []

    class NativeRedis:
        @classmethod
        def from_url(cls, url, **kwargs):
            client = cls()
            clients.append(client)
            return client

        def pubsub(self):
            return FakePubSub({})

        async def publish(self, channel, payload):
            return 0

        async def aclose(self):
            self.closed = True

    monkeypatch.setattr(redis_module_impl, "_load_redis", lambda: NativeRedis)
    redis_module = RedisModule.for_root(url="redis://example/0")
    websocket_module = WebSocketModule.for_root(
        adapter="redis",
        redis=redis_module,
        namespace="integration-test",
    )

    @Module(imports=(websocket_module,))
    class AppModule:
        pass

    app = create_fastapi_app(Container(), modules=(AppModule,))
    manager = app.state.websocket_gateway_manager.room_manager
    with TestClient(app):
        assert isinstance(manager.adapter, RedisWebSocketAdapter)
        assert manager.adapter.client is clients[0]
        assert manager.adapter.channel == "integration-test:ws:events"
        assert manager._adapter_initialized is True
    assert manager._adapter_initialized is False
