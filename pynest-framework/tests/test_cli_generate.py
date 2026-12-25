
"""Tests for PyNest CLI component generation."""

import ast

import pytest

from pynest.cli.commands.generate import (
    create_controller,
    create_module,
    create_resource,
    create_service,
    run_controller_command,
    run_module_command,
    run_resource_command,
    run_service_command,
)
from pynest.cli.commands.new import create_project
from pynest.cli.main import main


def create_test_project(tmp_path):
    """Create a temporary PyNest project."""
    return create_project("my-api", directory=tmp_path, template="simple")


def get_feature_dir(project, name="users"):
    """Return a feature package directory."""
    return project / "src" / "my_api" / name


def assert_valid_python_files(paths):
    """Verify that generated Python files have valid syntax."""
    for path in paths:
        ast.parse(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Controller generation
# ---------------------------------------------------------------------------


def test_create_controller_generates_expected_files(tmp_path):
    project = create_test_project(tmp_path)

    controller = create_controller("users", directory=project)

    assert controller.is_file()
    assert controller == (
        project / "src" / "my_api" / "users" / "users_controller.py"
    )
    assert (
        project / "src" / "my_api" / "users" / "__init__.py"
    ).is_file()


def test_generated_controller_uses_pynest_decorators(tmp_path):
    project = create_test_project(tmp_path)

    controller = create_controller("users", directory=project)
    source = controller.read_text(encoding="utf-8")

    assert "from pynest import Controller, Get" in source
    assert '@Controller("/users")' in source
    assert '@Get("/")' in source
    assert "class UsersController:" in source
    assert "async def find_all(self):" in source


def test_generated_controller_has_valid_python_syntax(tmp_path):
    project = create_test_project(tmp_path)

    controller = create_controller("users", directory=project)

    ast.parse(controller.read_text(encoding="utf-8"))


def test_controller_name_is_normalized(tmp_path):
    project = create_test_project(tmp_path)

    controller = create_controller(
        "user-profile",
        directory=project,
    )

    assert controller.name == "user_profile_controller.py"

    source = controller.read_text(encoding="utf-8")
    assert '@Controller("/user-profile")' in source
    assert "class UserProfileController:" in source


def test_existing_feature_directory_is_not_overwritten(tmp_path):
    project = create_test_project(tmp_path)

    feature_dir = get_feature_dir(project)
    feature_dir.mkdir()

    marker = feature_dir / "important.txt"
    marker.write_text("keep me", encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_controller("users", directory=project)

    assert marker.read_text(encoding="utf-8") == "keep me"


@pytest.mark.parametrize(
    "name",
    ["", " ", "123users", "user profile", "users.api", "-users"],
)
def test_invalid_controller_names_are_rejected(tmp_path, name):
    project = create_test_project(tmp_path)

    with pytest.raises(ValueError):
        create_controller(name, directory=project)


def test_controller_generation_requires_a_pynest_project(tmp_path):
    with pytest.raises(FileNotFoundError):
        create_controller("users", directory=tmp_path)


def test_controller_can_be_added_to_existing_feature_package(tmp_path):
    project = create_test_project(tmp_path)

    feature_dir = get_feature_dir(project)
    feature_dir.mkdir()

    init_file = feature_dir / "__init__.py"
    init_file.write_text('"""Existing feature."""\n', encoding="utf-8")

    existing_file = feature_dir / "custom.py"
    existing_file.write_text("VALUE = 123\n", encoding="utf-8")

    controller = create_controller("users", directory=project)

    assert controller.is_file()
    assert init_file.read_text(encoding="utf-8") == (
        '"""Existing feature."""\n'
    )
    assert existing_file.read_text(encoding="utf-8") == "VALUE = 123\n"


# ---------------------------------------------------------------------------
# Service generation
# ---------------------------------------------------------------------------


def test_create_service_generates_expected_file(tmp_path):
    project = create_test_project(tmp_path)

    service = create_service("users", directory=project)

    assert service.is_file()
    assert service == (
        project / "src" / "my_api" / "users" / "users_service.py"
    )
    assert (get_feature_dir(project) / "__init__.py").is_file()


def test_generated_service_uses_injectable_decorator(tmp_path):
    project = create_test_project(tmp_path)

    service = create_service("users", directory=project)
    source = service.read_text(encoding="utf-8")

    assert "from pynest import Injectable" in source
    assert "@Injectable()" in source
    assert "class UsersService:" in source
    assert "async def find_all(self):" in source
    assert "async def find_one(self, resource_id: int):" in source
    assert "async def create(self, data: dict):" in source
    assert "async def update(self, resource_id: int, data: dict):" in source
    assert "async def remove(self, resource_id: int):" in source


def test_generated_service_has_valid_python_syntax(tmp_path):
    project = create_test_project(tmp_path)

    service = create_service("users", directory=project)

    assert_valid_python_files([service])


def test_service_name_is_normalized(tmp_path):
    project = create_test_project(tmp_path)

    service = create_service("user-profile", directory=project)

    assert service.name == "user_profile_service.py"

    source = service.read_text(encoding="utf-8")
    assert "class UserProfileService:" in source


def test_service_does_not_overwrite_existing_file(tmp_path):
    project = create_test_project(tmp_path)

    feature_dir = get_feature_dir(project)
    feature_dir.mkdir()
    (feature_dir / "__init__.py").write_text("", encoding="utf-8")

    service = feature_dir / "users_service.py"
    service.write_text("VALUE = 123\n", encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_service("users", directory=project)

    assert service.read_text(encoding="utf-8") == "VALUE = 123\n"


@pytest.mark.parametrize(
    "name",
    ["", " ", "123users", "user profile", "users.api", "-users"],
)
def test_invalid_service_names_are_rejected(tmp_path, name):
    project = create_test_project(tmp_path)

    with pytest.raises(ValueError):
        create_service(name, directory=project)


# ---------------------------------------------------------------------------
# Module generation
# ---------------------------------------------------------------------------


def test_create_module_generates_expected_file(tmp_path):
    project = create_test_project(tmp_path)

    module = create_module("users", directory=project)

    assert module.is_file()
    assert module == (
        project / "src" / "my_api" / "users" / "users_module.py"
    )
    assert (get_feature_dir(project) / "__init__.py").is_file()


def test_generated_module_uses_pynest_module_decorator(tmp_path):
    project = create_test_project(tmp_path)

    module = create_module("users", directory=project)
    source = module.read_text(encoding="utf-8")

    assert "from pynest import Module" in source
    assert "@Module(" in source
    assert "providers=()," in source
    assert "controllers=()," in source
    assert "imports=()," in source
    assert "exports=()," in source
    assert "class UsersModule:" in source


def test_generated_module_has_valid_python_syntax(tmp_path):
    project = create_test_project(tmp_path)

    module = create_module("users", directory=project)

    assert_valid_python_files([module])


def test_module_name_is_normalized(tmp_path):
    project = create_test_project(tmp_path)

    module = create_module("user-profile", directory=project)

    assert module.name == "user_profile_module.py"

    source = module.read_text(encoding="utf-8")
    assert "class UserProfileModule:" in source


def test_module_does_not_overwrite_existing_file(tmp_path):
    project = create_test_project(tmp_path)

    feature_dir = get_feature_dir(project)
    feature_dir.mkdir()
    (feature_dir / "__init__.py").write_text("", encoding="utf-8")

    module = feature_dir / "users_module.py"
    module.write_text("VALUE = 123\n", encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_module("users", directory=project)

    assert module.read_text(encoding="utf-8") == "VALUE = 123\n"


@pytest.mark.parametrize(
    "name",
    ["", " ", "123users", "user profile", "users.api", "-users"],
)
def test_invalid_module_names_are_rejected(tmp_path, name):
    project = create_test_project(tmp_path)

    with pytest.raises(ValueError):
        create_module(name, directory=project)


# ---------------------------------------------------------------------------
# Resource generation
# ---------------------------------------------------------------------------


def test_create_resource_generates_all_expected_files(tmp_path):
    project = create_test_project(tmp_path)

    files = create_resource("users", directory=project)

    assert set(files) == {"controller", "service", "module"}

    assert files["controller"].is_file()
    assert files["service"].is_file()
    assert files["module"].is_file()

    feature_dir = get_feature_dir(project)

    assert files["controller"] == feature_dir / "users_controller.py"
    assert files["service"] == feature_dir / "users_service.py"
    assert files["module"] == feature_dir / "users_module.py"
    assert (feature_dir / "__init__.py").is_file()


def test_resource_module_imports_generated_components(tmp_path):
    project = create_test_project(tmp_path)

    files = create_resource("users", directory=project)
    source = files["module"].read_text(encoding="utf-8")

    assert (
        "from .users_controller import UsersController" in source
    )
    assert "from .users_service import UsersService" in source
    assert "providers=(UsersService,)" in source
    assert "controllers=(UsersController,)" in source
    assert "class UsersModule:" in source


def test_all_generated_resource_files_have_valid_python_syntax(tmp_path):
    project = create_test_project(tmp_path)

    files = create_resource("users", directory=project)

    assert_valid_python_files(list(files.values()))


def test_resource_name_is_normalized(tmp_path):
    project = create_test_project(tmp_path)

    files = create_resource("user-profile", directory=project)

    assert set(path.name for path in files.values()) == {
        "user_profile_controller.py",
        "user_profile_service.py",
        "user_profile_module.py",
    }

    module_source = files["module"].read_text(encoding="utf-8")
    assert "class UserProfileModule:" in module_source


def test_resource_generation_does_not_overwrite_existing_target(tmp_path):
    project = create_test_project(tmp_path)

    feature_dir = get_feature_dir(project)
    feature_dir.mkdir()

    init_file = feature_dir / "__init__.py"
    init_file.write_text('"""Existing feature."""\n', encoding="utf-8")

    existing_file = feature_dir / "users_service.py"
    existing_file.write_text("VALUE = 123\n", encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_resource("users", directory=project)

    assert init_file.read_text(encoding="utf-8") == (
        '"""Existing feature."""\n'
    )
    assert existing_file.read_text(encoding="utf-8") == "VALUE = 123\n"

    assert not (feature_dir / "users_controller.py").exists()
    assert not (feature_dir / "users_module.py").exists()


def test_resource_generation_preserves_existing_feature_files(tmp_path):
    project = create_test_project(tmp_path)

    feature_dir = get_feature_dir(project)
    feature_dir.mkdir()

    init_file = feature_dir / "__init__.py"
    init_file.write_text('"""Existing feature."""\n', encoding="utf-8")

    custom_file = feature_dir / "custom.py"
    custom_file.write_text("VALUE = 123\n", encoding="utf-8")

    files = create_resource("users", directory=project)

    assert all(path.is_file() for path in files.values())
    assert init_file.read_text(encoding="utf-8") == (
        '"""Existing feature."""\n'
    )
    assert custom_file.read_text(encoding="utf-8") == "VALUE = 123\n"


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


# ---------------------------------------------------------------------------
# CLI command integration
# ---------------------------------------------------------------------------


def test_cli_generate_controller_command(tmp_path, monkeypatch):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = main(["generate", "controller", "users"])

    assert result == 0
    assert (get_feature_dir(project) / "users_controller.py").is_file()


def test_cli_generate_aliases(tmp_path, monkeypatch):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = main(["g", "co", "users"])

    assert result == 0
    assert (get_feature_dir(project) / "users_controller.py").is_file()


@pytest.mark.parametrize(
    ("command", "expected_file"),
    [
        ("service", "users_service.py"),
        ("module", "users_module.py"),
    ],
)
def test_cli_generate_component_commands(
    tmp_path,
    monkeypatch,
    command,
    expected_file,
):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = main(["generate", command, "users"])

    assert result == 0
    assert (get_feature_dir(project) / expected_file).is_file()


def test_cli_generate_resource_command(tmp_path, monkeypatch):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = main(["generate", "resource", "users"])

    assert result == 0

    feature_dir = get_feature_dir(project)

    assert (feature_dir / "users_controller.py").is_file()
    assert (feature_dir / "users_service.py").is_file()
    assert (feature_dir / "users_module.py").is_file()


def test_cli_controller_command_rejects_existing_feature(
    tmp_path,
    monkeypatch,
):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    feature_dir = get_feature_dir(project)
    feature_dir.mkdir()

    result = run_controller_command("users")

    assert result == 1
    assert feature_dir.is_dir()


@pytest.mark.parametrize(
    ("command", "expected_file"),
    [
        (run_controller_command, "users_controller.py"),
        (run_service_command, "users_service.py"),
        (run_module_command, "users_module.py"),
    ],
)
def test_component_commands_return_success(
    tmp_path,
    monkeypatch,
    command,
    expected_file,
):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = command("users")

    assert result == 0
    assert (get_feature_dir(project) / expected_file).is_file()


def test_resource_command_returns_success(tmp_path, monkeypatch):
    project = create_test_project(tmp_path)
    monkeypatch.chdir(project)

    result = run_resource_command("users")

    assert result == 0

    feature_dir = get_feature_dir(project)

    assert (feature_dir / "users_controller.py").is_file()
    assert (feature_dir / "users_service.py").is_file()
    assert (feature_dir / "users_module.py").is_file()


@pytest.mark.parametrize(
    "command",
    [
        run_controller_command,
        run_service_command,
        run_module_command,
        run_resource_command,
    ],
)
def test_component_commands_return_error_outside_project(
    tmp_path,
    monkeypatch,
    command,
):
    monkeypatch.chdir(tmp_path)

    assert command("users") == 1



# ---------------------------------------------------------------------------
# Project discovery and edge cases
# ---------------------------------------------------------------------------


def test_generator_finds_project_from_nested_directory(tmp_path):
    project = create_test_project(tmp_path)

    nested_dir = project / "src" / "my_api" / "nested" / "directory"
    nested_dir.mkdir(parents=True)

    service = create_service("users", directory=nested_dir)

    assert service == (
        project / "src" / "my_api" / "users" / "users_service.py"
    )
    assert service.is_file()


def test_generator_skips_malformed_nested_pyproject(tmp_path):
    project = create_test_project(tmp_path)

    nested_dir = project / "nested"
    nested_dir.mkdir()

    (nested_dir / "pyproject.toml").write_text(
        "[project\nname = 'broken'",
        encoding="utf-8",
    )

    service = create_service("users", directory=nested_dir)

    assert service.is_file()
    assert service == (
        project / "src" / "my_api" / "users" / "users_service.py"
    )


def test_generator_skips_pyproject_without_project_name(tmp_path):
    project = create_test_project(tmp_path)

    nested_dir = project / "nested"
    nested_dir.mkdir()

    (nested_dir / "pyproject.toml").write_text(
        "[build-system]\nrequires = []\n",
        encoding="utf-8",
    )

    service = create_service("users", directory=nested_dir)

    assert service.is_file()
    assert service.parent == get_feature_dir(project)


def test_generator_skips_pyproject_with_invalid_project_name(tmp_path):
    project = create_test_project(tmp_path)

    nested_dir = project / "nested"
    nested_dir.mkdir()

    (nested_dir / "pyproject.toml").write_text(
        '[project]\nname = "123-invalid"\n',
        encoding="utf-8",
    )

    service = create_service("users", directory=nested_dir)

    assert service.is_file()
    assert service.parent == get_feature_dir(project)


def test_generator_rejects_directory_without_valid_project(tmp_path):
    unrelated_dir = tmp_path / "unrelated"
    unrelated_dir.mkdir()

    (unrelated_dir / "pyproject.toml").write_text(
        '[project]\nname = "invalid project name"\n',
        encoding="utf-8",
    )

    with pytest.raises(FileNotFoundError):
        create_service("users", directory=unrelated_dir)


def test_existing_feature_directory_without_init_allows_service(
    tmp_path,
):
    project = create_test_project(tmp_path)

    feature_dir = get_feature_dir(project)
    feature_dir.mkdir()

    custom_file = feature_dir / "custom.py"
    custom_file.write_text("VALUE = 123\n", encoding="utf-8")

    service = create_service("users", directory=project)

    assert service.is_file()
    assert (feature_dir / "__init__.py").is_file()
    assert custom_file.read_text(encoding="utf-8") == "VALUE = 123\n"


def test_existing_feature_directory_without_init_allows_resource(
    tmp_path,
):
    project = create_test_project(tmp_path)

    feature_dir = get_feature_dir(project)
    feature_dir.mkdir()

    custom_file = feature_dir / "custom.py"
    custom_file.write_text("VALUE = 123\n", encoding="utf-8")

    files = create_resource("users", directory=project)

    assert all(path.is_file() for path in files.values())
    assert (feature_dir / "__init__.py").is_file()
    assert custom_file.read_text(encoding="utf-8") == "VALUE = 123\n"


# ---------------------------------------------------------------------------
# Generation failure cleanup
# ---------------------------------------------------------------------------


def test_service_generation_cleans_up_after_file_creation_failure(
    tmp_path,
    monkeypatch,
):
    project = create_test_project(tmp_path)

    feature_dir = get_feature_dir(project)
    target_file = feature_dir / "users_service.py"

    original_open = type(target_file).open

    def failing_open(path, *args, **kwargs):
        if path == target_file:
            raise OSError("Simulated file creation failure")

        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(type(target_file), "open", failing_open)

    with pytest.raises(OSError, match="Simulated file creation failure"):
        create_service("users", directory=project)

    assert not feature_dir.exists()


def test_resource_generation_rolls_back_created_files_on_failure(
    tmp_path,
    monkeypatch,
):
    project = create_test_project(tmp_path)

    feature_dir = get_feature_dir(project)
    failing_file = feature_dir / "users_service.py"

    original_open = type(failing_file).open

    def failing_open(path, *args, **kwargs):
        if path == failing_file:
            raise OSError("Simulated resource generation failure")

        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(type(failing_file), "open", failing_open)

    with pytest.raises(
        OSError,
        match="Simulated resource generation failure",
    ):
        create_resource("users", directory=project)

    assert not feature_dir.exists()


def test_resource_generation_preserves_existing_directory_on_failure(
    tmp_path,
    monkeypatch,
):
    project = create_test_project(tmp_path)

    feature_dir = get_feature_dir(project)
    feature_dir.mkdir()

    marker = feature_dir / "important.txt"
    marker.write_text("keep me", encoding="utf-8")

    failing_file = feature_dir / "users_service.py"
    original_open = type(failing_file).open

    def failing_open(path, *args, **kwargs):
        if path == failing_file:
            raise OSError("Simulated resource generation failure")

        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(type(failing_file), "open", failing_open)

    with pytest.raises(
        OSError,
        match="Simulated resource generation failure",
    ):
        create_resource("users", directory=project)

    assert feature_dir.is_dir()
    assert marker.read_text(encoding="utf-8") == "keep me"
    assert not (feature_dir / "__init__.py").exists()
    assert not (feature_dir / "users_controller.py").exists()
    assert not (feature_dir / "users_service.py").exists()
    assert not (feature_dir / "users_module.py").exists()
