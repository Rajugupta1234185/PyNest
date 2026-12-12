from abc import ABC, abstractmethod


class ExceptionFilter(ABC):

    @abstractmethod
    def catch(self, exception: Exception, context):
        raise NotImplementedError