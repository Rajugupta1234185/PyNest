from dataclasses import dataclass


@dataclass(frozen=True)
class WebSocketGatewayMetadata:
    path: str


def WebSocketGateway(path: str = "/"):
    if not isinstance(path, str) or not path.startswith("/"):
        raise ValueError("WebSocket gateway path must start with '/'.")

    def decorator(gateway_class):
        gateway_class.__pynest_websocket_gateway__ = (
            WebSocketGatewayMetadata(path=path)
        )
        return gateway_class

    return decorator


def SubscribeMessage(event: str):
    if not isinstance(event, str) or not event.strip():
        raise ValueError("WebSocket event name must be a non-empty string.")

    def decorator(method):
        method.__pynest_subscribe_message__ = event
        return method

    return decorator