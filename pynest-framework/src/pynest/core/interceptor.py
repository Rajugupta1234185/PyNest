class Interceptor:

    async def intercept(self, context, next_handler):
        return await next_handler()