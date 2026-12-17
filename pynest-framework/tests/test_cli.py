
"""Integration tests for the PyNest command-line interface."""

import shutil
import subprocess

import pytest

from pynest.cli.main import create_parser, get_version, main


@pytest.fixture(scope="module")
def pynest_executable():
    """Locate the installed PyNest console executable."""
    executable = shutil.which("pynest")

    if executable is None:
        pytest.skip(
            "The PyNest console executable is not installed or not on PATH. "
            "Run 'python -m pip install -e .' first."
        )

    return executable


def run_cli(executable, *args, cwd=None, timeout=30):
    """Execute the installed PyNest CLI in a non-interactive process."""
    return subprocess.run(
        [executable, *args],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


# ---------------------------------------------------------------------------
# Parser tests
# ---------------------------------------------------------------------------


def test_cli_parser_has_correct_program_name():
    parser = create_parser()

    assert parser.prog == "pynest"


def test_cli_version_is_available():
    assert get_version()


# ---------------------------------------------------------------------------
# In-process CLI tests
# ---------------------------------------------------------------------------


def test_cli_help_returns_success(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])

    assert exc.value.code == 0

    output = capsys.readouterr().out
    assert "PyNest" in output
    assert "--version" in output


def test_cli_version_argument(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])

    assert exc.value.code == 0

    output = capsys.readouterr().out
    assert "PyNest" in output


def test_cli_without_arguments_displays_help(capsys):
    result = main([])

    assert result == 0

    output = capsys.readouterr().out
    assert "usage:" in output.lower()
    assert "PyNest" in output


# ---------------------------------------------------------------------------
# Installed executable tests
# ---------------------------------------------------------------------------


def test_installed_cli_help(pynest_executable):
    result = run_cli(pynest_executable, "--help")

    assert result.returncode == 0
    assert "PyNest" in result.stdout
    assert "new" in result.stdout
    assert "generate" in result.stdout


def test_installed_cli_version(pynest_executable):
    result = run_cli(pynest_executable, "--version")

    assert result.returncode == 0
    assert "PyNest" in result.stdout
    assert get_version() in result.stdout


def test_installed_cli_without_arguments_displays_help(
    pynest_executable,
    tmp_path,
):
    result = run_cli(
        pynest_executable,
        cwd=tmp_path,
    )

    assert result.returncode == 0
    assert "usage:" in result.stdout.lower()


def test_installed_cli_invalid_command_returns_error(
    pynest_executable,
    tmp_path,
):
    result = run_cli(
        pynest_executable,
        "invalid-command",
        cwd=tmp_path,
    )

    assert result.returncode == 2
    assert "invalid choice" in result.stderr.lower()


def test_installed_cli_generate_without_component_returns_error(
    pynest_executable,
    tmp_path,
):
    result = run_cli(
        pynest_executable,
        "generate",
        cwd=tmp_path,
    )

    assert result.returncode == 2
    assert "usage:" in result.stderr.lower()


def test_installed_cli_generate_without_name_returns_error(
    pynest_executable,
    tmp_path,
):
    result = run_cli(
        pynest_executable,
        "generate",
        "service",
        cwd=tmp_path,
    )

    assert result.returncode == 2
    assert "required" in result.stderr.lower()


# ---------------------------------------------------------------------------
# Project creation through the installed executable
# ---------------------------------------------------------------------------


def test_installed_cli_creates_project(
    pynest_executable,
    tmp_path,
):
    result = run_cli(
        pynest_executable,
        "new",
        "cli-demo",
        cwd=tmp_path,
    )

    project_path = tmp_path / "cli-demo"

    assert result.returncode == 0, result.stderr
    assert project_path.is_dir()
    assert (project_path / "pyproject.toml").is_file()
    assert (project_path / "src" / "cli_demo").is_dir()


def test_installed_cli_refuses_existing_project(
    pynest_executable,
    tmp_path,
):
    project_path = tmp_path / "existing-project"
    project_path.mkdir()

    result = run_cli(
        pynest_executable,
        "new",
        "existing-project",
        cwd=tmp_path,
    )

    assert result.returncode != 0
    assert project_path.is_dir()


# ---------------------------------------------------------------------------
# Generator command integration tests
# ---------------------------------------------------------------------------


@pytest.fixture
def generated_project(pynest_executable, tmp_path):
    """Create a real project using the installed CLI."""
    result = run_cli(
        pynest_executable,
        "new",
        "generator-demo",
        cwd=tmp_path,
    )

    assert result.returncode == 0, result.stderr

    return tmp_path / "generator-demo"


@pytest.mark.parametrize(
    ("command", "component", "name"),
    [
        ("generate", "controller", "users"),
        ("generate", "service", "products"),
        ("generate", "module", "orders"),
        ("g", "controller", "customers"),
        ("g", "service", "payments"),
        ("g", "module", "inventory"),
    ],
)
def test_installed_cli_generates_components(
    pynest_executable,
    generated_project,
    command,
    component,
    name,
):
    result = run_cli(
        pynest_executable,
        command,
        component,
        name,
        cwd=generated_project,
    )

    assert result.returncode == 0, result.stderr
    assert name in result.stdout.lower()


@pytest.mark.parametrize(
    ("alias", "name"),
    [
        ("co", "accounts"),
        ("s", "notifications"),
        ("mo", "analytics"),
    ],
)
def test_installed_cli_generator_aliases(
    pynest_executable,
    generated_project,
    alias,
    name,
):
    result = run_cli(
        pynest_executable,
        "g",
        alias,
        name,
        cwd=generated_project,
    )

    assert result.returncode == 0, result.stderr
    assert name in result.stdout.lower()


@pytest.mark.parametrize(
    "alias",
    ["resource", "res", "r"],
)
def test_installed_cli_resource_aliases(
    pynest_executable,
    generated_project,
    alias,
):
    result = run_cli(
        pynest_executable,
        "generate",
        alias,
        f"feature_{alias}",
        cwd=generated_project,
    )

    assert result.returncode == 0, result.stderr
    assert f"feature_{alias}" in result.stdout.lower()
