"""Dynamic-module configuration for the WebSocket Playground."""

from dataclasses import dataclass

from pynest.core.websocket_module import WebSocketModule
from pynest.core.websocket_rooms import WebSocketManager
from pynest.decorators.module import DynamicModule, Module, Provider


@dataclass(frozen=True)
class WebSocketPlaygroundOptions:
    enabled: bool = False
    path: str = "/websocket"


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
    ) -> DynamicModule:
        if not isinstance(playground, bool):
            raise ValueError("playground must be a boolean.")

        path = _normalize_playground_path(playground_path)
        options = WebSocketPlaygroundOptions(
            enabled=playground,
            path=path,
        )

        return DynamicModule(
            module=cls,
            providers=(
                Provider(
                    provide=WebSocketPlaygroundOptions,
                    use_value=options,
                ),
            ),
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
