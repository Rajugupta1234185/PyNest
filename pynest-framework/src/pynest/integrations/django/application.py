"""Django URL bridge backed by PyNest's existing FastAPI HTTP pipeline."""

import asyncio
import logging
import re
import threading
from urllib.parse import urlencode, urlsplit

from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse, HttpResponseServerError
from django.http.request import RawPostDataException
from django.urls import re_path

from pynest.core.container import Container
from pynest.integrations.fastapi import create_fastapi_app


logger = logging.getLogger("pynest.django")


class DjangoApplication:
    """Mount PyNest controllers as ordinary Django URL patterns.

    Django continues to own request middleware, authentication, sessions,
    native URL resolution, and response middleware. PyNest's FastAPI-backed
    ASGI app executes the already-discovered PyNest controller routes.
    """

    def __init__(self, container=None, modules=None, **options):
        self.container = container or Container()
        self.asgi_app = create_fastapi_app(
            self.container,
            modules=modules,
            _sync_controller_threadpool=True,
            **options,
        )
        self._lifespan = None
        self._started = False
        self._starting = False
        self._start_error = None
        self._state_lock = threading.Lock()
        self.urls = [re_path(r"^(?P<path>.*)$", self._view)]

    async def _ensure_started(self):
        owner = False
        with self._state_lock:
            if self._started:
                return
            if not self._starting:
                self._starting = True
                self._start_error = None
                owner = True

        if not owner:
            while True:
                retry = False
                with self._state_lock:
                    if self._started:
                        return
                    if not self._starting:
                        if self._start_error is not None:
                            raise RuntimeError("PyNest Django startup failed.") from self._start_error
                        retry = True
                if retry:
                    return await self._ensure_started()
                await asyncio.sleep(0.005)

        try:
            self._lifespan = self.asgi_app.router.lifespan_context(self.asgi_app)
            await self._lifespan.__aenter__()
            with self._state_lock:
                self._started = True
        except Exception as exc:
            with self._state_lock:
                self._start_error = exc
            raise
        finally:
            with self._state_lock:
                self._starting = False

    async def shutdown(self):
        with self._state_lock:
            if not self._started:
                return
            self._started = False
            self._starting = True
        lifespan, self._lifespan = self._lifespan, None
        try:
            if lifespan is not None:
                await lifespan.__aexit__(None, None, None)
        finally:
            with self._state_lock:
                self._starting = False

    async def _view(self, request, path=""):
        await self._ensure_started()
        body, content_type = self._body_for_asgi(request)
        scope = self._build_scope(request, path, body, content_type)
        messages = []

        async def receive():
            if messages:
                return {"type": "http.disconnect"}
            messages.append(True)
            return {"type": "http.request", "body": body, "more_body": False}

        response_start = None
        response_body = bytearray()

        async def send(message):
            nonlocal response_start
            if message["type"] == "http.response.start":
                response_start = message
            elif message["type"] == "http.response.body":
                response_body.extend(message.get("body", b""))

        try:
            await self.asgi_app(scope, receive, send)
        except Http404:
            raise
        except PermissionDenied:
            raise
        except Exception:
            logger.exception("PyNest Django controller dispatch failed.")
            return HttpResponseServerError("Internal Server Error")

        if response_start is None:
            return HttpResponseServerError("PyNest returned no HTTP response")
        response = HttpResponse(
            bytes(response_body),
            status=response_start["status"],
        )
        for key, value in response_start.get("headers", ()):
            name = key.decode("latin-1")
            decoded = value.decode("latin-1")
            if name.lower() == "set-cookie":
                response.cookies.load(decoded)
            else:
                response[name] = decoded
        return response

    @staticmethod
    def _body_for_asgi(request):
        try:
            return request.body, None
        except RawPostDataException:
            # Django middleware may have parsed form data before this view.
            # Re-encode Django's parsed values instead of breaking the request.
            if not hasattr(request, "_post"):
                raise
            if not request.FILES:
                return urlencode(request.POST, doseq=True).encode("utf-8"), None

            content_type = request.META.get("CONTENT_TYPE", "")
            boundary_match = re.search(r"boundary=(?:\"([^\"]+)\"|([^;]+))", content_type)
            boundary = (
                boundary_match.group(1) or boundary_match.group(2).strip()
                if boundary_match
                else f"pynest-{threading.get_ident()}"
            )
            chunks = []

            def field(name, value, extra=""):
                safe_name = str(name).replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "")
                chunks.extend((
                    f"--{boundary}\r\nContent-Disposition: form-data; name=\"{safe_name}\"{extra}\r\n\r\n".encode("utf-8"),
                    value,
                    b"\r\n",
                ))

            for name, values in request.POST.lists():
                for value in values:
                    field(name, str(value).encode("utf-8"))
            for name, files in request.FILES.lists():
                for uploaded in files:
                    uploaded.seek(0)
                    contents = uploaded.read()
                    uploaded.seek(0)
                    safe_filename = (
                        str(uploaded.name)
                        .replace("\\", "\\\\")
                        .replace('"', '\\"')
                        .replace("\r", "")
                        .replace("\n", "")
                    )
                    field(
                        name,
                        contents,
                        f"; filename=\"{safe_filename}\"\r\nContent-Type: {uploaded.content_type}",
                    )
            chunks.append(f"--{boundary}--\r\n".encode("ascii"))
            return b"".join(chunks), f"multipart/form-data; boundary={boundary}"

    @staticmethod
    def _build_scope(request, path, body, content_type=None):
        headers = [
            (key.lower().encode("latin-1"), value.encode("latin-1"))
            for key, value in request.headers.items()
            if key.lower() not in {"content-length", "content-type"}
        ]
        headers.append((b"content-length", str(len(body)).encode("ascii")))
        effective_content_type = content_type or request.META.get("CONTENT_TYPE")
        if effective_content_type:
            headers.append((b"content-type", effective_content_type.encode("latin-1")))
        client_host = request.META.get("REMOTE_ADDR")
        parsed_host = urlsplit("//" + request.get_host())
        server_host = parsed_host.hostname or request.META.get("SERVER_NAME", "localhost")
        server_port = parsed_host.port or int(request.META.get("SERVER_PORT", "80"))
        path_info = request.path_info
        suffix = path.strip("/")
        root_path = path_info[:-len(suffix)] if suffix else path_info
        django_user = getattr(request, "user", None)
        return {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": request.META.get("SERVER_PROTOCOL", "HTTP/1.1").removeprefix("HTTP/"),
            "method": request.method,
            "scheme": request.scheme,
            "path": "/" + suffix,
            "raw_path": ("/" + suffix).encode("utf-8"),
            "query_string": request.META.get("QUERY_STRING", "").encode("latin-1"),
            "root_path": root_path.rstrip("/"),
            "headers": headers,
            "server": (server_host, server_port),
            "client": (client_host, 0) if client_host else None,
            "state": {
                "django_request": request,
                "user": django_user,
                "current_user": django_user,
            },
        }

def create_django_app(container=None, modules=None, **options) -> DjangoApplication:
    """Create a reusable Django URL bridge for existing project URLConfs."""
    return DjangoApplication(container=container, modules=modules, **options)
