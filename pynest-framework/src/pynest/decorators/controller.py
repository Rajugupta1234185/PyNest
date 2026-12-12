
from dataclasses import dataclass


@dataclass
class ControllerMetadata:
    prefix: str = ""


def Controller(prefix: str = ""):

    def decorator(controller_class):

        controller_class.__pynest_controller__ = (
            ControllerMetadata(prefix=prefix)
        )

        return controller_class

    return decorator
