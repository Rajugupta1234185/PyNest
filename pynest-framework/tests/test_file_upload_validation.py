
import pytest
from fastapi.testclient import TestClient

from pynest import (
    Container,
    Controller,
    Module,
    Post,
    UploadedFile,
    UploadedFiles,
    create_fastapi_app,
)


@Controller("/validation")
class FileValidationController:

    @Post("/image")
    async def upload_image(
        self,
        file=UploadedFile(
            max_size=1024,
            allowed_types=["image/png", "image/jpeg"],
        ),
    ):
        return {
            "filename": file.filename,
            "content_type": file.content_type,
        }

    @Post("/document")
    async def upload_document(
        self,
        file=UploadedFile(max_size=5),
    ):
        return {"filename": file.filename}

    @Post("/multiple")
    async def upload_multiple(
        self,
        files=UploadedFiles(
            max_size=1024,
            allowed_types=["image/png", "image/jpeg"],
        ),
    ):
        return {
            "count": len(files),
            "filenames": [file.filename for file in files],
        }


@Module(controllers=[FileValidationController])
class FileValidationModule:
    pass


@pytest.fixture
def client():
    app = create_fastapi_app(
        Container(),
        modules=[FileValidationModule],
    )

    with TestClient(app) as test_client:
        yield test_client


def test_accepts_valid_image(client):
    response = client.post(
        "/validation/image",
        files={
            "file": (
                "photo.png",
                b"image data",
                "image/png",
            )
        },
    )

    assert response.status_code == 200
    assert response.json()["filename"] == "photo.png"


def test_rejects_disallowed_mime_type(client):
    response = client.post(
        "/validation/image",
        files={
            "file": (
                "document.txt",
                b"some text",
                "text/plain",
            )
        },
    )

    assert response.status_code == 415


def test_rejects_file_exceeding_maximum_size(client):
    response = client.post(
        "/validation/document",
        files={
            "file": (
                "large.txt",
                b"123456789",
                "text/plain",
            )
        },
    )

    assert response.status_code == 413


def test_accepts_file_at_maximum_size(client):
    response = client.post(
        "/validation/document",
        files={
            "file": (
                "small.txt",
                b"12345",
                "text/plain",
            )
        },
    )

    assert response.status_code == 200


def test_rejects_unsafe_filename(client):
    response = client.post(
        "/validation/image",
        files={
            "file": (
                "../malicious.png",
                b"image data",
                "image/png",
            )
        },
    )

    assert response.status_code == 400


def test_validates_every_file_in_multiple_upload(client):
    response = client.post(
        "/validation/multiple",
        files=[
            (
                "files",
                ("first.png", b"first", "image/png"),
            ),
            (
                "files",
                ("second.txt", b"second", "text/plain"),
            ),
        ],
    )

    assert response.status_code == 415


def test_accepts_multiple_valid_files(client):
    response = client.post(
        "/validation/multiple",
        files=[
            (
                "files",
                ("first.png", b"first", "image/png"),
            ),
            (
                "files",
                ("second.jpg", b"second", "image/jpeg"),
            ),
        ],
    )

    assert response.status_code == 200
    assert response.json()["count"] == 2


def test_rejects_oversized_file_in_multiple_upload(client):
    response = client.post(
        "/validation/multiple",
        files=[
            (
                "files",
                ("first.png", b"first", "image/png"),
            ),
            (
                "files",
                ("second.png", b"x" * 2048, "image/png"),
            ),
        ],
    )

    assert response.status_code == 413
