
import asyncio
import os
import re
import uuid

from pathlib import Path
from starlette.datastructures import UploadFile

from pynest.storage.base import Storage


class LocalFileStorage(Storage):

    def __init__(
        self,
        upload_dir: str | Path = "uploads",
        chunk_size: int = 1024 * 1024,
    ):
        if (
            isinstance(chunk_size, bool)
            or not isinstance(chunk_size, int)
            or chunk_size <= 0
        ):
            raise ValueError("chunk_size must be a positive integer.")

        self.upload_dir = Path(upload_dir).expanduser().resolve()
        self.chunk_size = chunk_size

        self.upload_dir.mkdir(
            parents=True,
            exist_ok=True,
        )

    @staticmethod
    def _safe_filename(filename: str) -> str:
        if not isinstance(filename, str) or not filename.strip():
            raise ValueError("Filename must be a non-empty string.")

        # Remove directory components from Windows and Unix paths.
        filename = filename.replace("\\", "/").split("/")[-1]

        # Remove unsafe characters.
        filename = re.sub(r"[^a-zA-Z0-9._-]", "_", filename)
        filename = filename.strip("._-")

        if not filename:
            raise ValueError("Invalid filename.")

        return filename

    def _resolve_path(self, filename: str) -> Path:
        safe_name = self._safe_filename(filename)
        destination = (self.upload_dir / safe_name).resolve()

        if destination.parent != self.upload_dir:
            raise ValueError("Invalid storage path.")

        return destination

    async def save(
        self,
        file: UploadFile,
        filename: str | None = None,
    ) -> str:

        if not isinstance(file, UploadFile):
            raise TypeError("file must be a Starlette UploadFile.")

        original_name = filename or file.filename or "upload"
        safe_name = self._safe_filename(original_name)

        extension = Path(safe_name).suffix
        generated_name = f"{uuid.uuid4().hex}{extension}"

        destination = self._resolve_path(generated_name)
        temporary = destination.with_name(
            f".{destination.name}.tmp"
        )

        try:
            with temporary.open("xb") as output:
                while True:
                    chunk = await file.read(self.chunk_size)

                    if not chunk:
                        break

                    await asyncio.to_thread(
                        output.write,
                        chunk,
                    )

                await asyncio.to_thread(output.flush)
                await asyncio.to_thread(os.fsync, output.fileno())

            await asyncio.to_thread(
                os.replace,
                temporary,
                destination,
            )

        except Exception:
            if temporary.exists():
                await asyncio.to_thread(temporary.unlink)
            raise

        finally:
            await file.seek(0)

        return generated_name

    async def delete(self, path: str) -> bool:
        destination = self._resolve_path(path)

        if not destination.is_file():
            return False

        await asyncio.to_thread(destination.unlink)
        return True

    async def exists(self, path: str) -> bool:
        destination = self._resolve_path(path)

        return await asyncio.to_thread(
            destination.is_file
        )
