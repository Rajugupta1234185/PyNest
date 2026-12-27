from pynest import ModuleRegistry, Container
from app_module import AppModule


# The hosting application can pass AppModule to its normal PyNest app factory.
# This entry point shows the complete dependency graph being registered.
if __name__ == "__main__":
    registry = ModuleRegistry(Container())
    registry.register(AppModule)
