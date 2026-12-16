
from dataclasses import dataclass
from collections.abc import Callable


ON_EVENT_ATTRIBUTE = "__pynest_on_event__"


@dataclass(frozen=True)
class EventListenerMetadata:
    event: str
    once: bool = False


def _validate_event_name(event: str) -> str:
    if not isinstance(event, str):
        raise TypeError("Event name must be a string.")

    event = event.strip()

    if not event:
        raise ValueError("Event name cannot be empty.")

    return event


def OnEvent(event: str, *, once: bool = False):
    event = _validate_event_name(event)

    if not isinstance(once, bool):
        raise TypeError("once must be a boolean.")

    metadata = EventListenerMetadata(
        event=event,
        once=once,
    )

    def decorator(handler: Callable):
        if not callable(handler):
            raise TypeError(
                "Event listener must be callable."
            )

        setattr(
            handler,
            ON_EVENT_ATTRIBUTE,
            metadata,
        )

        return handler

    return decorator
