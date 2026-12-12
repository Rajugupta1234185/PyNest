
from abc import ABC, abstractmethod


class CanActivate(ABC):

    @abstractmethod
    def can_activate(self, context) -> bool:
        """
        Determine whether the current request can proceed.

        Return True to allow the request.
        Return False to deny the request.
        """
        raise NotImplementedError
