
class HttpArgumentsHost:

    def __init__(self, request=None, response=None):
        self._request = request
        self._response = response

    def get_request(self):
        return self._request

    def get_response(self):
        return self._response


class WebSocketArgumentsHost:

    def __init__(
        self,
        client=None,
        gateway=None,
        data=None,
        event=None,
    ):
        self._client = client
        self._gateway = gateway
        self._data = data
        self._event = event

    def get_client(self):
        return self._client

    def get_gateway(self):
        return self._gateway

    def get_data(self):
        return self._data

    def get_event(self):
        return self._event


class ExecutionContext:

    def __init__(
        self,
        controller_class: type,
        handler,
        request=None,
        response=None,
        websocket=None,
        gateway=None,
        data=None,
        event=None,
    ):
        self._controller_class = controller_class
        self._handler = handler

        self._http_arguments_host = HttpArgumentsHost(
            request=request,
            response=response,
        )

        self._websocket_arguments_host = WebSocketArgumentsHost(
            client=websocket,
            gateway=gateway,
            data=data,
            event=event,
        )

    def get_class(self):
        return self._controller_class

    def get_handler(self):
        return self._handler

    def switch_to_http(self):
        return self._http_arguments_host

    def switch_to_websocket(self):
        return self._websocket_arguments_host

    def get_metadata(self, key: str, default=None):
        handler_metadata = getattr(
            self._handler,
            "__pynest_metadata__",
            {},
        ) or {}

        if key in handler_metadata:
            return handler_metadata[key]

        controller_metadata = getattr(
            self._controller_class,
            "__pynest_metadata__",
            {},
        ) or {}

        return controller_metadata.get(key, default)
