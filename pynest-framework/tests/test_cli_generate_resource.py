
"""Tests for PyNest CLI resource generation."""

import ast

import pytest

from pynest.cli.commands.generate import (
    create_controller,
    create_resource,
    create_service,
)
from pynest.cli.commands.new import create_project
from pynest.cli.main import main


def create_test_project(tmp_path):
    return create_project("my-api", directory=tmp_path, template="simple")


def test_create_resource_generates_all_components(tmp_path):
    project = create_test_project(tmp_path)

    files = create_resource("users", directory=project)

    assert set(files) == {"controller", "service", "module"}

    for path in files.values():
        assert path.is_file()

    feature_dir = project / "src" / "my_api" / "users"

    assert (feature_dir / "__init__.py").is_file()
    assert (feature_dir / "users_controller.py").is_file()
    assert (feature_dir / "users_service.py").is_file()
    assert (feature_dir / "users_module.py").is_file()


def test_resource_module_registers_controller_and_service(tmp_path):
    project = create_test_project(tmp_path)

    files = create_resource("users", directory=project)
    source = files["module"].read_text(encoding="utf-8")

    assert (
        "from .users_controller import UsersController" in source
    )
    assert "from .users_service import UsersService" in source
    assert "providers=(UsersService,)" in source
    assert "controllers=(UsersController,)" in source


def test_resource_controller_uses_pynest_decorators(tmp_path):
    project = create_test_project(tmp_path)

    files = create_resource("users", directory=project)
    source = files["controller"].read_text(encoding="utf-8")

    assert "from pynest import Controller, Get" in source
    assert '@Controller("/users")' in source
    assert "class UsersController:" in source


def test_resource_service_is_injectable(tmp_path):
    project = create_test_project(tmp_path)

    files = create_resource("users", directory=project)
    source = files["service"].read_text(encoding="utf-8")

    assert "from pynest import Injectable" in source
    assert "@Injectable()" in source
    assert "class UsersService:" in source


def test_resource_generated_files_have_valid_python_syntax(tmp_path):
    project = create_test_project(tmp_path)

    files = create_resource("users", directory=project)

    for path in files.values():
        ast.parse(path.read_text(encoding="utf-8"))


def test_resource_name_is_normalized(tmp_path):
    project = create_test_project(tmp_path)

    files = create_resource("user-profile", directory=project)

    assert files["controller"].name == "user_profile_controller.py"
    assert files["service"].name == "user_profile_service.py"
    assert files["module"].name == "user_profile_module.py"

    module_source = files["module"].read_text(encoding="utf-8")
    assert "class UserProfileModule:" in module_source


def test_resource_does_not_overwrite_existing_controller(tmp_path):
    project = create_test_project(tmp_path)

    controller = create_controller("users", directory=project)
    original_source = controller.read_text(encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_resource("users", directory=project)

    assert controller.read_text(encoding="utf-8") == original_source
    assert not (controller.parent / "users_service.py").exists()
    assert not (controller.parent / "users_module.py").exists()


def test_resource_does_not_overwrite_existing_service(tmp_path):
    project = create_test_project(tmp_path)

    service = create_service("users", directory=project)
    original_source = service.read_text(encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_resource("users", directory=project)

    assert service.read_text(encoding="utf-8") == original_source
    assert not (service.parent / "users_controller.py").exists()
    assert not (service.parent / "users_module.py").exists()


def test_resource_does_not_overwrite_existing_module(tmp_path):
    project = create_test_project(tmp_path)

    feature_dir = project / "src" / "my_api" / "users"
    feature_dir.mkdir()

    module = feature_dir / "users_module.py"
    module.write_text("important content", encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_resource("users", directory=project)

    assert module.read_text(encoding="utf-8") == "important content"
    assert not (feature_dir / "users_controller.py").exists()
    assert not (feature_dir / "users_service.py").exists()


def test_resource_preserves_existing_feature_files(tmp_path):
    project = create_test_project(tmp_path)

    feature_dir = project / "src" / "my_api" / "users"
    feature_dir.mkdir()

    marker = feature_dir / "custom.py"
    marker.write_text("custom = True", encoding="utf-8")

    create_resource("users", directory=project)

    assert marker.read_text(encoding="utf-8") == "custom = True"


@pytest.mark.parametrize(
    "name",
    ["", " ", "123users", "user profile", "users.api", "-users"],
)
def test_invalid_resource_names_are_rejected(tmp_path, name):
    project = create_test_project(tmp_path)

    with pytest.raises(ValueError):
        create_resource(name, directory=project)


def test_resource_generation_requires_a_pynest_project(tmp_path):
    with pytest.raises(FileNotFoundError):
        create_resource("users", directory=tmp_path)


def test_cli_generate_resource_command(tmp_path, monkeypatch):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = main(["generate", "resource", "users"])

    assert result == 0

    feature_dir = project / "src" / "my_api" / "users"
    assert (feature_dir / "users_controller.py").is_file()
    assert (feature_dir / "users_service.py").is_file()
    assert (feature_dir / "users_module.py").is_file()


def test_cli_generate_resource_aliases(tmp_path, monkeypatch):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = main(["g", "res", "users"])

    assert result == 0

    feature_dir = project / "src" / "my_api" / "users"
    assert (feature_dir / "users_controller.py").is_file()
    assert (feature_dir / "users_service.py").is_file()
    assert (feature_dir / "users_module.py").is_file()


def test_cli_resource_generation_rejects_existing_resource(
    tmp_path,
    monkeypatch,
):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    assert main(["generate", "resource", "users"]) == 0
    assert main(["generate", "resource", "users"]) == 1
