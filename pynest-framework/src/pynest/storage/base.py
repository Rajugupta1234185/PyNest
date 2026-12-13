
from abc import ABC, abstractmethod
from starlette.datastructures import UploadFile


class Storage(ABC):

    @abstractmethod
    async def save(
        self,
        file: UploadFile,
        filename: str | None = None,
    ) -> str:
        """Save an uploaded file and return its storage path."""
        raise NotImplementedError

    @abstractmethod
    async def delete(self, path: str) -> bool:
        """Delete a stored file."""
        raise NotImplementedError

    @abstractmethod
    async def exists(self, path: str) -> bool:
        """Check whether a stored file exists."""
        raise NotImplementedError
