"""Redis Pub/Sub transport for distributed WebSocketManager events."""

import asyncio
import json
import logging
import uuid

from pynest.core.websocket_adapter import WebSocketAdapter


logger = logging.getLogger("pynest.websocket.redis")


class RedisWebSocketAdapter(WebSocketAdapter):
    """Forward broadcast, room, and user events over Redis Pub/Sub.

    The supplied client is owned by RedisModule. Pub/Sub uses a dedicated
    redis-py PubSub object so ordinary commands remain available.
    """

    VERSION = 1

    def __init__(self, client, *, namespace: str = "pynest"):
        if client is None:
            raise ValueError("A managed Redis client is required.")
        if not isinstance(namespace, str) or not namespace.strip():
            raise ValueError("Redis WebSocket namespace must be non-empty.")
        self.client = client
        self.namespace = namespace.strip(":")
        if not self.namespace:
            raise ValueError("Redis WebSocket namespace must be non-empty.")
        self.channel = f"{self.namespace}:ws:events"
        self.instance_id = uuid.uuid4().hex
        self.manager = None
        self._pubsub = None
        self._task = None
        self._stopping = asyncio.Event()

    async def initialize(self, manager):
        if self._task is not None and not self._task.done():
            return
        self.manager = manager
        self._stopping.clear()
        try:
            self._pubsub = self.client.pubsub()
            await self._pubsub.subscribe(self.channel)
        except Exception:
            logger.exception(
                "Redis WebSocket subscription could not start; local delivery remains available."
            )
            failed_pubsub = self._pubsub
            self._pubsub = None
            if failed_pubsub is not None:
                try:
                    await failed_pubsub.aclose()
                except Exception:
                    logger.debug("Failed to close Redis Pub/Sub after startup error.", exc_info=True)
        self._task = asyncio.create_task(
            self._listen(), name=f"pynest-websocket-redis-{self.instance_id[:8]}"
        )

    async def publish(self, event_type: str, target: dict, payload: dict) -> None:
        envelope = {
            "version": self.VERSION,
            "id": uuid.uuid4().hex,
            "publisher": self.instance_id,
            "type": event_type,
            "target": target,
            "payload": payload,
        }
        encoded = json.dumps(envelope, separators=(",", ":"), ensure_ascii=False)
        await self.client.publish(self.channel, encoded)

    async def _listen(self):
        while not self._stopping.is_set():
            try:
                if self._pubsub is None:
                    await self._reconnect()
                    if self._pubsub is None:
                        await asyncio.sleep(1.0)
                        continue
                message = await self._pubsub.get_message(
                    ignore_subscribe_messages=True,
                    timeout=1.0,
                )
                if message is None:
                    continue
                raw = message.get("data")
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8")
                if not isinstance(raw, str):
                    raise ValueError("Redis WebSocket event must be text.")
                envelope = json.loads(raw)
                self._validate_envelope(envelope)
                if envelope["publisher"] == self.instance_id:
                    continue
                await self.manager._dispatch_adapter_event(
                    envelope["type"], envelope["target"], envelope["payload"]
                )
            except asyncio.CancelledError:
                raise
            except (ValueError, UnicodeError, TypeError, KeyError) as exc:
                logger.warning("Ignoring malformed Redis WebSocket event: %s", exc)
            except Exception:
                if self._stopping.is_set():
                    break
                logger.exception("Redis WebSocket subscription failed; retrying.")
                await asyncio.sleep(1.0)
                await self._reconnect()

    @classmethod
    def _validate_envelope(cls, envelope):
        if not isinstance(envelope, dict):
            raise ValueError("Event envelope must be an object.")
        required = {"version", "id", "publisher", "type", "target", "payload"}
        if not required.issubset(envelope):
            raise ValueError("Event envelope is missing required fields.")
        if envelope["version"] != cls.VERSION:
            raise ValueError("Unsupported event envelope version.")
        if not all(isinstance(envelope[key], str) and envelope[key] for key in ("id", "publisher", "type")):
            raise ValueError("Invalid event identity fields.")
        if not isinstance(envelope["target"], dict) or not isinstance(envelope["payload"], dict):
            raise ValueError("Event target and payload must be objects.")
        if not isinstance(envelope["payload"].get("event"), str):
            raise ValueError("Event payload is missing an event name.")

    async def _reconnect(self):
        if self._stopping.is_set():
            return
        previous = self._pubsub
        try:
            if previous is not None:
                await previous.aclose()
        except Exception:
            logger.debug("Failed to close interrupted WebSocket Pub/Sub.", exc_info=True)
        try:
            self._pubsub = self.client.pubsub()
            await self._pubsub.subscribe(self.channel)
        except Exception:
            failed = self._pubsub
            self._pubsub = None
            if failed is not None:
                try:
                    await failed.aclose()
                except Exception:
                    logger.debug("Failed to close Redis Pub/Sub after reconnect error.", exc_info=True)
            logger.exception("Could not restore Redis WebSocket subscription.")

    async def shutdown(self):
        self._stopping.set()
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        pubsub, self._pubsub = self._pubsub, None
        if pubsub is not None:
            try:
                await pubsub.unsubscribe(self.channel)
            finally:
                await pubsub.aclose()
        self.manager = None
