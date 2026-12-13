
import pytest

from pathlib import Path
from starlette.datastructures import UploadFile

from pynest.storage import Storage, LocalFileStorage


def make_file(
    filename="test.txt",
    content=b"Hello PyNest!",
):
    from io import BytesIO

    return UploadFile(
        filename=filename,
        file=BytesIO(content),
    )


@pytest.fixture
def storage(tmp_path):
    return LocalFileStorage(
        upload_dir=tmp_path / "uploads"
    )


# --------------------------------------------------
# Storage initialization
# --------------------------------------------------

def test_storage_creates_upload_directory(tmp_path):
    upload_dir = tmp_path / "new_uploads"

    LocalFileStorage(upload_dir=upload_dir)

    assert upload_dir.exists()
    assert upload_dir.is_dir()


def test_storage_accepts_path_object(tmp_path):
    upload_dir = tmp_path / "uploads"

    storage = LocalFileStorage(upload_dir=upload_dir)

    assert storage.upload_dir == upload_dir.resolve()


def test_storage_rejects_invalid_chunk_size(tmp_path):
    with pytest.raises(ValueError):
        LocalFileStorage(
            upload_dir=tmp_path,
            chunk_size=0,
        )


def test_storage_rejects_boolean_chunk_size(tmp_path):
    with pytest.raises(ValueError):
        LocalFileStorage(
            upload_dir=tmp_path,
            chunk_size=True,
        )


# --------------------------------------------------
# Interface
# --------------------------------------------------

def test_local_storage_implements_storage():
    storage = LocalFileStorage()

    assert isinstance(storage, Storage)


# --------------------------------------------------
# Save files
# --------------------------------------------------

@pytest.mark.asyncio
async def test_save_file(storage):
    file = make_file()

    saved_path = await storage.save(file)

    destination = storage.upload_dir / saved_path

    assert destination.exists()
    assert destination.read_bytes() == b"Hello PyNest!"


@pytest.mark.asyncio
async def test_save_generates_unique_filenames(storage):
    first = await storage.save(
        make_file("document.txt")
    )

    second = await storage.save(
        make_file("document.txt")
    )

    assert first != second


@pytest.mark.asyncio
async def test_save_preserves_file_extension(storage):
    saved_path = await storage.save(
        make_file("document.pdf")
    )

    assert Path(saved_path).suffix == ".pdf"


@pytest.mark.asyncio
async def test_save_supports_custom_filename(storage):
    saved_path = await storage.save(
        make_file("original.txt"),
        filename="custom.pdf",
    )

    assert Path(saved_path).suffix == ".pdf"


@pytest.mark.asyncio
async def test_save_empty_file(storage):
    saved_path = await storage.save(
        make_file(content=b"")
    )

    destination = storage.upload_dir / saved_path

    assert destination.exists()
    assert destination.read_bytes() == b""


@pytest.mark.asyncio
async def test_save_resets_file_pointer(storage):
    file = make_file()

    await storage.save(file)

    assert file.file.tell() == 0


@pytest.mark.asyncio
async def test_save_rejects_invalid_file(storage):
    with pytest.raises(TypeError):
        await storage.save("not a file")


@pytest.mark.asyncio
async def test_save_creates_no_temporary_files_after_success(storage):
    await storage.save(make_file())

    temporary_files = list(
        storage.upload_dir.glob("*.tmp")
    )

    assert temporary_files == []


# --------------------------------------------------
# Filename security
# --------------------------------------------------

def test_safe_filename_removes_unix_path():
    result = LocalFileStorage._safe_filename(
        "../../secret.txt"
    )

    assert result == "secret.txt"


def test_safe_filename_removes_windows_path():
    result = LocalFileStorage._safe_filename(
        r"..\..\secret.txt"
    )

    assert result == "secret.txt"


def test_safe_filename_removes_special_characters():
    result = LocalFileStorage._safe_filename(
        "my file@2026!.txt"
    )

    assert result == "my_file_2026_.txt"


def test_safe_filename_rejects_empty_filename():
    with pytest.raises(ValueError):
        LocalFileStorage._safe_filename("")


def test_safe_filename_rejects_invalid_filename():
    with pytest.raises(ValueError):
        LocalFileStorage._safe_filename("...")


def test_safe_filename_rejects_none():
    with pytest.raises(ValueError):
        LocalFileStorage._safe_filename(None)


# --------------------------------------------------
# Path traversal protection
# --------------------------------------------------

def test_resolve_path_stays_inside_upload_directory(storage):
    destination = storage._resolve_path(
        "../../outside.txt"
    )

    assert destination.parent == storage.upload_dir


def test_resolve_path_rejects_empty_path(storage):
    with pytest.raises(ValueError):
        storage._resolve_path("")


# --------------------------------------------------
# Exists
# --------------------------------------------------

@pytest.mark.asyncio
async def test_exists_returns_true_for_saved_file(storage):
    saved_path = await storage.save(make_file())

    assert await storage.exists(saved_path) is True


@pytest.mark.asyncio
async def test_exists_returns_false_for_missing_file(storage):
    assert await storage.exists("missing.txt") is False


# --------------------------------------------------
# Delete
# --------------------------------------------------

@pytest.mark.asyncio
async def test_delete_saved_file(storage):
    saved_path = await storage.save(make_file())

    result = await storage.delete(saved_path)

    assert result is True
    assert await storage.exists(saved_path) is False


@pytest.mark.asyncio
async def test_delete_missing_file(storage):
    result = await storage.delete("missing.txt")

    assert result is False


@pytest.mark.asyncio
async def test_delete_does_not_delete_outside_upload_directory(
    storage,
    tmp_path,
):
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("important")

    await storage.delete("../outside.txt")

    assert outside_file.exists()
    assert outside_file.read_text() == "important"


# --------------------------------------------------
# Storage isolation
# --------------------------------------------------

@pytest.mark.asyncio
async def test_files_are_isolated_between_storage_instances(
    tmp_path,
):
    first_storage = LocalFileStorage(
        upload_dir=tmp_path / "first"
    )

    second_storage = LocalFileStorage(
        upload_dir=tmp_path / "second"
    )

    saved_path = await first_storage.save(make_file())

    assert await first_storage.exists(saved_path)
    assert not await second_storage.exists(saved_path)
