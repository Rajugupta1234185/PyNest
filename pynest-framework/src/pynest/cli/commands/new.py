
"""Create a new PyNest project."""

import re
import shutil
import sys

from pathlib import Path


PROJECT_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


def validate_project_name(name: str) -> str:
    """Validate a project name and return its Python package name."""

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Project name cannot be empty.")

    name = name.strip()

    if not PROJECT_NAME_PATTERN.fullmatch(name):
        raise ValueError(
            "Invalid project name. Use letters, numbers, hyphens "
            "and underscores. The name must start with a letter."
        )

    package_name = name.replace("-", "_")

    if package_name.startswith("_"):
        raise ValueError("Project name must start with a letter.")

    return package_name.lower()


def _project_templates(project_name: str, package_name: str) -> dict[str, str]:
    """Return all starter project files."""

    return {
        f"src/{package_name}/__init__.py": '"""Application package."""\n',

        f"src/{package_name}/app_module.py": '''"""Root application module."""

from pynest import Controller, Get, Module


@Controller("/")
class AppController:

    @Get("/")
    async def root(self):
        return {
            "message": "Welcome to PyNest!",
            "application": "__PROJECT_NAME__",
        }


@Module(
    controllers=(AppController,),
)
class AppModule:
    """Root application module."""
'''.replace("__PROJECT_NAME__", project_name),

        f"src/{package_name}/main.py": '''"""PyNest application entry point."""

from pynest import Container, create_fastapi_app

from .app_module import AppModule


app = create_fastapi_app(
    container=Container(),
    modules=[AppModule],
)
''',

        "tests/test_app.py": f'''"""Tests for the generated application."""

from fastapi.testclient import TestClient

from {package_name}.main import app


def test_root_endpoint_returns_welcome_message():
    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {{
        "message": "Welcome to PyNest!",
        "application": "{project_name}",
    }}
''',

        "pyproject.toml": f'''[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "{project_name}"
version = "0.1.0"
description = "A PyNest application"
requires-python = ">=3.11"
dependencies = [
    "pynest-framework>=0.1.0",
    "uvicorn[standard]>=0.30",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "httpx>=0.27",
]

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
''',

        ".env.example": '''# Application configuration
APP_ENV=development
APP_HOST=127.0.0.1
APP_PORT=8000
''',

        ".gitignore": '''__pycache__/
*.py[cod]
.pytest_cache/
.venv/
venv/
.env
dist/
build/
*.egg-info/
.coverage
htmlcov/
''',

        "README.md": f'''# {project_name}

A backend application built with [PyNest](https://pypi.org/project/pynest-framework/).

## Requirements

- Python 3.11+
- pip

## Setup

Create and activate a virtual environment:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\\Scripts\\Activate.ps1
```

Install dependencies:

```bash
pip install -e ".[dev]"
```

## Run the application

```bash
uvicorn {package_name}.main:app --reload --app-dir src
```

The application will be available at:

- http://127.0.0.1:8000/
- http://127.0.0.1:8000/docs

## Run tests

```bash
pytest
```

## Project structure

```text
{project_name}/
├── src/
│   └── {package_name}/
│       ├── __init__.py
│       ├── app_module.py
│       └── main.py
├── tests/
│   └── test_app.py
├── .env.example
├── .gitignore
├── pyproject.toml
└── README.md
```
''',
    }


def create_project(
    name: str,
    directory: str | Path | None = None,
) -> Path:
    """
    Create a new PyNest project.

    Args:
        name: Project directory name.
        directory: Parent directory. Defaults to the current directory.

    Returns:
        The created project directory.

    Raises:
        ValueError: If the project name is invalid.
        FileExistsError: If the target already exists.
        OSError: If the filesystem operation fails.
    """

    package_name = validate_project_name(name)

    parent = Path(directory) if directory is not None else Path.cwd()
    parent = parent.resolve()

    target = parent / name.strip()

    if target.exists():
        raise FileExistsError(
            f"Destination already exists: {target}"
        )

    if target.is_symlink():
        raise ValueError("Project destination cannot be a symbolic link.")

    templates = _project_templates(name.strip(), package_name)

    try:
        target.mkdir(parents=False, exist_ok=False)

        for relative_path, content in templates.items():
            file_path = target / relative_path

            file_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            file_path.write_text(
                content,
                encoding="utf-8",
                newline="\n",
            )

    except Exception:
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)
        raise

    return target


def run_new_command(name: str) -> int:
    """Run the new-project CLI command."""

    try:
        project_path = create_project(name)

    except (ValueError, FileExistsError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print()
    print(f"Successfully created PyNest project: {name}")
    print()
    print("Next steps:")
    print(f"  cd {name}")
    print("  python -m venv .venv")
    print("  pip install -e \".[dev]\"")
    print(
        "  uvicorn "
        f"{project_path.name.replace('-', '_')}.main:app "
        "--reload --app-dir src"
    )
    print()

    return 0
