
"""Generate PyNest application components."""

import shutil
import sys
from pathlib import Path

from pynest.cli.commands.new import validate_project_name


def _to_class_name(name: str) -> str:
    """Convert a snake_case name to PascalCase."""
    return "".join(part.capitalize() for part in name.split("_"))


def _find_project_root(
    start: Path | None = None,
) -> tuple[Path, str]:
    """Find the nearest valid PyNest project."""
    current = (start or Path.cwd()).resolve()

    for candidate in (current, *current.parents):
        pyproject = candidate / "pyproject.toml"

        if not pyproject.is_file():
            continue

        try:
            import tomllib

            config = tomllib.loads(
                pyproject.read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            continue

        project_name = config.get("project", {}).get("name")

        if not isinstance(project_name, str):
            continue

        try:
            package_name = validate_project_name(project_name)
        except ValueError:
            continue

        package_dir = candidate / "src" / package_name

        if (
            package_dir.is_dir()
            and (package_dir / "__init__.py").is_file()
        ):
            return candidate, package_name

    raise FileNotFoundError(
        "Could not find a PyNest project. Run this command from "
        "inside a project created with 'pynest new'."
    )


def _create_feature_file(
    name: str,
    filename: str,
    source: str,
    directory: str | Path | None = None,
) -> Path:
    """Create a file inside a feature package without overwriting files."""
    resource_name = validate_project_name(name)

    project_root, package_name = _find_project_root(
        Path(directory) if directory is not None else None
    )

    feature_dir = project_root / "src" / package_name / resource_name
    target_file = feature_dir / filename
    init_file = feature_dir / "__init__.py"

    if target_file.exists():
        raise FileExistsError(
            f"Generated file already exists: {target_file}"
        )

    directory_created = not feature_dir.exists()
    init_created = False
    file_created = False

    try:
        feature_dir.mkdir(parents=True, exist_ok=True)

        if not init_file.exists():
            with init_file.open(
                "x",
                encoding="utf-8",
                newline="\n",
            ) as file:
                file.write(
                    f'"""The {resource_name} feature package."""\n'
                )

            init_created = True

        with target_file.open(
            "x",
            encoding="utf-8",
            newline="\n",
        ) as file:
            file.write(source)

        file_created = True

    except Exception:
        if file_created:
            target_file.unlink(missing_ok=True)

        if init_created:
            init_file.unlink(missing_ok=True)

        if directory_created and feature_dir.exists():
            shutil.rmtree(feature_dir, ignore_errors=True)

        raise

    return target_file


def _controller_source(resource_name: str) -> str:
    """Build controller source code."""
    class_name = _to_class_name(resource_name)
    display_name = resource_name.replace("_", " ")
    route_path = "/" + resource_name.replace("_", "-")

    return f'''"""Controller for {display_name}."""

from pynest import Controller, Get


@Controller("{route_path}")
class {class_name}Controller:
    """Handle {display_name} requests."""

    @Get("/")
    async def find_all(self):
        """Return all {display_name}."""
        return {{"data": []}}
'''


def _service_source(resource_name: str) -> str:
    """Build service source code."""
    class_name = _to_class_name(resource_name)
    display_name = resource_name.replace("_", " ")

    return f'''"""Service for {display_name}."""

from pynest import Injectable


@Injectable()
class {class_name}Service:
    """Handle {display_name} business logic."""

    async def find_all(self):
        """Return all {display_name}."""
        return {{"data": []}}

    async def find_one(self, resource_id: int):
        """Return a {display_name} item by ID."""
        return {{"id": resource_id}}

    async def create(self, data: dict):
        """Create a {display_name} item."""
        return data

    async def update(self, resource_id: int, data: dict):
        """Update a {display_name} item."""
        return {{"id": resource_id, **data}}

    async def remove(self, resource_id: int):
        """Remove a {display_name} item."""
        return {{"deleted": True, "id": resource_id}}
'''


def _module_source(resource_name: str) -> str:
    """Build module source code."""
    class_name = _to_class_name(resource_name)
    display_name = resource_name.replace("_", " ")

    return f'''"""Module for {display_name}."""

from pynest import Module
from .{resource_name}_controller import {class_name}Controller
from .{resource_name}_service import {class_name}Service


@Module(
    providers=({class_name}Service,),
    controllers=({class_name}Controller,),
    imports=(),
    exports=(),
)
class {class_name}Module:
    """{display_name.capitalize()} feature module."""
'''


def create_controller(
    name: str,
    directory: str | Path | None = None,
) -> Path:
    """Create a controller in the current PyNest project."""
    resource_name = validate_project_name(name)

    project_root, package_name = _find_project_root(
        Path(directory) if directory is not None else None
    )

    feature_dir = project_root / "src" / package_name / resource_name
    init_file = feature_dir / "__init__.py"

    # Reject an unrelated existing directory, but allow a feature package
    # that has already been initialized by another PyNest generator.
    if feature_dir.exists() and not init_file.is_file():
        raise FileExistsError(
            f"Feature directory already exists: {feature_dir}"
        )

    return _create_feature_file(
        name=resource_name,
        filename=f"{resource_name}_controller.py",
        source=_controller_source(resource_name),
        directory=project_root,
    )


def create_service(
    name: str,
    directory: str | Path | None = None,
) -> Path:
    """Create an injectable service in the current PyNest project."""
    resource_name = validate_project_name(name)

    return _create_feature_file(
        name=resource_name,
        filename=f"{resource_name}_service.py",
        source=_service_source(resource_name),
        directory=directory,
    )


def create_module(
    name: str,
    directory: str | Path | None = None,
) -> Path:
    """Create an empty feature module in the current PyNest project."""
    resource_name = validate_project_name(name)
    class_name = _to_class_name(resource_name)
    display_name = resource_name.replace("_", " ")

    source = f'''"""Module for {display_name}."""

from pynest import Module


@Module(
    providers=(),
    controllers=(),
    imports=(),
    exports=(),
)
class {class_name}Module:
    """{display_name.capitalize()} feature module."""
'''

    return _create_feature_file(
        name=resource_name,
        filename=f"{resource_name}_module.py",
        source=source,
        directory=directory,
    )


def create_resource(
    name: str,
    directory: str | Path | None = None,
) -> dict[str, Path]:
    """Atomically create a controller, service, and module."""
    resource_name = validate_project_name(name)

    project_root, package_name = _find_project_root(
        Path(directory) if directory is not None else None
    )

    feature_dir = project_root / "src" / package_name / resource_name

    generated_sources = {
        f"{resource_name}_controller.py": _controller_source(resource_name),
        f"{resource_name}_service.py": _service_source(resource_name),
        f"{resource_name}_module.py": _module_source(resource_name),
    }

    target_files = {
        filename: feature_dir / filename
        for filename in generated_sources
    }

    init_file = feature_dir / "__init__.py"

    # Check all generated targets before creating anything.
    existing_files = [
        path for path in target_files.values() if path.exists()
    ]

    if existing_files:
        raise FileExistsError(
            "One or more generated files already exist: "
            + ", ".join(str(path) for path in existing_files)
        )

    directory_created = not feature_dir.exists()
    init_created = False
    created_files: list[Path] = []

    try:
        feature_dir.mkdir(parents=True, exist_ok=True)

        if not init_file.exists():
            with init_file.open(
                "x",
                encoding="utf-8",
                newline="\n",
            ) as file:
                file.write(
                    f'"""The {resource_name} feature package."""\n'
                )

            init_created = True

        for filename, source in generated_sources.items():
            target_file = target_files[filename]

            with target_file.open(
                "x",
                encoding="utf-8",
                newline="\n",
            ) as file:
                file.write(source)

            created_files.append(target_file)

    except Exception:
        for path in reversed(created_files):
            path.unlink(missing_ok=True)

        if init_created:
            init_file.unlink(missing_ok=True)

        if directory_created and feature_dir.exists():
            shutil.rmtree(feature_dir, ignore_errors=True)

        raise

    return {
        "controller": target_files[f"{resource_name}_controller.py"],
        "service": target_files[f"{resource_name}_service.py"],
        "module": target_files[f"{resource_name}_module.py"],
    }


def run_controller_command(name: str) -> int:
    """Run the controller generation command."""
    try:
        controller_file = create_controller(name)
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    resource_name = validate_project_name(name)
    class_name = _to_class_name(resource_name)

    print(f"Created controller: {controller_file}")
    print()
    print("Register it in your root module:")
    print(
        f"  from .{resource_name}.{resource_name}_controller "
        f"import {class_name}Controller"
    )
    print()
    print(
        f"  @Module(controllers=(AppController, {class_name}Controller))"
    )
    print()
    print("Generated endpoint:")
    print(f"  GET /{resource_name.replace('_', '-')}/")

    return 0


def run_service_command(name: str) -> int:
    """Run the service generation command."""
    try:
        service_file = create_service(name)
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    resource_name = validate_project_name(name)
    class_name = _to_class_name(resource_name)

    print(f"Created service: {service_file}")
    print()
    print("Register it in your root module:")
    print(
        f"  from .{resource_name}.{resource_name}_service "
        f"import {class_name}Service"
    )
    print()
    print(f"  @Module(providers=(..., {class_name}Service))")

    return 0


def run_module_command(name: str) -> int:
    """Run the module generation command."""
    try:
        module_file = create_module(name)
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    resource_name = validate_project_name(name)
    class_name = _to_class_name(resource_name)

    print(f"Created module: {module_file}")
    print()
    print("Import it into your root module:")
    print(
        f"  from .{resource_name}.{resource_name}_module "
        f"import {class_name}Module"
    )
    print()
    print(f"  @Module(imports=(..., {class_name}Module))")

    return 0


def run_resource_command(name: str) -> int:
    """Run the resource generation command."""
    try:
        files = create_resource(name)
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    resource_name = validate_project_name(name)
    class_name = _to_class_name(resource_name)

    print(f"Created resource: {resource_name}")

    for component, path in files.items():
        print(f"  {component.capitalize()}: {path}")

    print()
    print("Import the feature module into your root module:")
    print(
        f"  from .{resource_name}.{resource_name}_module "
        f"import {class_name}Module"
    )
    print()
    print(f"  @Module(imports=(..., {class_name}Module))")

    return 0
