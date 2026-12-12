
from datetime import datetime
from typing import Literal


SameSite = Literal["lax", "strict", "none"]


def _validate_cookie_name(name: str) -> None:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Cookie name must be a non-empty string.")


def _validate_cookie_value(value: str) -> None:
    if not isinstance(value, str):
        raise TypeError("Cookie value must be a string.")

    if "\r" in value or "\n" in value:
        raise ValueError("Invalid cookie value.")


def _validate_cookie_options(
    *,
    max_age: int | None,
    expires: datetime | str | int | None,
    path: str | None,
    domain: str | None,
    secure: bool,
    httponly: bool,
    samesite: str | None,
) -> None:
    if max_age is not None and (
        isinstance(max_age, bool) or not isinstance(max_age, int)
    ):
        raise TypeError("Cookie max_age must be an integer or None.")

    if path is not None and not isinstance(path, str):
        raise TypeError("Cookie path must be a string or None.")

    if domain is not None and not isinstance(domain, str):
        raise TypeError("Cookie domain must be a string or None.")

    if not isinstance(secure, bool):
        raise TypeError("Cookie secure must be a boolean.")

    if not isinstance(httponly, bool):
        raise TypeError("Cookie httponly must be a boolean.")

    if samesite not in (None, "lax", "strict", "none"):
        raise ValueError(
            "Cookie samesite must be 'lax', 'strict', 'none', or None."
        )

    if expires is not None and not isinstance(
        expires,
        (datetime, str, int),
    ):
        raise TypeError(
            "Cookie expires must be a datetime, string, integer, or None."
        )


def SetCookie(
    name: str,
    value: str,
    *,
    max_age: int | None = None,
    expires: datetime | str | int | None = None,
    path: str | None = "/",
    domain: str | None = None,
    secure: bool = False,
    httponly: bool = False,
    samesite: SameSite | None = "lax",
):
    _validate_cookie_name(name)
    _validate_cookie_value(value)

    _validate_cookie_options(
        max_age=max_age,
        expires=expires,
        path=path,
        domain=domain,
        secure=secure,
        httponly=httponly,
        samesite=samesite,
    )

    metadata = {
        "operation": "set",
        "name": name,
        "value": value,
        "max_age": max_age,
        "expires": expires,
        "path": path,
        "domain": domain,
        "secure": secure,
        "httponly": httponly,
        "samesite": samesite,
    }

    def decorator(target):
        existing = getattr(
            target,
            "__pynest_cookies__",
            (),
        )

        setattr(
            target,
            "__pynest_cookies__",
            (*existing, metadata),
        )

        return target

    return decorator


def ClearCookie(
    name: str,
    *,
    path: str | None = "/",
    domain: str | None = None,
    secure: bool = False,
    httponly: bool = False,
    samesite: SameSite | None = "lax",
):
    _validate_cookie_name(name)

    _validate_cookie_options(
        max_age=None,
        expires=None,
        path=path,
        domain=domain,
        secure=secure,
        httponly=httponly,
        samesite=samesite,
    )

    metadata = {
        "operation": "clear",
        "name": name,
        "path": path,
        "domain": domain,
        "secure": secure,
        "httponly": httponly,
        "samesite": samesite,
    }

    def decorator(target):
        existing = getattr(
            target,
            "__pynest_cookies__",
            (),
        )

        setattr(
            target,
            "__pynest_cookies__",
            (*existing, metadata),
        )

        return target

    return decorator
