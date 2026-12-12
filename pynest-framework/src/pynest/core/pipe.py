
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PipeMetadata:
    parameter_name: str
    annotation: Any
    kind: Any
    controller: type
    handler: Any


class Pipe:

    async def transform(
        self,
        value,
        metadata: PipeMetadata,
    ):
        return value
