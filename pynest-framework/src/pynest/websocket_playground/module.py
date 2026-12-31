"""Dynamic-module configuration for the WebSocket Playground."""

from dataclasses import dataclass
from collections.abc import Mapping

from pynest.core.websocket_module import WebSocketModule
from pynest.core.websocket_rooms import WebSocketManager
from pynest.core.websocket_adapter import MemoryWebSocketAdapter, WebSocketAdapter
from pynest.decorators.module import DynamicModule, Module, Provider


@dataclass(frozen=True)
class WebSocketPlaygroundOptions:
    enabled: bool = False
    path: str = "/websocket"
    adapter: str = "memory"
    namespace: str = "pynest"
    redis_name: str = "default"


@Module(
    imports=(WebSocketModule,),
    exports=(WebSocketManager,),
)
class WebSocketPlaygroundModule:
    """Configuration module that preserves the shared socket manager."""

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
        if not isinstance(playground, bool):
            raise ValueError("playground must be a boolean.")

        path = _normalize_playground_path(playground_path)
        if adapter not in {"memory", "redis"}:
            raise ValueError("adapter must be 'memory' or 'redis'.")
        if not isinstance(namespace, str) or not namespace.strip().strip(":"):
            raise ValueError("namespace must be a non-empty string.")
        namespace = namespace.strip().strip(":")
        if not isinstance(redis_name, str) or not redis_name.strip():
            raise ValueError("redis_name must be a non-empty string.")
        imports = ()
        adapter_provider = Provider(
            provide=WebSocketAdapter,
            use_class=MemoryWebSocketAdapter,
        )
        if adapter == "redis":
            from pynest.integrations.redis import RedisModule, get_redis_client_token
            from pynest.integrations.redis.websocket_adapter import RedisWebSocketAdapter

            if isinstance(redis, Mapping):
                redis_url = redis.get("url")
                if not isinstance(redis_url, str) or not redis_url.strip():
                    raise ValueError("redis configuration requires a non-empty url.")
                redis_name = redis.get("name", redis_name)
                redis_module = RedisModule.for_root(
                    url=redis_url,
                    name=redis_name,
                    client_options=redis.get("client_options"),
                )
            elif isinstance(redis, DynamicModule):
                redis_module = redis
            else:
                raise ValueError(
                    "adapter='redis' requires redis=RedisModule.for_root(...) "
                    "or a mapping containing url."
                )

            imports = (redis_module,)
            redis_token = get_redis_client_token(redis_name)

            def create_redis_adapter(client):
                return RedisWebSocketAdapter(client, namespace=namespace)

            adapter_provider = Provider(
                provide=WebSocketAdapter,
                use_factory=create_redis_adapter,
                inject=(redis_token,),
            )

        options = WebSocketPlaygroundOptions(
            enabled=playground,
            path=path,
            adapter=adapter,
            namespace=namespace.strip(":"),
            redis_name=redis_name,
        )

        return DynamicModule(
            module=cls,
            providers=(
                Provider(
                    provide=WebSocketPlaygroundOptions,
                    use_value=options,
                ),
                adapter_provider,
            ),
            imports=imports,
            exports=(WebSocketManager, WebSocketAdapter),
        )


def _normalize_playground_path(path: str) -> str:
    if not isinstance(path, str) or not path.startswith("/"):
        raise ValueError("playground_path must start with '/'.")

    normalized = path.rstrip("/")
    if (
        not normalized
        or "//" in normalized
        or "?" in normalized
        or "#" in normalized
        or "\\" in normalized
        or any(part in {".", ".."} for part in normalized.split("/"))
    ):
        raise ValueError("playground_path must be a valid absolute URL path.")

    return normalized
