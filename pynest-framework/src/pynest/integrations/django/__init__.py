"""Optional integration for using PyNest controllers inside Django."""

try:
    import django  # noqa: F401
except ImportError as exc:
    raise ImportError(
        "The PyNest Django integration requires Django. "
        'Install it with: pip install "pynest-framework[django]"'
    ) from exc

from .application import DjangoApplication, create_django_app

__all__ = ["DjangoApplication", "create_django_app"]
