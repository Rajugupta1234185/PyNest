
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ParameterMetadata:
    source: str
    name: str | None = None
    default: Any = ...
    max_size: int | None = None
    allowed_types: tuple[str, ...] | None = None


@dataclass(frozen=True)
class ParameterDecorator:
    metadata: ParameterMetadata


def _validate_file_options(
    max_size: int | None,
    allowed_types: list[str] | tuple[str, ...] | None,
) -> tuple[str, ...] | None:
    if max_size is not None:
        if isinstance(max_size, bool) or not isinstance(max_size, int):
            raise TypeError("max_size must be a positive integer.")
        if max_size <= 0:
            raise ValueError("max_size must be greater than zero.")

    if allowed_types is None:
        return None

    if not isinstance(allowed_types, (list, tuple)) or not allowed_types:
        raise ValueError("allowed_types must be a non-empty list or tuple.")

    normalized = []

    for content_type in allowed_types:
        if not isinstance(content_type, str) or not content_type.strip():
            raise ValueError("Every allowed MIME type must be a non-empty string.")

        normalized_type = content_type.strip().lower()

        if "/" not in normalized_type:
            raise ValueError(
                f"Invalid MIME type: {content_type!r}"
            )

        normalized.append(normalized_type)

    return tuple(normalized)


def Param(name: str, default: Any = ...) -> ParameterDecorator:
    return ParameterDecorator(
        ParameterMetadata(source="path", name=name, default=default)
    )


def Query(name: str | None = None, default: Any = ...) -> ParameterDecorator:
    return ParameterDecorator(
        ParameterMetadata(source="query", name=name, default=default)
    )


def Body(default: Any = ...) -> ParameterDecorator:
    return ParameterDecorator(
        ParameterMetadata(source="body", default=default)
    )


def Headers(name: str | None = None, default: Any = ...) -> ParameterDecorator:
    return ParameterDecorator(
        ParameterMetadata(source="headers", name=name, default=default)
    )


def Cookie(name: str, default: Any = ...) -> ParameterDecorator:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Cookie name must be a non-empty string.")

    return ParameterDecorator(
        ParameterMetadata(source="cookie", name=name, default=default)
    )


def UploadedFile(
    name: str = "file",
    *,
    max_size: int | None = None,
    allowed_types: list[str] | tuple[str, ...] | None = None,
) -> ParameterDecorator:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Uploaded file field name must be a non-empty string.")

    normalized_types = _validate_file_options(max_size, allowed_types)

    return ParameterDecorator(
        ParameterMetadata(
            source="uploaded_file",
            name=name,
            max_size=max_size,
            allowed_types=normalized_types,
        )
    )


def UploadedFiles(
    name: str = "files",
    *,
    max_size: int | None = None,
    allowed_types: list[str] | tuple[str, ...] | None = None,
) -> ParameterDecorator:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Uploaded files field name must be a non-empty string.")

    normalized_types = _validate_file_options(max_size, allowed_types)

    return ParameterDecorator(
        ParameterMetadata(
            source="uploaded_files",
            name=name,
            max_size=max_size,
            allowed_types=normalized_types,
        )
    )


def Request() -> ParameterDecorator:
    return ParameterDecorator(ParameterMetadata(source="request"))


def CurrentUser() -> ParameterDecorator:
    return ParameterDecorator(ParameterMetadata(source="current_user"))


def Ip() -> ParameterDecorator:
    return ParameterDecorator(ParameterMetadata(source="ip"))


def ConnectedSocket() -> ParameterDecorator:
    return ParameterDecorator(
        ParameterMetadata(source="websocket")
    )


def MessageBody() -> ParameterDecorator:
    return ParameterDecorator(
        ParameterMetadata(source="message_body")
    )