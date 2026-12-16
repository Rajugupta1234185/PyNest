
import pytest

from pynest import Container, Module, Injectable, Provider
from pynest.core.module_registry import ModuleRegistry
from pynest.events import EventEmitter, OnEvent
from pynest.events.event_discovery import EventDiscovery
from pynest.events.event_module import EventEmitterModule


class UserListener:

    def __init__(self):
        self.received = []

    @OnEvent("user.created")
    async def handle_user_created(self, payload):
        self.received.append(payload)


@Module(
    imports=(EventEmitterModule,),
    providers=(UserListener,),
)
class AppModule:
    pass


@pytest.fixture
def setup_discovery():
    container = Container()
    registry = ModuleRegistry(container)
    registry.register(AppModule)

    emitter = registry.resolve(AppModule, EventEmitter)
    discovery = EventDiscovery(registry, emitter)

    return registry, emitter, discovery


@pytest.mark.asyncio
async def test_discovers_decorated_event_handlers(setup_discovery):
    registry, emitter, discovery = setup_discovery

    count = await discovery.discover()

    assert count == 1

    listener = await registry.resolve_async(
        AppModule,
        UserListener,
    )

    payload = {"id": 1}

    await emitter.emit("user.created", payload)

    assert listener.received == [payload]


@pytest.mark.asyncio
async def test_discovery_is_idempotent(setup_discovery):
    _, _, discovery = setup_discovery

    first_count = await discovery.discover()
    second_count = await discovery.discover()

    assert first_count == 1
    assert second_count == 0


@pytest.mark.asyncio
async def test_discovered_listener_runs_only_once_when_decorated_once():

    received = []

    class OnceListener:

        @OnEvent("user.deleted", once=True)
        async def handle(self, payload):
            received.append(payload)

    @Module(
        imports=(EventEmitterModule,),
        providers=(OnceListener,),
    )
    class OnceAppModule:
        pass

    registry = ModuleRegistry(Container())
    registry.register(OnceAppModule)

    emitter = registry.resolve(
        OnceAppModule,
        EventEmitter,
    )

    discovery = EventDiscovery(registry, emitter)

    assert await discovery.discover() == 1

    await emitter.emit("user.deleted", 1)
    await emitter.emit("user.deleted", 2)

    assert received == [1]


@pytest.mark.asyncio
async def test_close_unregisters_discovered_listeners(setup_discovery):
    _, emitter, discovery = setup_discovery

    assert await discovery.discover() == 1
    assert emitter.listener_count("user.created") == 1

    await discovery.close()

    assert emitter.listener_count("user.created") == 0


@pytest.mark.asyncio
async def test_close_is_safe_to_call_multiple_times(setup_discovery):
    _, _, discovery = setup_discovery

    await discovery.discover()

    await discovery.close()
    await discovery.close()

    assert True


@pytest.mark.asyncio
async def test_discovery_can_run_again_after_close(setup_discovery):
    _, emitter, discovery = setup_discovery

    assert await discovery.discover() == 1

    await discovery.close()

    assert await discovery.discover() == 1
    assert emitter.listener_count("user.created") == 1


@pytest.mark.asyncio
async def test_discovers_value_provider():
    received = []

    class ValueListener:

        @OnEvent("value.created")
        async def handle(self, payload):
            received.append(payload)

    instance = ValueListener()

    @Module(
        imports=(EventEmitterModule,),
        providers=(
            Provider(
                provide=ValueListener,
                use_value=instance,
            ),
        ),
    )
    class ValueAppModule:
        pass

    registry = ModuleRegistry(Container())
    registry.register(ValueAppModule)

    emitter = registry.resolve(ValueAppModule, EventEmitter)
    discovery = EventDiscovery(registry, emitter)

    assert await discovery.discover() == 1

    await emitter.emit("value.created", "hello")

    assert received == ["hello"]


@pytest.mark.asyncio
async def test_request_scoped_listener_is_rejected():

    class RequestListener:

        @OnEvent("request.event")
        async def handle(self, payload):
            pass

    RequestListener.__pynest_scope__ = "request"

    @Module(
        imports=(EventEmitterModule,),
        providers=(RequestListener,),
    )
    class RequestAppModule:
        pass

    registry = ModuleRegistry(Container())
    registry.register(RequestAppModule)

    emitter = registry.resolve(RequestAppModule, EventEmitter)
    discovery = EventDiscovery(registry, emitter)

    with pytest.raises(Exception):
        await discovery.discover()

    assert emitter.listener_count("request.event") == 0
