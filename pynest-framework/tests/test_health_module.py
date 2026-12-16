
from pynest.decorators.module import ModuleMetadata, Provider

from pynest.health import HealthModule, HealthService


def test_health_module_is_a_pynest_module():
    metadata = getattr(HealthModule, "__pynest_module__", None)

    assert metadata is not None
    assert isinstance(metadata, ModuleMetadata)


def test_health_module_registers_health_service():
    metadata = HealthModule.__pynest_module__

    provider = next(
        (
            item
            for item in metadata.providers
            if isinstance(item, Provider)
            and item.provide is HealthService
        ),
        None,
    )

    assert provider is not None
    assert provider.use_factory is not None
    assert provider.inject == ()


def test_health_module_exports_health_service():
    metadata = HealthModule.__pynest_module__

    assert HealthService in metadata.exports
