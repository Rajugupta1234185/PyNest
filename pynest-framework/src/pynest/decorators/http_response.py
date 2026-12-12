
from fastapi import status


def _validate_status_code(status_code: int) -> None:
    if (
        isinstance(status_code, bool)
        or not isinstance(status_code, int)
        or not 100 <= status_code <= 599
    ):
        raise ValueError(
            "HTTP status code must be an integer between 100 and 599."
        )


def HttpCode(status_code: int):
    """
    Set the HTTP status code for a route.
    """

    _validate_status_code(status_code)

    def decorator(target):
        setattr(
            target,
            "__pynest_http_code__",
            status_code,
        )
        return target

    return decorator


def Header(name: str, value: str):
    """
    Add a response header to a route.

    Multiple @Header decorators can be stacked.
    """

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Header name must be a non-empty string.")

    if not isinstance(value, str):
        raise TypeError("Header value must be a string.")

    if "\r" in name or "\n" in name or ":" in name:
        raise ValueError("Invalid HTTP header name.")

    if "\r" in value or "\n" in value:
        raise ValueError("Invalid HTTP header value.")

    def decorator(target):
        existing_headers = getattr(
            target,
            "__pynest_headers__",
            (),
        )

        setattr(
            target,
            "__pynest_headers__",
            (*existing_headers, (name, value)),
        )

        return target

    return decorator


def Redirect(
    url: str,
    status_code: int = status.HTTP_302_FOUND,
):
    """
    Redirect a route to another URL.
    """

    if not isinstance(url, str) or not url.strip():
        raise ValueError("Redirect URL must be a non-empty string.")

    _validate_status_code(status_code)

    if not 300 <= status_code <= 399:
        raise ValueError(
            "Redirect status code must be between 300 and 399."
        )

    def decorator(target):
        setattr(
            target,
            "__pynest_redirect__",
            {
                "url": url,
                "status_code": status_code,
            },
        )
        return target

    return decorator
