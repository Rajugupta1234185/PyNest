
"""Generate PyNest application components."""

import ast
import shutil
import sys
import tempfile
from pathlib import Path

from pynest.cli.commands.new import validate_project_name


def _root_module_path(project_root: Path, package_name: str) -> Path:
    package_dir = project_root / "src" / package_name
    for filename in ("app_module.py", "main.py"):
        candidate = package_dir / filename
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        f"Could not find app_module.py or main.py in {package_dir}"
    )


def _source_offset(source: str, lineno: int, byte_column: int) -> int:
    lines = source.splitlines(keepends=True)
    line_start = sum(len(line) for line in lines[: lineno - 1])
    line = lines[lineno - 1]
    char_column = len(line.encode("utf-8")[:byte_column].decode("utf-8"))
    return line_start + char_column


def _find_module_call(source: str, class_name: str):
    tree = ast.parse(source)
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or node.name != class_name:
            continue
        for decorator in node.decorator_list:
            if not isinstance(decorator, ast.Call):
                continue
            function = decorator.func
            is_module = (
                isinstance(function, ast.Name) and function.id == "Module"
            ) or (
                isinstance(function, ast.Attribute)
                and function.attr == "Module"
            )
            if is_module:
                return decorator
    raise ValueError(
        f"Could not find a @Module decorator on {class_name}."
    )


def _add_module_member(
    source: str,
    *,
    class_name: str,
    keyword_name: str,
    member_name: str,
) -> str:
    """Add a class or module to a literal tuple/list in @Module metadata."""
    call = _find_module_call(source, class_name)
    keywords = list(call.keywords)
    matching = next(
        (keyword for keyword in keywords if keyword.arg == keyword_name),
        None,
    )

    if matching is not None:
        value = matching.value
        if isinstance(value, (ast.Tuple, ast.List)):
            if any(
                isinstance(item, ast.Name) and item.id == member_name
                for item in value.elts
            ):
                return source
            members = [ast.unparse(item) for item in value.elts]
            members.append(member_name)
            trailing = "," if isinstance(value, ast.Tuple) else ""
            replacement_value = f"({', '.join(members)}{trailing})"
        else:
            raise ValueError(
                f"Cannot automatically update {keyword_name} on "
                f"{class_name}: expected a literal tuple or list."
            )
        keywords = [
            f"{keyword.arg}={replacement_value}"
            if keyword is matching
            else f"{keyword.arg}={ast.unparse(keyword.value)}"
            for keyword in keywords
        ]
    else:
        keywords = [
            f"{keyword.arg}={ast.unparse(keyword.value)}"
            for keyword in keywords
        ]
        keywords.append(f"{keyword_name}=({member_name},)")

    arguments = [ast.unparse(argument) for argument in call.args]
    call_parts = [*arguments, *keywords]
    replacement = f"{ast.unparse(call.func)}({', '.join(call_parts)})"
    start = _source_offset(source, call.lineno, call.col_offset)
    end = _source_offset(source, call.end_lineno, call.end_col_offset)
    return source[:start] + replacement + source[end:]


def _has_import(source: str, module: str, name: str, level: int) -> bool:
    tree = ast.parse(source)
    return any(
        isinstance(node, ast.ImportFrom)
        and node.module == module
        and node.level == level
        and any(
            alias.name == name and alias.asname in (None, name)
            for alias in node.names
        )
        for node in tree.body
    )


def _add_import(source: str, statement: str) -> str:
    """Insert a top-level import after the existing import block."""
    tree = ast.parse(source)
    requested = ast.parse(statement).body[0]
    if isinstance(requested, ast.ImportFrom):
        if all(
            _has_import(
                source,
                requested.module or "",
                alias.name,
                requested.level,
            )
            for alias in requested.names
        ):
            return source

    imports = [
        node
        for node in tree.body
        if isinstance(node, (ast.Import, ast.ImportFrom))
    ]
    if imports:
        insert_after = max(node.end_lineno for node in imports)
    elif (
        tree.body
        and isinstance(tree.body[0], ast.Expr)
        and isinstance(tree.body[0].value, ast.Constant)
        and isinstance(tree.body[0].value.value, str)
    ):
        insert_after = tree.body[0].end_lineno
    else:
        insert_after = 0

    lines = source.splitlines(keepends=True)
    lines.insert(insert_after, statement + "\n")
    return "".join(lines)


def _register_in_root(
    project_root: Path,
    package_name: str,
    resource_name: str,
    module_symbol: str,
) -> tuple[Path, str]:
    root_file = _root_module_path(project_root, package_name)
    source = root_file.read_text(encoding="utf-8")
    source = _add_import(
        source,
        f"from .{resource_name}.{resource_name}_module import {module_symbol}",
    )
    source = _add_module_member(
        source,
        class_name="AppModule",
        keyword_name="imports",
        member_name=module_symbol,
    )
    return root_file, source


def _write_updated_source(path: Path, source: str) -> None:
    current = path.read_text(encoding="utf-8")
    if source != current:
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="\n",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(source)
            temporary_path.replace(path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)


def _ensure_local_env_file(project_root: Path) -> bool:
    """Create an ignored local env file from the project's template."""
    env_file = project_root / ".env"
    if env_file.exists():
        return False

    example_file = project_root / ".env.example"
    env_contents = (
        example_file.read_text(encoding="utf-8")
        if example_file.is_file()
        else "# Local environment settings for PyNest.\n"
    )
    with env_file.open("x", encoding="utf-8", newline="\n") as file:
        file.write(env_contents)
    return True


def _register_feature_component(
    project_root: Path,
    package_name: str,
    resource_name: str,
    component: str,
) -> None:
    module_file = (
        project_root
        / "src"
        / package_name
        / resource_name
        / f"{resource_name}_module.py"
    )
    if not module_file.is_file():
        return

    class_name = _to_class_name(resource_name)
    if component == "controller":
        symbol = f"{class_name}Controller"
        file_module = f"{resource_name}_controller"
        metadata_key = "controllers"
    else:
        symbol = f"{class_name}Service"
        file_module = f"{resource_name}_service"
        metadata_key = "providers"

    source = module_file.read_text(encoding="utf-8")
    source = _add_import(
        source,
        f"from .{file_module} import {symbol}",
    )
    source = _add_module_member(
        source,
        class_name=f"{class_name}Module",
        keyword_name=metadata_key,
        member_name=symbol,
    )
    _write_updated_source(module_file, source)


def _reuse_registered_component(
    name: str,
    component: str,
) -> Path | None:
    """Accept an existing scaffold component without replacing its file."""
    resource_name = validate_project_name(name)
    project_root, package_name = _find_project_root()
    class_name = _to_class_name(resource_name)
    suffix = "controller" if component == "controller" else "service"
    expected_class = f"{class_name}{component.capitalize()}"
    component_file = (
        project_root
        / "src"
        / package_name
        / resource_name
        / f"{resource_name}_{suffix}.py"
    )
    module_file = component_file.parent / f"{resource_name}_module.py"
    if not component_file.is_file() or not module_file.is_file():
        return None

    try:
        tree = ast.parse(component_file.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return None

    if not any(
        isinstance(node, ast.ClassDef) and node.name == expected_class
        for node in tree.body
    ):
        return None

    _register_feature_component(
        project_root,
        package_name,
        resource_name,
        component,
    )
    return component_file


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


def _module_source(
    resource_name: str,
    *,
    include_controller: bool = True,
    include_service: bool = True,
) -> str:
    """Build module source code."""
    class_name = _to_class_name(resource_name)
    display_name = resource_name.replace("_", " ")

    imports = ["from pynest import Module"]
    providers = []
    controllers = []
    if include_controller:
        imports.append(
            f"from .{resource_name}_controller import {class_name}Controller"
        )
        controllers.append(f"{class_name}Controller")
    if include_service:
        imports.append(
            f"from .{resource_name}_service import {class_name}Service"
        )
        providers.append(f"{class_name}Service")

    providers_source = (
        f"({', '.join(providers)},)" if providers else "()"
    )
    controllers_source = (
        f"({', '.join(controllers)},)" if controllers else "()"
    )
    imports_source = "\n".join(imports)
    return f'''"""Module for {display_name}."""

{imports_source}


@Module(
    providers={providers_source},
    controllers={controllers_source},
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

    controller_file = _create_feature_file(
        name=resource_name,
        filename=f"{resource_name}_controller.py",
        source=_controller_source(resource_name),
        directory=project_root,
    )
    try:
        _register_feature_component(
            project_root,
            package_name,
            resource_name,
            "controller",
        )
    except Exception:
        controller_file.unlink(missing_ok=True)
        raise
    return controller_file


def create_service(
    name: str,
    directory: str | Path | None = None,
) -> Path:
    """Create an injectable service in the current PyNest project."""
    resource_name = validate_project_name(name)

    service_file = _create_feature_file(
        name=resource_name,
        filename=f"{resource_name}_service.py",
        source=_service_source(resource_name),
        directory=directory,
    )
    project_root, package_name = _find_project_root(
        Path(directory) if directory is not None else None
    )
    try:
        _register_feature_component(
            project_root,
            package_name,
            resource_name,
            "service",
        )
    except Exception:
        service_file.unlink(missing_ok=True)
        raise
    return service_file


def create_module(
    name: str,
    directory: str | Path | None = None,
) -> Path:
    """Create a feature module and register it with the root module."""
    resource_name = validate_project_name(name)
    project_root, package_name = _find_project_root(
        Path(directory) if directory is not None else None
    )
    feature_dir = project_root / "src" / package_name / resource_name
    class_name = _to_class_name(resource_name)
    source = _module_source(
        resource_name,
        include_controller=(
            feature_dir / f"{resource_name}_controller.py"
        ).is_file(),
        include_service=(
            feature_dir / f"{resource_name}_service.py"
        ).is_file(),
    )

    root_file, root_source = _register_in_root(
        project_root,
        package_name,
        resource_name,
        f"{class_name}Module",
    )

    module_file = _create_feature_file(
        name=resource_name,
        filename=f"{resource_name}_module.py",
        source=source,
        directory=directory,
    )
    try:
        _write_updated_source(root_file, root_source)
    except Exception:
        module_file.unlink(missing_ok=True)
        raise
    return module_file


def create_config_module(
    directory: str | Path | None = None,
) -> Path:
    """Create and register the standard ConfigModule setup."""
    source = '''"""Application configuration module."""

from pynest import ConfigModule


ConfigModuleConfig = ConfigModule.for_root(
    env_file=".env",
    is_global=True,
)
'''
    project_root, package_name = _find_project_root(
        Path(directory) if directory is not None else None
    )
    root_file, root_source = _register_in_root(
        project_root,
        package_name,
        "config",
        "ConfigModuleConfig",
    )
    config_dir = project_root / "src" / package_name / "config"
    module_path = config_dir / "config_module.py"
    if module_path.exists():
        raise FileExistsError(f"Generated file already exists: {module_path}")
    module_file = _create_feature_file(
        name="config",
        filename="config_module.py",
        source=source,
        directory=project_root,
    )
    env_created = False
    try:
        env_created = _ensure_local_env_file(project_root)
        _write_updated_source(root_file, root_source)
    except Exception:
        module_file.unlink(missing_ok=True)
        if env_created:
            (project_root / ".env").unlink(missing_ok=True)
        raise
    return module_file


def create_database_module(
    directory: str | Path | None = None,
) -> dict[str, Path]:
    """Create a SQLAlchemy database module and shared model base."""
    project_root, package_name = _find_project_root(
        Path(directory) if directory is not None else None
    )
    database_dir = project_root / "src" / package_name / "database"
    module_path = database_dir / "database_module.py"
    base_path = database_dir / "base.py"
    if module_path.exists() or base_path.exists():
        existing = [path for path in (module_path, base_path) if path.exists()]
        raise FileExistsError(
            "Database generator would overwrite existing files: "
            + ", ".join(str(path) for path in existing)
        )

    config_module_path = (
        project_root
        / "src"
        / package_name
        / "config"
        / "config_module.py"
    )
    if not config_module_path.is_file():
        create_config_module(directory=project_root)
    else:
        _ensure_local_env_file(project_root)

    root_file, root_source = _register_in_root(
        project_root,
        package_name,
        "database",
        "DatabaseModule",
    )
    module_source = '''"""Shared SQLAlchemy database module."""

from pynest import (
    ConfigService,
    Module,
    SQLAlchemyModule,
    get_sqlalchemy_session_factory_token,
)
from ..config.config_module import ConfigModuleConfig


def _database_url(config: ConfigService) -> str:
    return config.get("DATABASE_URL", "sqlite:///./app.db")


SESSION_FACTORY = get_sqlalchemy_session_factory_token()
_sqlalchemy = SQLAlchemyModule.for_root_async(
    use_factory=_database_url,
    inject=(ConfigService,),
    imports=(ConfigModuleConfig,),
)


@Module(
    imports=(_sqlalchemy,),
    exports=(SESSION_FACTORY,),
)
class DatabaseModule:
    """Configure SQLAlchemy and export its session factory."""
'''
    base_source = '''"""Shared SQLAlchemy metadata for application models."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base shared by database models."""
'''

    module_file = _create_feature_file(
        name="database",
        filename="database_module.py",
        source=module_source,
        directory=project_root,
    )
    try:
        with base_path.open("x", encoding="utf-8", newline="\n") as file:
            file.write(base_source)
        _write_updated_source(root_file, root_source)
    except Exception:
        module_file.unlink(missing_ok=True)
        base_path.unlink(missing_ok=True)
        raise
    return {
        "module": module_file,
        "base": base_path,
        "config": config_module_path,
    }


def create_ratelimit_module(
    storage: str = "memory",
    directory: str | Path | None = None,
) -> Path:
    """Create and register in-memory or Redis-backed rate-limit setup."""
    if storage not in {"memory", "redis"}:
        raise ValueError("Rate-limit storage must be 'memory' or 'redis'.")

    project_root, package_name = _find_project_root(
        Path(directory) if directory is not None else None
    )
    ratelimit_dir = project_root / "src" / package_name / "ratelimit"
    module_path = ratelimit_dir / "ratelimit_module.py"
    if module_path.exists():
        raise FileExistsError(
            f"Generated file already exists: {module_path}"
        )

    root_file, root_source = _register_in_root(
        project_root,
        package_name,
        "ratelimit",
        "RateLimitModule",
    )

    if storage == "redis":
        module_source = '''"""Shared Redis-backed rate-limit configuration."""

import os

from pynest import (
    Module,
    RateLimitModule as PyNestRateLimitModule,
    RedisModule,
)


redis_module = RedisModule.for_root(
    url=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    name="ratelimit",
)
rate_limit_config = PyNestRateLimitModule.for_root(
    limit=100,
    ttl=60,
    storage="redis",
    redis_name="ratelimit",
    imports=(redis_module,),
    is_global=True,
)


@Module(imports=(rate_limit_config,))
class RateLimitModule:
    """Configure shared Redis-backed rate limits."""
'''
        install_hint = (
            'Install Redis support with '
            'pip install "pynest-framework[redis]".'
        )
    else:
        module_source = '''"""Process-local in-memory rate-limit configuration."""

from pynest import Module, RateLimitModule as PyNestRateLimitModule


rate_limit_config = PyNestRateLimitModule.for_root(
    limit=100,
    ttl=60,
    storage="memory",
    is_global=True,
)


@Module(imports=(rate_limit_config,))
class RateLimitModule:
    """Configure process-local in-memory rate limits."""
'''
        install_hint = None

    module_source += '''

# Route or controller registration:
# from pynest import RateLimitGuard, Throttle, UseGuards
# @UseGuards(RateLimitGuard)
# @Throttle(limit=5, ttl=60, name="login")
#
# To apply the default limit globally, add RateLimitGuard to the
# create_fastapi_app call in main.py:
# from pynest import RateLimitGuard
# app = create_fastapi_app(
#     container=Container(),
#     modules=[AppModule],
#     global_guards=(RateLimitGuard,),
# )
# is_global=True above makes the provider available to the app; it does
# not register the guard globally by itself.
'''

    feature_dir = project_root / "src" / package_name / "ratelimit"
    init_file = feature_dir / "__init__.py"
    directory_preexisted = feature_dir.exists()
    init_preexisted = init_file.exists()
    module_file = _create_feature_file(
        name="ratelimit",
        filename="ratelimit_module.py",
        source=module_source,
        directory=project_root,
    )
    try:
        _write_updated_source(root_file, root_source)
    except Exception:
        module_file.unlink(missing_ok=True)
        if not init_preexisted:
            init_file.unlink(missing_ok=True)
        if not directory_preexisted and feature_dir.exists():
            feature_dir.rmdir()
        raise

    if install_hint:
        print(install_hint)
    return module_file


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
    class_name = _to_class_name(resource_name)
    root_file, root_source = _register_in_root(
        project_root,
        package_name,
        resource_name,
        f"{class_name}Module",
    )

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

        _write_updated_source(root_file, root_source)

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
    except FileExistsError as exc:
        try:
            controller_file = _reuse_registered_component(name, "controller")
        except (ValueError, SyntaxError, FileNotFoundError, OSError) as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        if controller_file is None:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        resource_name = validate_project_name(name)
        print(f"Controller already exists: {controller_file}")
        print(f"Registered in {controller_file.parent / f'{resource_name}_module.py'}")
        return 0
    except (
        ValueError,
        SyntaxError,
        FileNotFoundError,
        OSError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    resource_name = validate_project_name(name)
    class_name = _to_class_name(resource_name)

    print(f"Created controller: {controller_file}")
    print()
    module_file = controller_file.parent / f"{resource_name}_module.py"
    if module_file.is_file():
        print(f"Registered {class_name}Controller in {module_file}")
    else:
        print(
            f"Run 'pynest generate module {resource_name}' to create and "
            "register the feature module."
        )
    print()
    print("Generated endpoint:")
    print(f"  GET /{resource_name.replace('_', '-')}/")

    return 0


def run_service_command(name: str) -> int:
    """Run the service generation command."""
    try:
        service_file = create_service(name)
    except FileExistsError as exc:
        try:
            service_file = _reuse_registered_component(name, "service")
        except (ValueError, SyntaxError, FileNotFoundError, OSError) as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        if service_file is None:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        resource_name = validate_project_name(name)
        print(f"Service already exists: {service_file}")
        print(f"Registered in {service_file.parent / f'{resource_name}_module.py'}")
        return 0
    except (
        ValueError,
        SyntaxError,
        FileNotFoundError,
        OSError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    resource_name = validate_project_name(name)
    class_name = _to_class_name(resource_name)

    print(f"Created service: {service_file}")
    print()
    module_file = service_file.parent / f"{resource_name}_module.py"
    if module_file.is_file():
        print(f"Registered {class_name}Service in {module_file}")
    else:
        print(
            f"Run 'pynest generate module {resource_name}' to create and "
            "register the feature module."
        )

    return 0


def run_module_command(name: str) -> int:
    """Run the module generation command."""
    try:
        module_file = create_module(name)
    except (
        ValueError,
        SyntaxError,
        FileExistsError,
        FileNotFoundError,
        OSError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    resource_name = validate_project_name(name)
    class_name = _to_class_name(resource_name)

    print(f"Created module: {module_file}")
    print()
    print(f"Registered {class_name}Module in the root AppModule.")

    return 0


def run_resource_command(name: str) -> int:
    """Run the resource generation command."""
    try:
        files = create_resource(name)
    except (
        ValueError,
        SyntaxError,
        FileExistsError,
        FileNotFoundError,
        OSError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    resource_name = validate_project_name(name)
    class_name = _to_class_name(resource_name)

    print(f"Created resource: {resource_name}")

    for component, path in files.items():
        print(f"  {component.capitalize()}: {path}")

    print()
    print(f"Registered {class_name}Module in the root AppModule.")

    return 0


def run_config_command(name: str | None = None) -> int:
    """Generate the application's global ConfigModule setup."""
    try:
        module_file = create_config_module()
    except (
        ValueError,
        SyntaxError,
        FileExistsError,
        FileNotFoundError,
        OSError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Created config module: {module_file}")
    print("Registered ConfigModuleConfig in the root AppModule.")
    return 0


def run_database_command(name: str | None = None) -> int:
    """Generate a SQLAlchemy database module and shared model base."""
    try:
        files = create_database_module()
    except (
        ValueError,
        SyntaxError,
        FileExistsError,
        FileNotFoundError,
        OSError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print("Created SQLAlchemy database setup:")
    print(f"  Module: {files['module']}")
    print(f"  Model base: {files['base']}")
    print(f"  Config module: {files['config']}")
    print("Registered DatabaseModule in the root AppModule.")
    print(
        'Install the optional integration with '
        'pip install "pynest-framework[sqlalchemy]".'
    )
    return 0


def run_ratelimit_command(storage: str = "memory") -> int:
    """Generate the application's rate-limit module setup."""
    try:
        module_file = create_ratelimit_module(storage=storage)
    except (
        ValueError,
        SyntaxError,
        FileExistsError,
        FileNotFoundError,
        OSError,
    ) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Created {storage} rate-limit module: {module_file}")
    print("Registered RateLimitModule in the root AppModule.")
    print(
        "Add @UseGuards(RateLimitGuard) to a controller or route, or "
        "follow the comments in ratelimit_module.py to register it globally."
    )
    return 0
