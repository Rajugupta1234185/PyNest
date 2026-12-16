
import inspect
import logging
from collections.abc import Callable
from dataclasses import dataclass
from fnmatch import fnmatchcase


logger = logging.getLogger("pynest.events")


@dataclass
class EventListener:
    event: str
    callback: Callable
    once: bool = False


class EventEmitter:

    def __init__(self):
        self._listeners: dict[str, list[EventListener]] = {}

    @staticmethod
    def _validate_event(event: str) -> str:
        if not isinstance(event, str):
            raise TypeError("Event name must be a string.")

        event = event.strip()

        if not event:
            raise ValueError("Event name cannot be empty.")

        return event

    def on(
        self,
        event: str,
        listener: Callable,
    ) -> Callable[[], None]:
        event = self._validate_event(event)

        if not callable(listener):
            raise TypeError("Event listener must be callable.")

        registered_listener = EventListener(
            event=event,
            callback=listener,
        )

        self._listeners.setdefault(event, []).append(
            registered_listener
        )

        def unsubscribe():
            self._remove_listener_instance(
                registered_listener
            )

        return unsubscribe

    def once(
        self,
        event: str,
        listener: Callable,
    ) -> Callable[[], None]:
        event = self._validate_event(event)

        if not callable(listener):
            raise TypeError("Event listener must be callable.")

        registered_listener = EventListener(
            event=event,
            callback=listener,
            once=True,
        )

        self._listeners.setdefault(event, []).append(
            registered_listener
        )

        def unsubscribe():
            self._remove_listener_instance(
                registered_listener
            )

        return unsubscribe

    def off(
        self,
        event: str,
        listener: Callable,
    ) -> bool:
        event = self._validate_event(event)

        listeners = self._listeners.get(event)

        if not listeners:
            return False

        for registered in listeners:
            if registered.callback is listener:
                self._remove_listener_instance(registered)
                return True

        return False

    def _remove_listener_instance(
        self,
        registered_listener: EventListener,
    ) -> bool:
        listeners = self._listeners.get(
            registered_listener.event
        )

        if not listeners:
            return False

        try:
            listeners.remove(registered_listener)
        except ValueError:
            return False

        if not listeners:
            self._listeners.pop(
                registered_listener.event,
                None,
            )

        return True

    def listener_count(self, event: str) -> int:
        event = self._validate_event(event)

        return len(self._listeners.get(event, ()))

    def remove_all_listeners(
        self,
        event: str | None = None,
    ) -> None:
        if event is None:
            self._listeners.clear()
            return

        event = self._validate_event(event)
        self._listeners.pop(event, None)

    def _get_matching_listeners(
        self,
        event: str,
    ) -> list[EventListener]:
        matching = []

        for pattern, listeners in self._listeners.items():
            if fnmatchcase(event, pattern):
                matching.extend(listeners)

        return matching

    async def emit(
        self,
        event: str,
        payload=None,
    ) -> int:
        event = self._validate_event(event)

        # Snapshot listeners so modifications during emission
        # do not affect the current iteration.
        listeners = self._get_matching_listeners(event)

        executed_count = 0

        for listener in listeners:

            # A listener might have been removed by another
            # listener during the same emission.
            current_listeners = self._listeners.get(
                listener.event,
                (),
            )

            if listener not in current_listeners:
                continue

            # Remove one-time listeners before invoking them.
            # This also prevents recursive emission from
            # invoking the same listener again.
            if listener.once:
                self._remove_listener_instance(listener)

            executed_count += 1

            try:
                result = listener.callback(payload)

                if inspect.isawaitable(result):
                    await result

            except Exception:
                logger.exception(
                    "Error executing listener for event '%s'.",
                    event,
                )

        return executed_count
