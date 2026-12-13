import json
import logging
from datetime import datetime, timezone


class ConsoleFormatter(logging.Formatter):

    def __init__(self, include_timestamp=True):
        super().__init__()
        self.include_timestamp = include_timestamp

    def format(self, record):
        level = record.levelname
        message = record.getMessage()

        parts = []

        if self.include_timestamp:
            timestamp = datetime.fromtimestamp(
                record.created,
                tz=timezone.utc,
            ).astimezone().isoformat(timespec="milliseconds")

            parts.append(timestamp)

        parts.append(f"[{level}]")

        context = getattr(record, "context", None)

        if context:
            parts.append(f"[{context}]")

        parts.append(message)

        output = " ".join(parts)

        if record.exc_info:
            output += "\n" + self.formatException(record.exc_info)

        return output


class JsonFormatter(logging.Formatter):

    def __init__(self, include_timestamp=True):
        super().__init__()
        self.include_timestamp = include_timestamp

    def format(self, record):
        data = {
            "level": record.levelname.lower(),
            "message": record.getMessage(),
            "logger": record.name,
        }

        if self.include_timestamp:
            data["timestamp"] = datetime.fromtimestamp(
                record.created,
                tz=timezone.utc,
            ).astimezone().isoformat(timespec="milliseconds")

        context = getattr(record, "context", None)

        if context:
            data["context"] = context

        extra = getattr(record, "structured_data", None)

        if isinstance(extra, dict):
            data["data"] = extra

        if record.exc_info:
            data["exception"] = self.formatException(
                record.exc_info
            )

        return json.dumps(data, default=str)