
import asyncio
import logging
from collections.abc import Mapping

from fastapi import WebSocket


logger = logging.getLogger("pynest.websocket.rooms")


class WebSocketRoomManager:
    """
    Application-level WebSocket connection and room manager.

    Each WebSocketGatewayManager owns one instance of this class.
    All gateways belonging to that application share it.
    """

    def __init__(self):
        self._connections: set[WebSocket] = set()
        self._rooms: dict[str, set[WebSocket]] = {}
        self._client_rooms: dict[WebSocket, set[str]] = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def _validate_room(room: str):
        if not isinstance(room, str) or not room.strip():
            raise ValueError("Room name must be a non-empty string.")

    @staticmethod
    def _validate_event(event: str):
        if not isinstance(event, str) or not event.strip():
            raise ValueError("Event name must be a non-empty string.")

    async def connect(self, client: WebSocket):
        async with self._lock:
            self._connections.add(client)
            self._client_rooms.setdefault(client, set())

    async def join_room(self, client: WebSocket, room: str):
        self._validate_room(room)

        async with self._lock:
            if client not in self._connections:
                raise RuntimeError(
                    "WebSocket client is not registered as connected."
                )

            self._rooms.setdefault(room, set()).add(client)
            self._client_rooms.setdefault(client, set()).add(room)

    async def leave_room(self, client: WebSocket, room: str):
        self._validate_room(room)

        async with self._lock:
            members = self._rooms.get(room)

            if members is not None:
                members.discard(client)

                if not members:
                    self._rooms.pop(room, None)

            client_rooms = self._client_rooms.get(client)

            if client_rooms is not None:
                client_rooms.discard(room)

    async def leave_all_rooms(self, client: WebSocket):
        async with self._lock:
            rooms = self._client_rooms.get(client)

            if not rooms:
                return

            for room in tuple(rooms):
                members = self._rooms.get(room)

                if members is None:
                    continue

                members.discard(client)

                if not members:
                    self._rooms.pop(room, None)

            rooms.clear()

    async def disconnect(self, client: WebSocket):
        async with self._lock:
            rooms = self._client_rooms.pop(client, set())

            for room in rooms:
                members = self._rooms.get(room)

                if members is None:
                    continue

                members.discard(client)

                if not members:
                    self._rooms.pop(room, None)

            self._connections.discard(client)

    async def get_rooms(self, client: WebSocket) -> frozenset[str]:
        async with self._lock:
            return frozenset(
                self._client_rooms.get(client, set())
            )

    async def get_room_members(
        self,
        room: str,
    ) -> frozenset[WebSocket]:
        self._validate_room(room)

        async with self._lock:
            return frozenset(self._rooms.get(room, set()))

    async def broadcast_to_room(
        self,
        room: str,
        event: str,
        data=None,
    ) -> int:
        self._validate_room(room)
        self._validate_event(event)

        async with self._lock:
            recipients = tuple(self._rooms.get(room, set()))

        return await self._broadcast(recipients, event, data)

    async def broadcast_to_all(
        self,
        event: str,
        data=None,
    ) -> int:
        self._validate_event(event)

        async with self._lock:
            recipients = tuple(self._connections)

        return await self._broadcast(recipients, event, data)

    async def _broadcast(
        self,
        recipients,
        event: str,
        data,
    ) -> int:
        if not recipients:
            return 0

        message = {
            "event": event,
            "data": data,
        }

        async def send(client):
            try:
                await client.send_json(message)
                return True

            except Exception:
                logger.debug(
                    "Failed to broadcast to a WebSocket client.",
                    exc_info=True,
                )
                return False

        results = await asyncio.gather(
            *(send(client) for client in recipients),
            return_exceptions=True,
        )

        successful = 0
        failed_clients = []

        for client, result in zip(recipients, results):
            if result is True:
                successful += 1
            else:
                failed_clients.append(client)

        # Clean up clients that could no longer receive messages.
        for client in failed_clients:
            await self.disconnect(client)

        return successful


class WebSocketGatewayBase:
    """
    Base class that exposes room operations to WebSocket gateways.

    Gateways should inherit from this class to use room methods.
    The framework binds the application-level manager automatically.
    """

    def _bind_room_manager(
        self,
        manager: WebSocketRoomManager,
    ):
        self._pynest_room_manager = manager

    def _get_room_manager(self) -> WebSocketRoomManager:
        manager = getattr(
            self,
            "_pynest_room_manager",
            None,
        )

        if manager is None:
            raise RuntimeError(
                "WebSocket room manager is not bound. "
                "Register this gateway with a Pynest application "
                "before using room operations."
            )

        return manager

    async def join_room(self, client: WebSocket, room: str):
        await self._get_room_manager().join_room(client, room)

    async def leave_room(self, client: WebSocket, room: str):
        await self._get_room_manager().leave_room(client, room)

    async def leave_all_rooms(self, client: WebSocket):
        await self._get_room_manager().leave_all_rooms(client)

    async def get_rooms(self, client: WebSocket) -> frozenset[str]:
        return await self._get_room_manager().get_rooms(client)

    async def broadcast_to_room(
        self,
        room: str,
        event: str,
        data=None,
    ) -> int:
        return await self._get_room_manager().broadcast_to_room(
            room,
            event,
            data,
        )

    async def broadcast_to_all(
        self,
        event: str,
        data=None,
    ) -> int:
        return await self._get_room_manager().broadcast_to_all(
            event,
            data,
        )
