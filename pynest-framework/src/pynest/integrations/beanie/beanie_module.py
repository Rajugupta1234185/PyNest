from dataclasses import replace
from typing import Any

from pynest.decorators.module import (
    DynamicModule,
    Module,
    Provider,
)

from pynest.integrations.beanie.beanie_options import BeanieOptions
from pynest.integrations.beanie.beanie_service import BeanieService
from pynest.integrations.beanie.beanie_tokens import (
    get_beanie_service_token,
)

from pynest.integrations.mongodb.mongodb_tokens import (
    get_mongodb_database_token,
)


def _validate_options(options: BeanieOptions):
    if (
        not isinstance(options.connection_name, str)
        or not options.connection_name.strip()
    ):
        raise ValueError("MongoDB connection name must be non-empty.")

    if (
        not isinstance(options.database, str)
        or not options.database.strip()
    ):
        raise ValueError("Beanie database name must be non-empty.")

    if not isinstance(options.document_models, tuple):
        raise TypeError("document_models must be a tuple.")

    if not options.document_models:
        raise ValueError("At least one Beanie document model is required.")

    for model in options.document_models:
        if isinstance(model, str):
            if not model.strip():
                raise ValueError(
                    "Document model import paths must be non-empty."
                )
        elif not isinstance(model, type):
            raise TypeError(
                "Each document model must be a class or import-path string."
            )

    if len(set(options.document_models)) != len(options.document_models):
        raise ValueError("Document models must be unique.")


def _build_dynamic_module(options: BeanieOptions, imports=()):
    _validate_options(options)

    database_token = get_mongodb_database_token(
        options.connection_name,
        options.database,
    )

    service_token = get_beanie_service_token(
        options.connection_name,
        options.database,
    )

    def create_beanie_service(database):
        return BeanieService(
            database=database,
            document_models=options.document_models,
            connection_name=options.connection_name,
        )

    service_provider = Provider(
        provide=service_token,
        use_factory=create_beanie_service,
        inject=(database_token,),
    )

    return DynamicModule(
        module=BeanieModule,
        imports=tuple(imports),
        providers=(service_provider,),
        exports=(service_token,),
    )


@Module()
class BeanieModule:

    @classmethod
    def for_root(
        cls,
        *,
        database: str,
        document_models: tuple | list,
        connection_name: str = "default",
        imports: tuple = (),
    ):
        options = BeanieOptions(
            database=database,
            document_models=tuple(document_models),
            connection_name=connection_name,
        )

        return _build_dynamic_module(
            options,
            imports=imports,
        )