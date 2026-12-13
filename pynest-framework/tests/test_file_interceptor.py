
import io

import pytest
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from pynest.interceptors.file_interceptor import (
    FileInterceptor,
    FilesInterceptor,
)


class FakeForm:

    def __init__(self, data=None):
        self.data = data or {}

    def getlist(self, name):
        value = self.data.get(name, [])

        if not isinstance(value, list):
            return [value]

        return value


class FakeRequest:

    def __init__(self, form):
        self._form = form

    async def form(self):
        return self._form


class FakeHttpContext:

    def __init__(self, request):
        self.request = request

    def get_request(self):
        return self.request


class FakeExecutionContext:

    def __init__(self, request):
        self.http_context = FakeHttpContext(request)

    def switch_to_http(self):
        return self.http_context


def make_file(filename="test.txt", content=b"hello"):
    return UploadFile(
        filename=filename,
        file=io.BytesIO(content),
    )


async def execute_interceptor(interceptor_class, request):
    interceptor = interceptor_class()
    context = FakeExecutionContext(request)

    called = False

    async def next_handler():
        nonlocal called
        called = True
        return {"success": True}

    result = await interceptor.intercept(
        context,
        next_handler,
    )

    return result, called


# --------------------------------------------------
# FileInterceptor
# --------------------------------------------------

@pytest.mark.asyncio
async def test_file_interceptor_accepts_single_file():
    file = make_file()

    request = FakeRequest(
        FakeForm({"file": [file]})
    )

    result, called = await execute_interceptor(
        FileInterceptor("file"),
        request,
    )

    assert result == {"success": True}
    assert called is True


@pytest.mark.asyncio
async def test_file_interceptor_allows_missing_file():
    request = FakeRequest(FakeForm())

    result, called = await execute_interceptor(
        FileInterceptor("file"),
        request,
    )

    assert result == {"success": True}
    assert called is True


@pytest.mark.asyncio
async def test_file_interceptor_rejects_multiple_files():
    request = FakeRequest(
        FakeForm({
            "file": [
                make_file("first.txt"),
                make_file("second.txt"),
            ]
        })
    )

    interceptor = FileInterceptor("file")

    with pytest.raises(HTTPException) as exc:
        await execute_interceptor(interceptor, request)

    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_file_interceptor_ignores_non_file_fields():
    request = FakeRequest(
        FakeForm({
            "file": ["not a file"],
            "username": ["raju"],
        })
    )

    result, called = await execute_interceptor(
        FileInterceptor("file"),
        request,
    )

    assert result == {"success": True}
    assert called is True


# --------------------------------------------------
# FilesInterceptor
# --------------------------------------------------

@pytest.mark.asyncio
async def test_files_interceptor_accepts_multiple_files():
    request = FakeRequest(
        FakeForm({
            "files": [
                make_file("first.txt"),
                make_file("second.txt"),
                make_file("third.txt"),
            ]
        })
    )

    result, called = await execute_interceptor(
        FilesInterceptor("files", max_count=5),
        request,
    )

    assert result == {"success": True}
    assert called is True


@pytest.mark.asyncio
async def test_files_interceptor_allows_missing_files():
    request = FakeRequest(FakeForm())

    result, called = await execute_interceptor(
        FilesInterceptor("files"),
        request,
    )

    assert result == {"success": True}
    assert called is True


@pytest.mark.asyncio
async def test_files_interceptor_rejects_exceeding_max_count():
    request = FakeRequest(
        FakeForm({
            "files": [
                make_file("first.txt"),
                make_file("second.txt"),
                make_file("third.txt"),
            ]
        })
    )

    interceptor = FilesInterceptor(
        "files",
        max_count=2,
    )

    with pytest.raises(HTTPException) as exc:
        await execute_interceptor(interceptor, request)

    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_files_interceptor_ignores_non_file_fields():
    request = FakeRequest(
        FakeForm({
            "files": [
                make_file("first.txt"),
                "not a file",
            ]
        })
    )

    result, called = await execute_interceptor(
        FilesInterceptor("files", max_count=1),
        request,
    )

    assert result == {"success": True}
    assert called is True


# --------------------------------------------------
# Configuration validation
# --------------------------------------------------

def test_file_interceptor_rejects_empty_field_name():
    with pytest.raises(ValueError):
        FileInterceptor("")


def test_file_interceptor_rejects_non_string_field_name():
    with pytest.raises(ValueError):
        FileInterceptor(None)


def test_files_interceptor_rejects_empty_field_name():
    with pytest.raises(ValueError):
        FilesInterceptor("")


def test_files_interceptor_rejects_zero_max_count():
    with pytest.raises(ValueError):
        FilesInterceptor("files", max_count=0)


def test_files_interceptor_rejects_negative_max_count():
    with pytest.raises(ValueError):
        FilesInterceptor("files", max_count=-1)


def test_files_interceptor_rejects_boolean_max_count():
    with pytest.raises(TypeError):
        FilesInterceptor("files", max_count=True)


def test_files_interceptor_rejects_non_integer_max_count():
    with pytest.raises(TypeError):
        FilesInterceptor("files", max_count=2.5)


# --------------------------------------------------
# Interceptor class compatibility
# --------------------------------------------------

def test_file_interceptor_returns_interceptor_class():
    from pynest.core.interceptor import Interceptor

    interceptor_class = FileInterceptor("file")

    assert isinstance(interceptor_class, type)
    assert issubclass(interceptor_class, Interceptor)


def test_files_interceptor_returns_interceptor_class():
    from pynest.core.interceptor import Interceptor

    interceptor_class = FilesInterceptor("files")

    assert isinstance(interceptor_class, type)
    assert issubclass(interceptor_class, Interceptor)


def test_file_interceptor_preserves_field_name():
    interceptor_class = FileInterceptor("avatar")

    assert interceptor_class.field_name == "avatar"


def test_files_interceptor_preserves_configuration():
    interceptor_class = FilesInterceptor(
        "documents",
        max_count=8,
    )

    assert interceptor_class.field_name == "documents"
    assert interceptor_class.max_count == 8
