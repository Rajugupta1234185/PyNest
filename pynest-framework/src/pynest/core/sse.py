
import json
from collections.abc import AsyncIterable, Iterable
from dataclasses import dataclass
from typing import Any

from fastapi.encoders import jsonable_encoder


@dataclass(frozen=True)
class SSEvent:
    """Represents one Server-Sent Event."""

    data: Any
    event: str | None = None
    id: str | None = None
    retry: int | None = None
    comment: str | None = None


def _validate_text_field(name: str, value: str | None) -> None:
    if value is None:
        return

    if not isinstance(value, str):
        raise TypeError(f"SSE '{name}' must be a string.")

    if "\r" in value or "\n" in value:
        raise ValueError(
            f"SSE '{name}' cannot contain newline characters."
        )

    if name == "id" and "\0" in value:
        raise ValueError("SSE 'id' cannot contain a null character.")


def encode_sse_event(event: Any) -> bytes:
    """
    Encode an SSEvent or ordinary data value into the SSE wire format.

    Ordinary dictionaries are treated as event data. To specify
    event metadata, use the SSEvent class.
    """

    if not isinstance(event, SSEvent):
        event = SSEvent(data=event)

    _validate_text_field("event", event.event)
    _validate_text_field("id", event.id)

    if event.retry is not None:
        if (
            isinstance(event.retry, bool)
            or not isinstance(event.retry, int)
            or event.retry < 0
        ):
            raise ValueError(
                "SSE 'retry' must be a non-negative integer."
            )

    lines = []

    if event.comment is not None:
        if not isinstance(event.comment, str):
            raise TypeError("SSE 'comment' must be a string.")

        for line in event.comment.replace(
            "\r\n", "\n"
        ).replace("\r", "\n").split("\n"):
            lines.append(f": {line}")

    if event.id is not None:
        lines.append(f"id: {event.id}")

    if event.event is not None:
        lines.append(f"event: {event.event}")

    if event.retry is not None:
        lines.append(f"retry: {event.retry}")

    data = event.data

    if isinstance(data, str):
        serialized_data = data
    else:
        serialized_data = json.dumps(
            jsonable_encoder(data),
            ensure_ascii=False,
            separators=(",", ":"),
        )

    normalized_data = serialized_data.replace(
        "\r\n", "\n"
    ).replace("\r", "\n")

    for line in normalized_data.split("\n"):
        lines.append(f"data: {line}")

    return ("\n".join(lines) + "\n\n").encode("utf-8")


async def encode_sse_stream(source):
    """
    Convert an async or synchronous iterable into an SSE byte stream.

    The source iterator is closed when streaming finishes or is
    cancelled, where the iterator supports closing.
    """

    if isinstance(source, (str, bytes, bytearray, dict)):
        raise TypeError(
            "SSE handler must return an iterable of events, "
            "not a single string, bytes, or dictionary."
        )

    if isinstance(source, AsyncIterable):

        try:
            async for event in source:
                yield encode_sse_event(event)

        finally:
            closer = getattr(source, "aclose", None)

            if closer is not None:
                await closer()

        return

    if isinstance(source, Iterable):

        iterator = iter(source)

        try:
            for event in iterator:
                yield encode_sse_event(event)

        finally:
            closer = getattr(iterator, "close", None)

            if closer is not None:
                closer()

        return

    raise TypeError(
        "SSE handler must return a synchronous or asynchronous iterable."
    )
