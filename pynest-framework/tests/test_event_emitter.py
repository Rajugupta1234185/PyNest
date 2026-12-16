
import pytest

from pynest.events import EventEmitter, OnEvent


# --------------------------------------------------
# Event registration and emission
# --------------------------------------------------

@pytest.mark.asyncio
async def test_emit_calls_registered_sync_listener():
    emitter = EventEmitter()
    received = []

    def listener(payload):
        received.append(payload)

    emitter.on("user.created", listener)

    count = await emitter.emit(
        "user.created",
        {"user_id": 1},
    )

    assert count == 1
    assert received == [{"user_id": 1}]


@pytest.mark.asyncio
async def test_emit_calls_registered_async_listener():
    emitter = EventEmitter()
    received = []

    async def listener(payload):
        received.append(payload)

    emitter.on("user.created", listener)

    count = await emitter.emit(
        "user.created",
        {"user_id": 1},
    )

    assert count == 1
    assert received == [{"user_id": 1}]


@pytest.mark.asyncio
async def test_emit_calls_multiple_listeners():
    emitter = EventEmitter()
    received = []

    def first(payload):
        received.append(("first", payload))

    async def second(payload):
        received.append(("second", payload))

    emitter.on("user.created", first)
    emitter.on("user.created", second)

    count = await emitter.emit(
        "user.created",
        {"user_id": 1},
    )

    assert count == 2
    assert received == [
        ("first", {"user_id": 1}),
        ("second", {"user_id": 1}),
    ]


@pytest.mark.asyncio
async def test_emit_returns_zero_without_listeners():
    emitter = EventEmitter()

    count = await emitter.emit("user.created", {})

    assert count == 0


@pytest.mark.asyncio
async def test_emit_preserves_listener_registration_order():
    emitter = EventEmitter()
    received = []

    emitter.on("task.completed", lambda _: received.append(1))
    emitter.on("task.completed", lambda _: received.append(2))
    emitter.on("task.completed", lambda _: received.append(3))

    await emitter.emit("task.completed", {})

    assert received == [1, 2, 3]


# --------------------------------------------------
# Listener management
# --------------------------------------------------

def test_on_returns_unsubscribe_callback():
    emitter = EventEmitter()

    def listener(payload):
        pass

    unsubscribe = emitter.on("user.created", listener)

    assert callable(unsubscribe)


@pytest.mark.asyncio
async def test_unsubscribe_removes_listener():
    emitter = EventEmitter()
    received = []

    def listener(payload):
        received.append(payload)

    unsubscribe = emitter.on("user.created", listener)

    unsubscribe()

    count = await emitter.emit("user.created", {})

    assert count == 0
    assert received == []


def test_off_removes_registered_listener():
    emitter = EventEmitter()

    def listener(payload):
        pass

    emitter.on("user.created", listener)

    removed = emitter.off("user.created", listener)

    assert removed is True
    assert emitter.listener_count("user.created") == 0


def test_off_returns_false_for_unknown_listener():
    emitter = EventEmitter()

    def listener(payload):
        pass

    assert emitter.off("user.created", listener) is False


def test_listener_count():
    emitter = EventEmitter()

    emitter.on("user.created", lambda _: None)
    emitter.on("user.created", lambda _: None)
    emitter.on("user.deleted", lambda _: None)

    assert emitter.listener_count("user.created") == 2
    assert emitter.listener_count("user.deleted") == 1
    assert emitter.listener_count("unknown") == 0


def test_remove_all_listeners_for_one_event():
    emitter = EventEmitter()

    emitter.on("user.created", lambda _: None)
    emitter.on("user.created", lambda _: None)
    emitter.on("user.deleted", lambda _: None)

    emitter.remove_all_listeners("user.created")

    assert emitter.listener_count("user.created") == 0
    assert emitter.listener_count("user.deleted") == 1


def test_remove_all_listeners_globally():
    emitter = EventEmitter()

    emitter.on("user.created", lambda _: None)
    emitter.on("user.deleted", lambda _: None)

    emitter.remove_all_listeners()

    assert emitter.listener_count("user.created") == 0
    assert emitter.listener_count("user.deleted") == 0


# --------------------------------------------------
# One-time listeners
# --------------------------------------------------

@pytest.mark.asyncio
async def test_once_listener_runs_only_once():
    emitter = EventEmitter()
    received = []

    emitter.once(
        "user.created",
        lambda payload: received.append(payload),
    )

    await emitter.emit("user.created", {"id": 1})
    await emitter.emit("user.created", {"id": 2})

    assert received == [{"id": 1}]


# --------------------------------------------------
# Wildcard listeners
# --------------------------------------------------

@pytest.mark.asyncio
async def test_wildcard_listener_matches_event_pattern():
    emitter = EventEmitter()
    received = []

    emitter.on(
        "user.*",
        lambda payload: received.append(payload),
    )

    await emitter.emit("user.created", {"id": 1})
    await emitter.emit("user.deleted", {"id": 2})
    await emitter.emit("order.created", {"id": 3})

    assert received == [
        {"id": 1},
        {"id": 2},
    ]


@pytest.mark.asyncio
async def test_global_wildcard_listener_receives_all_events():
    emitter = EventEmitter()
    received = []

    emitter.on(
        "*",
        lambda payload: received.append(payload),
    )

    await emitter.emit("user.created", {"id": 1})
    await emitter.emit("order.created", {"id": 2})

    assert received == [
        {"id": 1},
        {"id": 2},
    ]


# --------------------------------------------------
# Error handling
# --------------------------------------------------

@pytest.mark.asyncio
async def test_listener_exception_does_not_stop_other_listeners():
    emitter = EventEmitter()
    received = []

    def failing_listener(payload):
        raise RuntimeError("Listener failed")

    def successful_listener(payload):
        received.append(payload)

    emitter.on("user.created", failing_listener)
    emitter.on("user.created", successful_listener)

    count = await emitter.emit("user.created", {"id": 1})

    assert count == 2
    assert received == [{"id": 1}]


@pytest.mark.asyncio
async def test_emit_handles_async_listener_exception():
    emitter = EventEmitter()
    received = []

    async def failing_listener(payload):
        raise RuntimeError("Async listener failed")

    async def successful_listener(payload):
        received.append(payload)

    emitter.on("user.created", failing_listener)
    emitter.on("user.created", successful_listener)

    count = await emitter.emit("user.created", {"id": 1})

    assert count == 2
    assert received == [{"id": 1}]


# --------------------------------------------------
# Event validation
# --------------------------------------------------

@pytest.mark.parametrize(
    "event",
    ["", "   ", None, 123, [], {}],
)
def test_on_rejects_invalid_event_names(event):
    emitter = EventEmitter()

    with pytest.raises((TypeError, ValueError)):
        emitter.on(event, lambda _: None)


@pytest.mark.parametrize(
    "event",
    ["", "   ", None, 123, [], {}],
)
def test_emit_rejects_invalid_event_names(event):
    emitter = EventEmitter()

    with pytest.raises((TypeError, ValueError)):
        # emit is async; validation occurs when awaited.
        import asyncio
        asyncio.run(emitter.emit(event, {}))


def test_on_rejects_non_callable_listener():
    emitter = EventEmitter()

    with pytest.raises(TypeError):
        emitter.on("user.created", "not callable")


# --------------------------------------------------
# Decorator metadata
# --------------------------------------------------

def test_on_event_attaches_metadata():
    class UserListener:

        @OnEvent("user.created")
        def handle_user_created(self, payload):
            pass

    handler = UserListener.handle_user_created

    metadata = getattr(
        handler,
        "__pynest_on_event__",
    )

    assert metadata.event == "user.created"
    assert metadata.once is False


def test_on_event_supports_once_option():
    class UserListener:

        @OnEvent("user.created", once=True)
        def handle_user_created(self, payload):
            pass

    metadata = UserListener.handle_user_created.__pynest_on_event__

    assert metadata.event == "user.created"
    assert metadata.once is True


@pytest.mark.parametrize(
    "event",
    ["", "   ", None, 123],
)
def test_on_event_rejects_invalid_event_names(event):
    with pytest.raises((TypeError, ValueError)):
        OnEvent(event)
