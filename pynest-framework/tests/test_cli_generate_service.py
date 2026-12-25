
"""Tests for PyNest CLI service generation."""

import ast

import pytest

from pynest.cli.commands.generate import (
    create_controller,
    create_service,
)
from pynest.cli.commands.new import create_project
from pynest.cli.main import main


def create_test_project(tmp_path):
    return create_project("my-api", directory=tmp_path, template="simple")


def test_create_service_generates_expected_file(tmp_path):
    project = create_test_project(tmp_path)

    service = create_service("users", directory=project)

    assert service.is_file()
    assert service == (
        project
        / "src"
        / "my_api"
        / "users"
        / "users_service.py"
    )


def test_generated_service_uses_injectable(tmp_path):
    project = create_test_project(tmp_path)

    service = create_service("users", directory=project)
    source = service.read_text(encoding="utf-8")

    assert "from pynest import Injectable" in source
    assert "@Injectable()" in source
    assert "class UsersService:" in source


def test_generated_service_contains_crud_methods(tmp_path):
    project = create_test_project(tmp_path)

    service = create_service("users", directory=project)
    source = service.read_text(encoding="utf-8")

    assert "async def find_all(self):" in source
    assert "async def find_one(self, resource_id: int):" in source
    assert "async def create(self, data: dict):" in source
    assert "async def update(self, resource_id: int, data: dict):" in source
    assert "async def remove(self, resource_id: int):" in source


def test_generated_service_has_valid_python_syntax(tmp_path):
    project = create_test_project(tmp_path)

    service = create_service("users", directory=project)

    ast.parse(service.read_text(encoding="utf-8"))


def test_service_name_is_normalized(tmp_path):
    project = create_test_project(tmp_path)

    service = create_service(
        "user-profile",
        directory=project,
    )

    assert service.name == "user_profile_service.py"

    source = service.read_text(encoding="utf-8")
    assert "class UserProfileService:" in source


def test_service_can_be_generated_alongside_controller(tmp_path):
    project = create_test_project(tmp_path)

    controller = create_controller("users", directory=project)
    service = create_service("users", directory=project)

    assert controller.is_file()
    assert service.is_file()
    assert controller.parent == service.parent


def test_service_generation_does_not_modify_existing_controller(tmp_path):
    project = create_test_project(tmp_path)

    controller = create_controller("users", directory=project)
    original_source = controller.read_text(encoding="utf-8")

    create_service("users", directory=project)

    assert controller.read_text(encoding="utf-8") == original_source


def test_existing_service_is_not_overwritten(tmp_path):
    project = create_test_project(tmp_path)

    service = create_service("users", directory=project)
    service.write_text("important content", encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_service("users", directory=project)

    assert service.read_text(encoding="utf-8") == "important content"


@pytest.mark.parametrize(
    "name",
    ["", " ", "123users", "user profile", "users.api", "-users"],
)
def test_invalid_service_names_are_rejected(tmp_path, name):
    project = create_test_project(tmp_path)

    with pytest.raises(ValueError):
        create_service(name, directory=project)


def test_service_generation_requires_a_pynest_project(tmp_path):
    with pytest.raises(FileNotFoundError):
        create_service("users", directory=tmp_path)


def test_cli_generate_service_command(tmp_path, monkeypatch):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = main(["generate", "service", "users"])

    assert result == 0
    assert (
        project
        / "src"
        / "my_api"
        / "users"
        / "users_service.py"
    ).is_file()


def test_cli_generate_service_aliases(tmp_path, monkeypatch):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = main(["g", "s", "users"])

    assert result == 0
    assert (
        project
        / "src"
        / "my_api"
        / "users"
        / "users_service.py"
    ).is_file()


def test_cli_service_generation_rejects_existing_file(
    tmp_path,
    monkeypatch,
):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = main(["generate", "service", "users"])
    assert result == 0

    result = main(["generate", "service", "users"])
    assert result == 1
