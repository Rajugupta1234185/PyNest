
import pytest
from fastapi.testclient import TestClient
from starlette.datastructures import UploadFile

from pynest import (
    Container,
    Controller,
    Get,
    Module,
    Post,
    UploadedFile,
    UploadedFiles,
    create_fastapi_app,
)


@Controller("/files")
class FileController:

    @Post("/single")
    async def upload_single(
        self,
        file=UploadedFile(),
    ):
        return {
            "filename": file.filename,
            "content_type": file.content_type,
            "is_upload": isinstance(file, UploadFile),
        }

    @Post("/multiple")
    async def upload_multiple(
        self,
        files=UploadedFiles(),
    ):
        return {
            "count": len(files),
            "filenames": [
                file.filename for file in files
            ],
        }

    @Get("/health")
    async def health(self):
        return {"status": "ok"}


@Module(
    controllers=[FileController],
)
class FileModule:
    pass


@pytest.fixture
def client():

    app = create_fastapi_app(
        Container(),
        modules=[FileModule],
    )

    with TestClient(app) as test_client:
        yield test_client


def test_single_file_upload(client):

    response = client.post(
        "/files/single",
        files={
            "file": (
                "hello.txt",
                b"Hello PyNest",
                "text/plain",
            )
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["filename"] == "hello.txt"
    assert data["content_type"] == "text/plain"
    assert data["is_upload"] is True


def test_multiple_file_upload(client):

    response = client.post(
        "/files/multiple",
        files=[
            (
                "files",
                ("first.txt", b"First", "text/plain"),
            ),
            (
                "files",
                ("second.txt", b"Second", "text/plain"),
            ),
        ],
    )

    assert response.status_code == 200

    data = response.json()

    assert data["count"] == 2
    assert data["filenames"] == [
        "first.txt",
        "second.txt",
    ]


def test_single_upload_missing_file(client):

    response = client.post(
        "/files/single",
    )

    assert response.status_code == 422


def test_multiple_upload_missing_files(client):

    response = client.post(
        "/files/multiple",
    )

    assert response.status_code == 422


def test_upload_preserves_file_content(client):

    response = client.post(
        "/files/single",
        files={
            "file": (
                "document.txt",
                b"PyNest file content",
                "text/plain",
            )
        },
    )

    assert response.status_code == 200


def test_existing_routes_still_work(client):

    response = client.get("/files/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
    }
