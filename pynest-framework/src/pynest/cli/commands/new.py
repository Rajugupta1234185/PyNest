"""Create a new PyNest project."""

import re
import shutil
import sys

from pathlib import Path


PROJECT_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
PROJECT_TEMPLATES = ("modular", "simple")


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

    return name.replace("-", "_").lower()


def _modular_application_files(
    project_name: str,
    package_name: str,
) -> dict[str, str]:
    """Return the source files for the modular starter project."""
    return {
        f"src/{package_name}/app_module.py": '''"""Root application module."""

from pynest import Controller, Get, Module

from .products.products_module import ProductsModule
from .users.users_module import UsersModule


@Controller("/")
class AppController:
    @Get("/")
    async def root(self):
        return {
            "message": "Welcome to PyNest!",
            "application": "__PROJECT_NAME__",
        }


@Module(
    imports=(UsersModule, ProductsModule),
    controllers=(AppController,),
)
class AppModule:
    """Compose the application's feature modules."""
'''.replace("__PROJECT_NAME__", project_name),
        f"src/{package_name}/users/__init__.py": (
            '"""Users feature."""\n'
        ),
        f"src/{package_name}/users/users_module.py": '''"""Users feature module."""

from pynest import Module

from .users_controller import UsersController
from .users_service import UsersService


@Module(
    providers=(UsersService,),
    controllers=(UsersController,),
)
class UsersModule:
    pass
''',
        f"src/{package_name}/users/users_controller.py": '''"""HTTP routes for users."""

from pynest import Body, Controller, Get, Post

from .users_service import UsersService


@Controller("/users")
class UsersController:
    def __init__(self, users_service: UsersService):
        self.users_service = users_service

    @Get("/")
    async def find_all(self):
        return await self.users_service.find_all()

    @Post("/")
    async def create(self, user: dict = Body()):
        return await self.users_service.create(user)
''',
        f"src/{package_name}/users/users_service.py": '''"""Business logic for users."""

from pynest import Injectable


@Injectable()
class UsersService:
    def __init__(self):
        self._users = []

    async def find_all(self):
        return list(self._users)

    async def create(self, user: dict):
        saved_user = dict(user)
        saved_user["id"] = len(self._users) + 1
        self._users.append(saved_user)
        return saved_user
''',
        f"src/{package_name}/products/__init__.py": (
            '"""Products feature."""\n'
        ),
        f"src/{package_name}/products/products_module.py": '''"""Products feature module."""

from pynest import Module

from .products_controller import ProductsController
from .products_service import ProductsService


@Module(
    providers=(ProductsService,),
    controllers=(ProductsController,),
)
class ProductsModule:
    pass
''',
        f"src/{package_name}/products/products_controller.py": '''"""HTTP routes for products."""

from pynest import Controller, Get

from .products_service import ProductsService


@Controller("/products")
class ProductsController:
    def __init__(self, products_service: ProductsService):
        self.products_service = products_service

    @Get("/")
    async def find_all(self):
        return await self.products_service.find_all()
''',
        f"src/{package_name}/products/products_service.py": '''"""Business logic for products."""

from pynest import Injectable


@Injectable()
class ProductsService:
    async def find_all(self):
        return [
            {"id": 1, "name": "Sample product"},
        ]
''',
        f"src/{package_name}/main.py": '''"""PyNest application entry point."""

from pynest import Container, create_fastapi_app

from .app_module import AppModule


app = create_fastapi_app(
    container=Container(),
    modules=[AppModule],
)
''',
    }


def _simple_application_files(
    project_name: str,
) -> dict[str, str]:
    """Return the source files for the single-file starter project."""
    return {
        "src/{package_name}/main.py": '''"""Single-file PyNest application."""

from pynest import Container, Controller, Get, Module, create_fastapi_app


@Controller("/")
class AppController:
    @Get("/")
    async def root(self):
        return {
            "message": "Welcome to PyNest!",
            "application": "__PROJECT_NAME__",
        }


@Module(controllers=(AppController,))
class AppModule:
    pass


app = create_fastapi_app(
    container=Container(),
    modules=[AppModule],
)
'''.replace("__PROJECT_NAME__", project_name),
    }


def _project_readme(
    project_name: str,
    package_name: str,
    template: str,
) -> str:
    if template == "modular":
        structure = f'''{project_name}/
├── src/{package_name}/
│   ├── __init__.py
│   ├── main.py
│   ├── app_module.py
│   ├── users/
│   │   ├── __init__.py
│   │   ├── users_module.py
│   │   ├── users_controller.py
│   │   └── users_service.py
│   └── products/
│       ├── __init__.py
│       ├── products_module.py
│       ├── products_controller.py
│       └── products_service.py
├── tests/test_app.py
├── pyproject.toml
├── README.md
├── .env.example
└── .gitignore'''
        routes = '''- `GET /` - starter greeting
- `GET /users/` - list users
- `POST /users/` - add a user
- `GET /products/` - list sample products'''
    else:
        structure = f'''{project_name}/
├── src/{package_name}/
│   ├── __init__.py
│   └── main.py  # Controller, module, and app in one file
├── tests/test_app.py
├── pyproject.toml
├── README.md
├── .env.example
└── .gitignore'''
        routes = "- `GET /` - starter greeting"

    return f'''# {project_name}

A Python backend application built with [PyNest](https://pypi.org/project/pynest-framework/).

## Requirements

- Python 3.11 or later
- pip

## Install

Create and activate a virtual environment:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.venv\\Scripts\\Activate.ps1
```

Install the application and development tools:

```bash
python -m pip install -e ".[dev]"
```

## Run

```bash
uvicorn {package_name}.main:app --reload --app-dir src
```

Open <http://127.0.0.1:8000/> for the starter route and <http://127.0.0.1:8000/docs> for interactive API documentation.

## Routes

{routes}

## Generate features

```bash
pynest generate resource orders
pynest generate config
pynest generate database
pynest generate ratelimit
pynest generate ratelimit --redis
```

Generated resources and modules are registered in `AppModule`. The database
generator creates SQLAlchemy setup and configuration files; install the
optional integration with `pip install "pynest-framework[sqlalchemy]"`. The
rate-limit generator defaults to process-local memory storage. Pass `--redis`
to generate shared Redis storage; install it with
`pip install "pynest-framework[redis]"`.

## Test

```bash
pytest
```

## Project structure

```text
{structure}
```

The `{template}` template was generated by `pynest new {project_name} --template {template}`. The modular template keeps each feature's controller, service, and module in its own package. The simple template puts the complete starter app in `main.py`.
'''


def _project_templates(
    project_name: str,
    package_name: str,
    template: str = "modular",
) -> dict[str, str]:
    """Return all starter files for the selected application template."""
    if template not in PROJECT_TEMPLATES:
        raise ValueError(
            f"Unknown project template {template!r}. "
            f"Choose one of: {', '.join(PROJECT_TEMPLATES)}."
        )

    if template == "modular":
        application_files = _modular_application_files(
            project_name,
            package_name,
        )
    else:
        application_files = _simple_application_files(project_name)
        application_files = {
            path.format(package_name=package_name): content
            for path, content in application_files.items()
        }

    templates = {
        f"src/{package_name}/__init__.py": '"""Application package."""\n',
        **application_files,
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
        "README.md": _project_readme(
            project_name,
            package_name,
            template,
        ),
        ".env.example": '''# Optional local application settings
APP_ENV=development
APP_HOST=127.0.0.1
APP_PORT=8000
''',
    }

    if template == "modular":
        templates["tests/test_app.py"] += '''

def test_users_routes_use_the_users_service():
    with TestClient(app) as client:
        created = client.post("/users/", json={"name": "Ada"})
        listed = client.get("/users/")

    assert created.status_code == 200
    assert created.json() == {"name": "Ada", "id": 1}
    assert listed.json() == [{"name": "Ada", "id": 1}]


def test_products_route_returns_sample_products():
    with TestClient(app) as client:
        response = client.get("/products/")

    assert response.status_code == 200
    assert response.json() == [{"id": 1, "name": "Sample product"}]
'''

    return templates


def create_project(
    name: str,
    directory: str | Path | None = None,
    template: str = "modular",
) -> Path:
    """
    Create a new PyNest project.

    Args:
        name: Project directory name.
        directory: Parent directory. Defaults to the current directory.
        template: ``modular`` (default) or ``simple``.

    Returns:
        The created project directory.

    Raises:
        ValueError: If the project name or template is invalid.
        FileExistsError: If the target already exists.
        OSError: If the filesystem operation fails.
    """
    package_name = validate_project_name(name)
    name = name.strip()

    if template not in PROJECT_TEMPLATES:
        raise ValueError(
            f"Unknown project template {template!r}. "
            f"Choose one of: {', '.join(PROJECT_TEMPLATES)}."
        )

    parent = Path(directory) if directory is not None else Path.cwd()
    parent = parent.resolve()

    target = parent / name

    if target.exists():
        raise FileExistsError(f"Destination already exists: {target}")

    if target.is_symlink():
        raise ValueError("Project destination cannot be a symbolic link.")

    templates = _project_templates(name, package_name, template)

    try:
        target.mkdir(parents=False, exist_ok=False)

        for relative_path, content in templates.items():
            file_path = target / relative_path
            file_path.parent.mkdir(parents=True, exist_ok=True)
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


def run_new_command(
    name: str,
    template: str = "modular",
) -> int:
    """Run the new-project CLI command."""
    try:
        project_path = create_project(name, template=template)
        package_name = validate_project_name(name)

    except (ValueError, FileExistsError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print()
    print(f"Successfully created PyNest project: {project_path.name}")
    print(f"Template: {template}")
    print()
    print("Next steps:")
    print(f"  cd {project_path.name}")
    print("  python -m venv .venv")
    print('  pip install -e ".[dev]"')
    print(
        f"  uvicorn {package_name}.main:app "
        "--reload --app-dir src"
    )
    print()

    return 0
