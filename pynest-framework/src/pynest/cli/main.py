
"""PyNest command-line entry point."""

import argparse
import sys
from collections.abc import Callable
from importlib.metadata import PackageNotFoundError, version

from pynest.cli.commands.generate import (
    run_config_command,
    run_controller_command,
    run_database_command,
    run_module_command,
    run_resource_command,
    run_service_command,
)
from pynest.cli.commands.new import (
    PROJECT_TEMPLATES,
    run_new_command,
)

CommandHandler = Callable[..., int]


def get_version() -> str:
    """Return the installed PyNest version."""
    try:
        return version("pynest-framework")
    except PackageNotFoundError:
        return "0.1.0"


def create_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="pynest",
        description=(
            "PyNest - A modular Python backend framework "
            "powered by FastAPI."
        ),
        epilog=(
            "Examples:\n"
            "  pynest new my-api\n"
            "  pynest new my-prototype --template simple\n"
            "  pynest generate controller users\n"
            "  pynest g service users\n"
            "  pynest g resource users\n"
            "  pynest g config\n"
            "  pynest g database"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"PyNest {get_version()}",
        help="Show the installed PyNest version.",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        metavar="command",
    )

    # New project command.
    new_parser = subparsers.add_parser(
        "new",
        help="Create a new PyNest project.",
        description="Create a new PyNest application.",
    )
    new_parser.add_argument(
        "name",
        help="Name of the new project.",
    )
    new_parser.add_argument(
        "--template",
        choices=PROJECT_TEMPLATES,
        default="modular",
        help="Project template to generate (default: modular).",
    )

    # Generate command.
    generate_parser = subparsers.add_parser(
        "generate",
        aliases=["g"],
        help="Generate an application component.",
        description="Generate a component inside a PyNest project.",
    )

    generate_subparsers = generate_parser.add_subparsers(
        dest="generator",
        required=True,
        metavar="component",
    )

    generators = (
        (
            "controller",
            ("co",),
            "Generate a controller.",
            "Generate an HTTP controller.",
            True,
        ),
        (
            "service",
            ("s",),
            "Generate an injectable service.",
            "Generate an injectable service.",
            True,
        ),
        (
            "module",
            ("mo",),
            "Generate a feature module.",
            "Generate a PyNest feature module.",
            True,
        ),
        (
            "resource",
            ("res", "r"),
            "Generate a controller, service, and module.",
            (
                "Generate a complete feature resource containing "
                "a controller, service, and module."
            ),
            True,
        ),
        (
            "config",
            ("cfg",),
            "Generate and register ConfigModule setup.",
            "Generate application environment configuration setup.",
            False,
        ),
        (
            "database",
            ("db",),
            "Generate and register a SQLAlchemy database module.",
            "Generate SQLAlchemy database module and model base files.",
            False,
        ),
    )

    for name, aliases, help_text, description, takes_name in generators:
        component_parser = generate_subparsers.add_parser(
            name,
            aliases=list(aliases),
            help=help_text,
            description=description,
        )
        if takes_name:
            component_parser.add_argument(
                "name",
                help=f"Name of the {name}.",
            )

    return parser


def _get_command_handlers() -> dict[str, CommandHandler]:
    """Return the supported generator command handlers."""
    return {
        "controller": run_controller_command,
        "co": run_controller_command,
        "service": run_service_command,
        "s": run_service_command,
        "module": run_module_command,
        "mo": run_module_command,
        "resource": run_resource_command,
        "res": run_resource_command,
        "r": run_resource_command,
        "config": run_config_command,
        "cfg": run_config_command,
        "database": run_database_command,
        "db": run_database_command,
    }


def _dispatch_command(args: argparse.Namespace) -> int:
    """Dispatch parsed CLI arguments to their command handlers."""
    if args.command == "new":
        return run_new_command(args.name, template=args.template)

    if args.command in ("generate", "g"):
        handler = _get_command_handlers().get(args.generator)

        if handler is None:
            print(
                f"Error: Unknown generator '{args.generator}'.",
                file=sys.stderr,
            )
            return 2

        return handler(getattr(args, "name", None))

    print(
        f"Error: Unknown command '{args.command}'.",
        file=sys.stderr,
    )
    return 2


def main(argv: list[str] | None = None) -> int:
    """Run the PyNest CLI."""
    parser = create_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    return _dispatch_command(args)


if __name__ == "__main__":
    sys.exit(main())
