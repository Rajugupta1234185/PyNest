from abc import ABC, abstractmethod


class WebSocketAdapter(ABC):
    """Transport for forwarding manager events between application instances."""

    @abstractmethod
    async def initialize(self, manager) -> None:
        """Start receiving distributed events for this manager."""

    @abstractmethod
    async def publish(self, event_type: str, target: dict, payload: dict) -> None:
        """Forward a manager event to other instances."""

    @abstractmethod
    async def shutdown(self) -> None:
        """Stop all adapter resources and background tasks."""


class MemoryWebSocketAdapter(WebSocketAdapter):
    """No-op transport preserving the manager's local-only behavior."""

    async def initialize(self, manager) -> None:
        self.manager = manager

    async def publish(self, event_type: str, target: dict, payload: dict) -> None:
        return None

    async def shutdown(self) -> None:
        self.manager = None
