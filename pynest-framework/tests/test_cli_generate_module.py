
"""Tests for PyNest CLI module generation."""

import ast

import pytest

from pynest.cli.commands.generate import (
    create_controller,
    create_module,
    create_service,
)
from pynest.cli.commands.new import create_project
from pynest.cli.main import main


def create_test_project(tmp_path):
    return create_project("my-api", directory=tmp_path, template="simple")


def test_create_module_generates_expected_file(tmp_path):
    project = create_test_project(tmp_path)

    module = create_module("users", directory=project)

    assert module.is_file()
    assert module == (
        project
        / "src"
        / "my_api"
        / "users"
        / "users_module.py"
    )


def test_generated_module_uses_pynest_module_decorator(tmp_path):
    project = create_test_project(tmp_path)

    module = create_module("users", directory=project)
    source = module.read_text(encoding="utf-8")

    assert "from pynest import Module" in source
    assert "@Module(" in source
    assert "class UsersModule:" in source


def test_generated_module_has_empty_metadata(tmp_path):
    project = create_test_project(tmp_path)

    module = create_module("users", directory=project)
    source = module.read_text(encoding="utf-8")

    assert "providers=()," in source
    assert "controllers=()," in source
    assert "imports=()," in source
    assert "exports=()," in source


def test_generated_module_has_valid_python_syntax(tmp_path):
    project = create_test_project(tmp_path)

    module = create_module("users", directory=project)

    ast.parse(module.read_text(encoding="utf-8"))


def test_module_name_is_normalized(tmp_path):
    project = create_test_project(tmp_path)

    module = create_module("user-profile", directory=project)

    assert module.name == "user_profile_module.py"

    source = module.read_text(encoding="utf-8")
    assert "class UserProfileModule:" in source


def test_module_can_be_generated_alongside_controller_and_service(
    tmp_path,
):
    project = create_test_project(tmp_path)

    controller = create_controller("users", directory=project)
    service = create_service("users", directory=project)
    module = create_module("users", directory=project)

    assert controller.is_file()
    assert service.is_file()
    assert module.is_file()

    assert controller.parent == service.parent == module.parent


def test_module_generation_does_not_modify_existing_files(tmp_path):
    project = create_test_project(tmp_path)

    controller = create_controller("users", directory=project)
    service = create_service("users", directory=project)

    original_controller = controller.read_text(encoding="utf-8")
    original_service = service.read_text(encoding="utf-8")

    create_module("users", directory=project)

    assert controller.read_text(encoding="utf-8") == original_controller
    assert service.read_text(encoding="utf-8") == original_service


def test_existing_module_is_not_overwritten(tmp_path):
    project = create_test_project(tmp_path)

    module = create_module("users", directory=project)
    module.write_text("important content", encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_module("users", directory=project)

    assert module.read_text(encoding="utf-8") == "important content"


@pytest.mark.parametrize(
    "name",
    ["", " ", "123users", "user profile", "users.api", "-users"],
)
def test_invalid_module_names_are_rejected(tmp_path, name):
    project = create_test_project(tmp_path)

    with pytest.raises(ValueError):
        create_module(name, directory=project)


def test_module_generation_requires_a_pynest_project(tmp_path):
    with pytest.raises(FileNotFoundError):
        create_module("users", directory=tmp_path)


def test_cli_generate_module_command(tmp_path, monkeypatch):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = main(["generate", "module", "users"])

    assert result == 0
    assert (
        project
        / "src"
        / "my_api"
        / "users"
        / "users_module.py"
    ).is_file()


def test_cli_generate_module_aliases(tmp_path, monkeypatch):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = main(["g", "mo", "users"])

    assert result == 0
    assert (
        project
        / "src"
        / "my_api"
        / "users"
        / "users_module.py"
    ).is_file()


def test_cli_module_generation_rejects_existing_file(
    tmp_path,
    monkeypatch,
):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    assert main(["generate", "module", "users"]) == 0
    assert main(["generate", "module", "users"]) == 1
