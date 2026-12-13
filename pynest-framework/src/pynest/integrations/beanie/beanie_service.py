import inspect


def _load_init_beanie():
    try:
        from beanie import init_beanie
        return init_beanie

    except ImportError as exc:
        raise ImportError(
            "The Beanie integration requires Beanie 2.0 or newer. "
            'Install it with: pip install "pynest-framework[beanie]"'
        ) from exc


class BeanieService:

    def __init__(
        self,
        *,
        database,
        document_models,
        connection_name="default",
        init_function=None,
    ):
        self.database = database
        self.document_models = tuple(document_models)
        self.connection_name = connection_name

        # Injectable internally for testing; normal users use Beanie.
        self._init_function = init_function

        self._initialized = False
        self._closed = False

    async def on_init(self):
        if self._initialized:
            return

        if self._closed:
            raise RuntimeError(
                "A closed Beanie service cannot be initialized again."
            )

        init_beanie = self._init_function or _load_init_beanie()

        result = init_beanie(
            database=self.database,
            document_models=list(self.document_models),
        )

        if inspect.isawaitable(result):
            await result

        self._initialized = True

    async def on_destroy(self):
        # Beanie does not own the MongoDB client.
        # MongoDBModule / DatabaseService owns its lifecycle.
        self._closed = True
        self._initialized = False