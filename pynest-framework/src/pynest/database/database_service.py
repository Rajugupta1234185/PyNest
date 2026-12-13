
import inspect


class DatabaseService:

    def __init__(
        self,
        name,
        client,
        connect=None,
        disconnect=None,
    ):
        self.name = name
        self.client = client

        self._connect = connect
        self._disconnect = disconnect

        self._initialized = False
        self._closed = False

    async def _run_callback(self, callback):
        result = callback(self.client)

        if inspect.isawaitable(result):
            await result

    async def _close_client(self):
        if self._disconnect is not None:
            await self._run_callback(self._disconnect)
            return

        close = getattr(self.client, "aclose", None)

        if not callable(close):
            close = getattr(self.client, "close", None)

        if not callable(close):
            close = getattr(self.client, "disconnect", None)

        if not callable(close):
            close = getattr(self.client, "shutdown", None)

        if callable(close):
            result = close()

            if inspect.isawaitable(result):
                await result

    async def on_init(self):
        if self._initialized:
            return

        if self._closed:
            raise RuntimeError(
                f"Database connection {self.name!r} "
                "has already been closed."
            )

        try:
            if self._connect is not None:
                await self._run_callback(self._connect)

            self._initialized = True

        except BaseException as initialization_error:
            try:
                await self._close_client()
            except BaseException as cleanup_error:
                if hasattr(initialization_error, "add_note"):
                    initialization_error.add_note(
                        "Database cleanup also failed after "
                        f"connection initialization: {cleanup_error!r}"
                    )
            finally:
                self._closed = True

            raise

    async def on_destroy(self):
        if self._closed:
            return

        try:
            await self._close_client()
        finally:
            self._closed = True
            self._initialized = False

    async def close(self):
        await self.on_destroy()

    def __getattr__(self, name):
        return getattr(self.client, name)
