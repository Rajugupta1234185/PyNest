
"""Tests for PyNest project creation and CLI input validation."""

import ast

import pytest
from pathlib import Path

from pynest.cli.commands.new import (
    create_project,
    run_new_command,
    validate_project_name,
)

from pynest.cli.commands.new import (
    create_project,
    validate_project_name,
)
from pynest.cli.main import main


# ---------------------------------------------------------------------------
# Project name validation
# ---------------------------------------------------------------------------


def test_valid_project_name():
    assert validate_project_name("my-api") == "my_api"
    assert validate_project_name("MyAPI") == "myapi"
    assert validate_project_name("my_api") == "my_api"


@pytest.mark.parametrize(
    "name",
    [
        "",
        " ",
        "123api",
        "my api",
        "my.api",
        "-my-api",
        "my@api",
        "my/api",
        "my\\api",
    ],
)
def test_invalid_project_names(name):
    with pytest.raises(ValueError):
        validate_project_name(name)


@pytest.mark.parametrize(
    "name",
    [
        "",
        " ",
        "123api",
        "my api",
        "my.api",
        "-my-api",
        "my@api",
        "my/api",
        "my\\api",
    ],
)
def test_create_project_rejects_invalid_names(name, tmp_path):
    with pytest.raises(ValueError):
        create_project(name, directory=tmp_path)

    assert list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------------------
# Project creation
# ---------------------------------------------------------------------------


def test_create_project_generates_expected_files(tmp_path):
    project = create_project(
        "my-api",
        directory=tmp_path,
    )

    assert project.is_dir()

    expected_files = [
        "pyproject.toml",
        "README.md",
        ".gitignore",
        ".env.example",
        "src/my_api/__init__.py",
        "src/my_api/app_module.py",
        "src/my_api/main.py",
        "src/my_api/users/__init__.py",
        "src/my_api/users/users_module.py",
        "src/my_api/users/users_controller.py",
        "src/my_api/users/users_service.py",
        "src/my_api/products/__init__.py",
        "src/my_api/products/products_module.py",
        "src/my_api/products/products_controller.py",
        "src/my_api/products/products_service.py",
        "tests/test_app.py",
    ]

    for relative_path in expected_files:
        assert (project / relative_path).is_file()


def test_generated_application_uses_pynest_api(tmp_path):
    project = create_project("my-api", directory=tmp_path)

    source = (
        project / "src/my_api/main.py"
    ).read_text(encoding="utf-8")

    assert "Container()" in source
    assert "create_fastapi_app(" in source
    assert "modules=[AppModule]" in source


def test_generated_controller_has_root_endpoint(tmp_path):
    project = create_project("my-api", directory=tmp_path)

    source = (
        project / "src/my_api/app_module.py"
    ).read_text(encoding="utf-8")

    assert "@Controller" in source
    assert '@Get("/")' in source
    assert "Welcome to PyNest!" in source


def test_modular_template_separates_feature_responsibilities(tmp_path):
    project = create_project("my-api", directory=tmp_path)

    main_source = (project / "src/my_api/main.py").read_text(encoding="utf-8")
    root_module = (project / "src/my_api/app_module.py").read_text(encoding="utf-8")
    users_controller = (
        project / "src/my_api/users/users_controller.py"
    ).read_text(encoding="utf-8")
    users_service = (
        project / "src/my_api/users/users_service.py"
    ).read_text(encoding="utf-8")
    users_module = (
        project / "src/my_api/users/users_module.py"
    ).read_text(encoding="utf-8")

    assert "Controller" not in main_source
    assert "imports=(UsersModule, ProductsModule)" in root_module
    assert "self.users_service.find_all()" in users_controller
    assert "async def create" in users_service
    assert "providers=(UsersService,)" in users_module
    assert "controllers=(UsersController,)" in users_module


def test_simple_template_generates_single_file_application(tmp_path):
    project = create_project(
        "my-api",
        directory=tmp_path,
        template="simple",
    )

    main_source = (project / "src/my_api/main.py").read_text(encoding="utf-8")

    assert '@Controller("/")' in main_source
    assert "@Module(controllers=(AppController,))" in main_source
    assert "create_fastapi_app(" in main_source
    assert not (project / "src/my_api/app_module.py").exists()
    assert not (project / "src/my_api/users").exists()


def test_create_project_rejects_unknown_template(tmp_path):
    with pytest.raises(ValueError, match="Unknown project template"):
        create_project("my-api", directory=tmp_path, template="unknown")

    assert list(tmp_path.iterdir()) == []


def test_existing_project_is_not_overwritten(tmp_path):
    existing = tmp_path / "my-api"
    existing.mkdir()

    marker = existing / "important.txt"
    marker.write_text("keep me", encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_project("my-api", directory=tmp_path)

    assert marker.read_text(encoding="utf-8") == "keep me"


def test_generated_python_files_compile(tmp_path):
    project = create_project("my-api", directory=tmp_path)

    for source_file in (project / "src").rglob("*.py"):
        ast.parse(
            source_file.read_text(encoding="utf-8")
        )


# ---------------------------------------------------------------------------
# CLI project creation
# ---------------------------------------------------------------------------


def test_cli_new_command_creates_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    result = main(["new", "my-api"])

    assert result == 0
    assert (tmp_path / "my-api").is_dir()
    assert (tmp_path / "my-api/src/my_api/users/users_module.py").is_file()


def test_cli_new_command_accepts_simple_template(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    result = main(["new", "my-api", "--template", "simple"])

    assert result == 0
    assert (tmp_path / "my-api/src/my_api/main.py").is_file()
    assert not (tmp_path / "my-api/src/my_api/app_module.py").exists()


def test_cli_new_command_rejects_existing_project(
    tmp_path,
    monkeypatch,
):
    monkeypatch.chdir(tmp_path)

    existing = tmp_path / "my-api"
    existing.mkdir()

    result = main(["new", "my-api"])

    assert result == 1
    assert existing.is_dir()


@pytest.mark.parametrize(
    "name",
    [
        "123api",
        "my api",
        "my.api",
        "-my-api",
        "my@api",
        "my/api",
        "my\\api",
    ],
)
def test_cli_new_command_rejects_invalid_project_names(
    name,
    tmp_path,
    monkeypatch,
):
    monkeypatch.chdir(tmp_path)

    # '--' tells argparse that the following value is positional,
    # even when it begins with a hyphen.
    result = main(["new", "--", name])

    assert result == 1
    assert list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------------------
# CLI generator argument validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        ["generate", "invalid", "users"],
        ["g", "invalid", "users"],
    ],
)
def test_cli_rejects_invalid_generator_names(args):
    with pytest.raises(SystemExit) as exc:
        main(args)

    assert exc.value.code == 2


@pytest.mark.parametrize(
    "args",
    [
        ["generate"],
        ["generate", "controller"],
        ["generate", "service"],
        ["generate", "module"],
        ["generate", "resource"],
    ],
)
def test_cli_rejects_missing_generator_arguments(args):
    with pytest.raises(SystemExit) as exc:
        main(args)

    assert exc.value.code == 2



# ---------------------------------------------------------------------------
# Generated project structure and integrity
# ---------------------------------------------------------------------------


def test_generated_project_contains_all_expected_files(tmp_path):
    project = create_project("my-api", directory=tmp_path)

    expected_files = [
        "pyproject.toml",
        "README.md",
        ".gitignore",
        ".env.example",
        "src/my_api/__init__.py",
        "src/my_api/app_module.py",
        "src/my_api/main.py",
        "src/my_api/users/__init__.py",
        "src/my_api/users/users_module.py",
        "src/my_api/users/users_controller.py",
        "src/my_api/users/users_service.py",
        "src/my_api/products/__init__.py",
        "src/my_api/products/products_module.py",
        "src/my_api/products/products_controller.py",
        "src/my_api/products/products_service.py",
        "tests/test_app.py",
    ]

    for relative_path in expected_files:
        assert (project / relative_path).is_file()


def test_generated_project_python_files_have_valid_syntax(tmp_path):
    project = create_project("my-api", directory=tmp_path)

    python_files = [
        project / "src" / "my_api" / "__init__.py",
        project / "src" / "my_api" / "app_module.py",
        project / "src" / "my_api" / "main.py",
        project / "src" / "my_api" / "users" / "users_module.py",
        project / "src" / "my_api" / "users" / "users_controller.py",
        project / "src" / "my_api" / "users" / "users_service.py",
        project / "src" / "my_api" / "products" / "products_module.py",
        project / "src" / "my_api" / "products" / "products_controller.py",
        project / "src" / "my_api" / "products" / "products_service.py",
        project / "tests" / "test_app.py",
    ]

    for path in python_files:
        ast.parse(path.read_text(encoding="utf-8"))


def test_generated_project_metadata_is_valid_toml(tmp_path):
    import tomllib

    project = create_project("my-api", directory=tmp_path)

    config = tomllib.loads(
        (project / "pyproject.toml").read_text(encoding="utf-8")
    )

    assert config["project"]["name"] == "my-api"
    assert config["project"]["version"] == "0.1.0"
    assert config["project"]["requires-python"] == ">=3.11"
    assert "pynest-framework>=0.1.0" in config["project"]["dependencies"]


def test_generated_application_uses_correct_package_name(tmp_path):
    project = create_project("My-API", directory=tmp_path)

    main_source = (
        project / "src" / "my_api" / "main.py"
    ).read_text(encoding="utf-8")

    test_source = (
        project / "tests" / "test_app.py"
    ).read_text(encoding="utf-8")

    assert "from .app_module import AppModule" in main_source
    assert "from my_api.main import app" in test_source


def test_generated_application_uses_project_display_name(tmp_path):
    project = create_project("My-API", directory=tmp_path)

    module_source = (
        project / "src" / "my_api" / "app_module.py"
    ).read_text(encoding="utf-8")

    test_source = (
        project / "tests" / "test_app.py"
    ).read_text(encoding="utf-8")

    assert '"application": "My-API"' in module_source
    assert '"application": "My-API"' in test_source


def test_generated_readme_contains_correct_run_command(tmp_path):
    project = create_project("my-api", directory=tmp_path)

    readme = (project / "README.md").read_text(encoding="utf-8")

    assert "uvicorn my_api.main:app --reload --app-dir src" in readme
    assert 'pip install -e ".[dev]"' in readme
    assert "pytest" in readme


def test_generated_gitignore_contains_environment_files(tmp_path):
    project = create_project("my-api", directory=tmp_path)

    gitignore = (project / ".gitignore").read_text(encoding="utf-8")

    assert ".env" in gitignore
    assert ".venv/" in gitignore
    assert "__pycache__/" in gitignore
    assert "*.egg-info/" in gitignore


# ---------------------------------------------------------------------------
# Destination and filesystem edge cases
# ---------------------------------------------------------------------------


def test_create_project_does_not_modify_existing_directory(tmp_path):
    existing = tmp_path / "my-api"
    existing.mkdir()

    marker = existing / "important.txt"
    marker.write_text("keep me", encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_project("my-api", directory=tmp_path)

    assert marker.read_text(encoding="utf-8") == "keep me"
    assert list(existing.iterdir()) == [marker]


def test_create_project_does_not_modify_existing_file(tmp_path):
    existing = tmp_path / "my-api"
    existing.write_text("important", encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_project("my-api", directory=tmp_path)

    assert existing.read_text(encoding="utf-8") == "important"


def test_create_project_supports_nested_parent_directory(tmp_path):
    parent = tmp_path / "one" / "two" / "three"
    parent.mkdir(parents=True)

    project = create_project("my-api", directory=parent)

    assert project.is_dir()
    assert (project / "pyproject.toml").is_file()


def test_create_project_rejects_parent_that_is_a_file(tmp_path):
    parent = tmp_path / "not-a-directory"
    parent.write_text("file", encoding="utf-8")

    with pytest.raises(OSError):
        create_project("my-api", directory=parent)


def test_create_project_trims_project_name(tmp_path):
    project = create_project("  my-api  ", directory=tmp_path)

    assert project.name == "my-api"
    assert (project / "pyproject.toml").is_file()


# ---------------------------------------------------------------------------
# Atomic creation and rollback
# ---------------------------------------------------------------------------


def test_create_project_rolls_back_after_template_write_failure(
    tmp_path,
    monkeypatch,
):
    original_write_text = Path.write_text

    def failing_write_text(path, *args, **kwargs):
        if path.name == "main.py":
            raise OSError("Simulated template write failure")

        return original_write_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", failing_write_text)

    with pytest.raises(
        OSError,
        match="Simulated template write failure",
    ):
        create_project("my-api", directory=tmp_path)

    assert not (tmp_path / "my-api").exists()


def test_create_project_rolls_back_after_nested_directory_failure(
    tmp_path,
    monkeypatch,
):
    original_mkdir = Path.mkdir

    def failing_mkdir(path, *args, **kwargs):
        if path.name == "tests":
            raise OSError("Simulated directory creation failure")

        return original_mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", failing_mkdir)

    with pytest.raises(
        OSError,
        match="Simulated directory creation failure",
    ):
        create_project("my-api", directory=tmp_path)

    assert not (tmp_path / "my-api").exists()


def test_create_project_preserves_unrelated_parent_files(
    tmp_path,
    monkeypatch,
):
    marker = tmp_path / "important.txt"
    marker.write_text("keep me", encoding="utf-8")

    original_write_text = Path.write_text

    def failing_write_text(path, *args, **kwargs):
        if path.name == "main.py":
            raise OSError("Simulated template write failure")

        return original_write_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", failing_write_text)

    with pytest.raises(OSError):
        create_project("my-api", directory=tmp_path)

    assert marker.read_text(encoding="utf-8") == "keep me"
    assert not (tmp_path / "my-api").exists()


# ---------------------------------------------------------------------------
# CLI error handling
# ---------------------------------------------------------------------------


def test_run_new_command_returns_error_for_existing_project(
    tmp_path,
    monkeypatch,
    capsys,
):
    create_project("my-api", directory=tmp_path)
    monkeypatch.chdir(tmp_path)

    result = run_new_command("my-api")

    captured = capsys.readouterr()

    assert result == 1
    assert "Error:" in captured.err
    assert "Successfully created" not in captured.out


def test_run_new_command_returns_error_for_invalid_name(
    monkeypatch,
    capsys,
):
    result = run_new_command("123-invalid")

    captured = capsys.readouterr()

    assert result == 1
    assert "Error:" in captured.err
    assert "Successfully created" not in captured.out


def test_run_new_command_prints_next_steps(
    tmp_path,
    monkeypatch,
    capsys,
):
    monkeypatch.chdir(tmp_path)

    result = run_new_command("my-api")

    captured = capsys.readouterr()

    assert result == 0
    assert "Successfully created PyNest project: my-api" in captured.out
    assert "cd my-api" in captured.out
    assert "python -m venv .venv" in captured.out
    assert "pip install -e" in captured.out
    assert "uvicorn my_api.main:app" in captured.out
