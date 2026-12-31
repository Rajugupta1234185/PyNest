from pynest.core.websocket_rooms import WebSocketManager
from pynest.decorators.module import DynamicModule, Module


@Module(
    providers=(WebSocketManager,),
    exports=(WebSocketManager,),
)
class WebSocketModule:
    """Shared WebSocket infrastructure for feature modules."""

    @classmethod
    def for_root(
        cls,
        *,
        playground: bool = False,
        playground_path: str = "/websocket",
        adapter: str = "memory",
        redis=None,
        redis_name: str = "default",
        namespace: str = "pynest",
    ) -> DynamicModule:
        """Configure optional browser tooling for the WebSocket runtime.

        Feature modules can continue importing ``WebSocketModule`` directly.
        The returned dynamic module imports that same base module, so the
        application still receives exactly one shared WebSocketManager.
        """
        from pynest.websocket_playground.module import (
            WebSocketPlaygroundModule,
        )

        return WebSocketPlaygroundModule.for_root(
            playground=playground,
            playground_path=playground_path,
            adapter=adapter,
            redis=redis,
            redis_name=redis_name,
            namespace=namespace,
        )
