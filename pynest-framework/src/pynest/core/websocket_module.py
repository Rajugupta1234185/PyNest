from pynest.core.websocket_rooms import WebSocketManager
from pynest.decorators.module import Module


@Module(
    providers=(WebSocketManager,),
    exports=(WebSocketManager,),
)
class WebSocketModule:
    """Shared WebSocket infrastructure for feature modules."""
