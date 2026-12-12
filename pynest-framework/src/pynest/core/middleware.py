class Middleware:

    async def use(self, request, call_next):
        return await call_next(request)