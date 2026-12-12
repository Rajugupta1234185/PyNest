
from collections.abc import Iterable
from pathlib import PureWindowsPath
from starlette.datastructures import UploadFile
from fastapi import HTTPException


CHUNK_SIZE = 1024 * 1024


def validate_filename(filename: str | None) -> None:
    if not filename:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file must have a filename.",
        )

    if (
        filename in {".", ".."}
        or "\x00" in filename
        or "/" in filename
        or "\\" in filename
        or PureWindowsPath(filename).name != filename
        or any(ord(char) < 32 for char in filename)
    ):
        raise HTTPException(
            status_code=400,
            detail="Unsafe uploaded filename.",
        )


def validate_content_type(
    file: UploadFile,
    allowed_types: tuple[str, ...] | None,
) -> None:
    if allowed_types is None:
        return

    content_type = (file.content_type or "").split(";", 1)[0].strip().lower()

    if content_type not in allowed_types:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type: {content_type or 'unknown'}.",
        )


async def get_file_size(file: UploadFile) -> int:
    if file.size is not None:
        return file.size

    total = 0

    await file.seek(0)

    while True:
        chunk = await file.read(CHUNK_SIZE)

        if not chunk:
            break

        total += len(chunk)

    await file.seek(0)

    return total


async def validate_one_file(
    file: UploadFile,
    *,
    max_size: int | None,
    allowed_types: tuple[str, ...] | None,
) -> None:
    validate_filename(file.filename)
    validate_content_type(file, allowed_types)

    if max_size is not None:
        actual_size = await get_file_size(file)

        if actual_size > max_size:
            raise HTTPException(
                status_code=413,
                detail=(
                    f"File '{file.filename}' exceeds the maximum "
                    f"allowed size of {max_size} bytes."
                ),
            )


async def validate_uploaded_parameter(
    value,
    metadata,
) -> None:
    if metadata.source == "uploaded_file":
        if not isinstance(value, UploadFile):
            raise HTTPException(
                status_code=400,
                detail="Expected a single uploaded file.",
            )

        await validate_one_file(
            value,
            max_size=metadata.max_size,
            allowed_types=metadata.allowed_types,
        )
        return

    if metadata.source == "uploaded_files":
        if not isinstance(value, list):
            raise HTTPException(
                status_code=400,
                detail="Expected a list of uploaded files.",
            )

        for file in value:
            if not isinstance(file, UploadFile):
                raise HTTPException(
                    status_code=400,
                    detail="Invalid uploaded file.",
                )

            await validate_one_file(
                file,
                max_size=metadata.max_size,
                allowed_types=metadata.allowed_types,
            )
