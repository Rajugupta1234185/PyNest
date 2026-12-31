import asyncio
import logging
import uuid
from dataclasses import dataclass, field

from fastapi import WebSocket

from pynest.core.websocket_adapter import MemoryWebSocketAdapter


logger = logging.getLogger("pynest.websocket.rooms")


@dataclass
class WebSocketConnection:
    connection_id: str
    client: WebSocket
    user_id: str | None = None
    namespace: str = "/"
    gateway: type | None = None
    rooms: set[str] = field(default_factory=set)
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class WebSocketManager:
    """Application-scoped connection, user, and room registry."""

    def __init__(self, adapter=None):
        self.send_timeout = 5.0
        self.adapter = adapter or MemoryWebSocketAdapter()
        self._adapter_initialized = False
        self._connections: dict[str, WebSocketConnection] = {}
        self._client_ids: dict[WebSocket, str] = {}
        self._users: dict[str, set[str]] = {}
        self._rooms: dict[tuple[str, str], set[str]] = {}
        self._lock = asyncio.Lock()

    def set_adapter(self, adapter):
        """Select the transport before the application starts."""
        if self._adapter_initialized:
            raise RuntimeError("WebSocket adapter is already initialized.")
        from pynest.core.websocket_adapter import WebSocketAdapter

        if not isinstance(adapter, WebSocketAdapter):
            raise TypeError("adapter must implement WebSocketAdapter.")
        self.adapter = adapter

    async def initialize(self):
        if self._adapter_initialized:
            return
        await self.adapter.initialize(self)
        self._adapter_initialized = True

    async def shutdown(self):
        if not self._adapter_initialized:
            return
        self._adapter_initialized = False
        await self.adapter.shutdown()

    async def _publish(self, event_type: str, target: dict, event: str, data):
        try:
            await self.adapter.publish(
                event_type,
                target,
                {"event": event, "data": data},
            )
        except Exception:
            logger.exception(
                "WebSocket distributed publish failed; local delivery completed."
            )

    async def _dispatch_adapter_event(self, event_type, target, payload):
        event = payload.get("event")
        data = payload.get("data")
        if event_type == "broadcast":
            return await self._send_to_all_local(event, data, target.get("namespace"))
        if event_type == "room":
            return await self._send_to_room_local(
                target["room"], event, data, target.get("namespace", "/")
            )
        if event_type == "user":
            return await self._send_to_user_local(
                target["user_id"], event, data, target.get("namespace")
            )
        logger.warning("Ignoring unsupported distributed WebSocket event type %r", event_type)
        return 0

    @staticmethod
    def _validate_room(room: str):
        if not isinstance(room, str) or not room.strip():
            raise ValueError("Room name must be a non-empty string.")

    @staticmethod
    def _validate_event(event: str):
        if not isinstance(event, str) or not event.strip():
            raise ValueError("Event name must be a non-empty string.")

    @staticmethod
    def _validate_user_id(user_id: str | None):
        if user_id is not None and (
            not isinstance(user_id, str) or not user_id.strip()
        ):
            raise ValueError("user_id must be a non-empty string or None")

    def _connection_id(self, connection: str | WebSocket) -> str | None:
        if isinstance(connection, str):
            return connection if connection in self._connections else None
        return self._client_ids.get(connection)

    async def register_connection(
        self,
        client: WebSocket,
        *,
        connection_id: str | None = None,
        user_id: str | None = None,
        gateway: type | None = None,
        namespace: str = "/",
    ) -> str:
        self._validate_user_id(user_id)
        if not isinstance(namespace, str) or not namespace.startswith("/"):
            raise ValueError("namespace must be a path starting with '/'")
        connection_id = connection_id or uuid.uuid4().hex
        if not isinstance(connection_id, str) or not connection_id:
            raise ValueError("connection_id must be a non-empty string")

        async with self._lock:
            if connection_id in self._connections:
                raise ValueError(f"Connection {connection_id!r} is already registered")
            if client in self._client_ids:
                raise ValueError("WebSocket client is already registered")
            info = WebSocketConnection(
                connection_id=connection_id,
                client=client,
                user_id=user_id,
                namespace=namespace,
                gateway=gateway,
            )
            self._connections[connection_id] = info
            self._client_ids[client] = connection_id
            if user_id is not None:
                self._users.setdefault(user_id, set()).add(connection_id)
            return connection_id

    async def connect(self, client: WebSocket) -> str:
        """Backward-compatible connection registration API."""
        return await self.register_connection(client)

    async def get_connection(
        self,
        connection_id: str,
    ) -> WebSocketConnection | None:
        async with self._lock:
            return self._connections.get(connection_id)

    async def associate_user(
        self,
        connection: str | WebSocket,
        user_id: str,
    ) -> None:
        """Associate a server-authenticated identity with a connection."""
        self._validate_user_id(user_id)
        if user_id is None:
            raise ValueError("user_id must be a non-empty string")
        async with self._lock:
            connection_id = self._connection_id(connection)
            info = self._connections.get(connection_id) if connection_id else None
            if info is None:
                raise RuntimeError("WebSocket connection is not registered")
            if info.user_id == user_id:
                return
            if info.user_id is not None:
                previous = self._users.get(info.user_id)
                if previous is not None:
                    previous.discard(connection_id)
                    if not previous:
                        self._users.pop(info.user_id, None)
            info.user_id = user_id
            self._users.setdefault(user_id, set()).add(connection_id)

    async def get_connections(
        self,
        *,
        user_id: str | None = None,
        namespace: str | None = None,
    ) -> tuple[WebSocketConnection, ...]:
        async with self._lock:
            if user_id is not None:
                connection_ids = tuple(self._users.get(user_id, ()))
                connections = (self._connections[item] for item in connection_ids if item in self._connections)
            else:
                connections = iter(self._connections.values())
            return tuple(
                connection
                for connection in connections
                if namespace is None or connection.namespace == namespace
            )

    async def is_user_online(
        self,
        user_id: str,
        *,
        namespace: str | None = None,
    ) -> bool:
        return bool(await self.get_connections(user_id=user_id, namespace=namespace))

    @property
    def connection_count(self) -> int:
        return len(self._connections)

    async def user_connection_count(self, user_id: str) -> int:
        async with self._lock:
            return len(self._users.get(user_id, ()))

    async def _resolve_info(
        self,
        connection: str | WebSocket,
    ) -> WebSocketConnection | None:
        async with self._lock:
            connection_id = self._connection_id(connection)
            return self._connections.get(connection_id) if connection_id else None

    async def join_room(
        self,
        connection: str | WebSocket,
        room: str,
        *,
        namespace: str | None = None,
    ):
        self._validate_room(room)
        async with self._lock:
            connection_id = self._connection_id(connection)
            info = self._connections.get(connection_id) if connection_id else None
            if info is None:
                raise RuntimeError("WebSocket connection is not registered")
            room_namespace = namespace or info.namespace
            info.rooms.add(room)
            self._rooms.setdefault((room_namespace, room), set()).add(info.connection_id)

    async def leave_room(
        self,
        connection: str | WebSocket,
        room: str,
        *,
        namespace: str | None = None,
    ):
        self._validate_room(room)
        async with self._lock:
            connection_id = self._connection_id(connection)
            info = self._connections.get(connection_id) if connection_id else None
            room_namespace = namespace or (info.namespace if info else "/")
            members = self._rooms.get((room_namespace, room))
            if members is not None:
                members.discard(connection_id)
                if not members:
                    self._rooms.pop((room_namespace, room), None)
            if info is not None:
                info.rooms.discard(room)

    async def leave_all_rooms(self, connection: str | WebSocket):
        async with self._lock:
            connection_id = self._connection_id(connection)
            info = self._connections.get(connection_id) if connection_id else None
            if info is None:
                return
            for key, members in tuple(self._rooms.items()):
                if connection_id in members:
                    members.discard(connection_id)
                    if not members:
                        self._rooms.pop(key, None)
            info.rooms.clear()

    async def disconnect(self, connection: str | WebSocket):
        async with self._lock:
            connection_id = self._connection_id(connection)
            if connection_id is None:
                return
            info = self._connections.pop(connection_id, None)
            if info is None:
                return
            self._client_ids.pop(info.client, None)
            if info.user_id is not None:
                user_connections = self._users.get(info.user_id)
                if user_connections is not None:
                    user_connections.discard(connection_id)
                    if not user_connections:
                        self._users.pop(info.user_id, None)
            for key, members in tuple(self._rooms.items()):
                members.discard(connection_id)
                if not members:
                    self._rooms.pop(key, None)

    async def get_rooms(
        self,
        connection: str | WebSocket,
    ) -> frozenset[str]:
        info = await self._resolve_info(connection)
        return frozenset(info.rooms) if info is not None else frozenset()

    async def get_room_members(
        self,
        room: str,
        *,
        namespace: str | None = "/",
    ) -> frozenset[WebSocket]:
        self._validate_room(room)
        async with self._lock:
            ids = set()
            if namespace is None:
                for (room_namespace, room_name), members in self._rooms.items():
                    if room_name == room:
                        ids.update(members)
            else:
                ids.update(self._rooms.get((namespace, room), ()))
            return frozenset(
                self._connections[item].client
                for item in ids
                if item in self._connections
            )

    async def emit_to_room(
        self,
        room: str,
        event: str,
        data=None,
        *,
        namespace: str | None = "/",
    ) -> int:
        self._validate_room(room)
        self._validate_event(event)
        recipients_count = await self._send_to_room_local(room, event, data, namespace)
        await self._publish("room", {"room": room, "namespace": namespace}, event, data)
        return recipients_count

    async def _send_to_room_local(self, room, event, data, namespace):
        async with self._lock:
            ids = set()
            ids.update(self._rooms.get((namespace, room), ()))
            recipients = tuple(
                self._connections[item]
                for item in ids
                if item in self._connections
            )
        return await self._send(recipients, event, data)

    async def broadcast_to_room(
        self,
        room: str,
        event: str,
        data=None,
        *,
        namespace: str | None = "/",
    ) -> int:
        return await self.emit_to_room(room, event, data, namespace=namespace)

    async def emit_to_user(
        self,
        user_id: str,
        event: str,
        data=None,
        *,
        namespace: str | None = None,
    ) -> int:
        self._validate_user_id(user_id)
        if user_id is None:
            raise ValueError("user_id must be a non-empty string")
        self._validate_event(event)
        recipients_count = await self._send_to_user_local(user_id, event, data, namespace)
        await self._publish("user", {"user_id": user_id, "namespace": namespace}, event, data)
        return recipients_count

    async def _send_to_user_local(self, user_id, event, data, namespace):
        async with self._lock:
            recipients = tuple(
                self._connections[item]
                for item in self._users.get(user_id, ())
                if item in self._connections
                and (namespace is None or self._connections[item].namespace == namespace)
            )
        return await self._send(recipients, event, data)

    async def broadcast_to_all(
        self,
        event: str,
        data=None,
        *,
        namespace: str | None = None,
    ) -> int:
        self._validate_event(event)
        recipients_count = await self._send_to_all_local(event, data, namespace)
        await self._publish("broadcast", {"namespace": namespace}, event, data)
        return recipients_count

    async def _send_to_all_local(self, event, data, namespace):
        async with self._lock:
            recipients = tuple(
                info for info in self._connections.values()
                if namespace is None or info.namespace == namespace
            )
        return await self._send(recipients, event, data)

    async def emit_to_connection(self, connection, event: str, data=None) -> bool:
        """Send to one local connection; connection IDs are instance-local."""
        self._validate_event(event)
        info = await self._resolve_info(connection)
        return bool(info and await self._send((info,), event, data))

    async def broadcast(self, event: str, data=None, *, namespace: str | None = None) -> int:
        return await self.broadcast_to_all(event, data, namespace=namespace)

    async def _send(self, recipients, event: str, data) -> int:
        if not recipients:
            return 0
        message = {"event": event, "data": data}

        async def send(info):
            try:
                async with info.send_lock:
                    await asyncio.wait_for(
                        info.client.send_json(message),
                        timeout=self.send_timeout,
                    )
                return True
            except Exception:
                logger.debug("Failed to send a WebSocket event.", exc_info=True)
                return False

        results = await asyncio.gather(
            *(send(info) for info in recipients),
            return_exceptions=True,
        )
        failed = [
            info.connection_id
            for info, result in zip(recipients, results)
            if result is not True
        ]
        for connection_id in failed:
            await self.disconnect(connection_id)
        return len(recipients) - len(failed)


# Backward-compatible name retained for existing gateway code.
WebSocketRoomManager = WebSocketManager


class WebSocketGatewayBase:
    """Base class exposing application WebSocket room operations."""

    def _bind_room_manager(
        self,
        manager: WebSocketManager,
        namespace: str | None = None,
    ):
        self._pynest_room_manager = manager
        self._pynest_namespace = namespace or "/"

    def _get_room_manager(self) -> WebSocketManager:
        manager = getattr(self, "_pynest_room_manager", None)
        if manager is None:
            raise RuntimeError(
                "WebSocket room manager is not bound. Register this gateway "
                "with a PyNest application before using room operations."
            )
        return manager

    async def join_room(self, client: WebSocket, room: str):
        await self._get_room_manager().join_room(
            client, room, namespace=self._pynest_namespace
        )

    async def leave_room(self, client: WebSocket, room: str):
        await self._get_room_manager().leave_room(
            client, room, namespace=self._pynest_namespace
        )

    async def leave_all_rooms(self, client: WebSocket):
        await self._get_room_manager().leave_all_rooms(client)

    async def get_rooms(self, client: WebSocket) -> frozenset[str]:
        return await self._get_room_manager().get_rooms(client)

    async def broadcast_to_room(self, room: str, event: str, data=None) -> int:
        return await self._get_room_manager().broadcast_to_room(
            room, event, data, namespace=self._pynest_namespace
        )

    async def broadcast_to_all(self, event: str, data=None) -> int:
        return await self._get_room_manager().broadcast_to_all(
            event, data, namespace=self._pynest_namespace
        )
