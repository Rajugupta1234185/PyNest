import pynest
import os
import subprocess
import sys
from pathlib import Path


def test_every_declared_root_export_is_importable():
    assert len(pynest.__all__) == len(set(pynest.__all__))
    for name in pynest.__all__:
        assert hasattr(pynest, name), name


def test_public_api_supports_star_import():
    namespace = {}
    exec("from pynest import *", namespace)
    assert set(pynest.__all__).issubset(namespace)


def test_common_imports_remain_available():
    from pynest import Injectable, Controller, Get, Module
    from pynest import Container, ModuleRegistry, Pipe, PipeMetadata
    from pynest import create_fastapi_app
    from pynest import WebSocketGateway, SubscribeMessage
    from pynest import SchedulerModule, EventEmitterModule, HealthModule
    from pynest import DatabaseModule, CacheModule, RateLimitModule
    from pynest import main, create_controller, create_module, create_project
    from pynest import create_resource, create_service

    assert all((Injectable, Controller, Get, Module))
    assert all((Container, ModuleRegistry, Pipe, PipeMetadata))
    assert all((create_fastapi_app, WebSocketGateway, SubscribeMessage))
    assert all((SchedulerModule, EventEmitterModule, HealthModule))
    assert all((DatabaseModule, CacheModule, RateLimitModule))
    assert all((main, create_controller, create_module, create_project))
    assert all((create_resource, create_service))


def test_root_import_does_not_require_optional_integrations():
    source_dir = Path(__file__).resolve().parents[1] / "src"
    env = os.environ.copy()
    existing_path = env.get("PYTHONPATH")
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(source_dir), existing_path) if part
    )
    script = """
import importlib.abc
import sys

blocked = {"redis", "sqlalchemy", "asyncpg", "pymongo", "beanie", "croniter"}
class BlockOptionalDependencies(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".", 1)[0] in blocked:
            raise ModuleNotFoundError(f"blocked optional dependency: {fullname}")

sys.meta_path.insert(0, BlockOptionalDependencies())
import pynest
from pynest import DatabaseModule, CacheModule, RateLimitModule, SchedulerModule
assert all((pynest, DatabaseModule, CacheModule, RateLimitModule, SchedulerModule))
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
