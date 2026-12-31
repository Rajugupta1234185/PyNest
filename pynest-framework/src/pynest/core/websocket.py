
import inspect
import json
import logging
from collections.abc import Mapping
from typing import get_type_hints

from fastapi import WebSocket, WebSocketDisconnect

from pynest.core.exceptions import (
    ModuleDefinitionException,
    WebSocketRateLimitExceeded,
)
from pynest.core.execution_context import ExecutionContext
from pynest.core.exception_filter_consumer import ExceptionFilterConsumer
from pynest.core.guard_consumer import GuardConsumer
from pynest.core.interceptor_consumer import InterceptorConsumer
from pynest.core.pipe import PipeMetadata
from pynest.core.pipe_consumer import PipeConsumer
from pynest.core.resolution_context import ResolutionContext
from pynest.core.websocket_rooms import (
    WebSocketGatewayBase,
    WebSocketManager,
)
from pynest.decorators.parameter_decorators import ParameterDecorator


logger = logging.getLogger("pynest.websocket")


class WebSocketGatewayManager:

    def __init__(self, app, module_registry, websocket_manager=None):
        self.app = app
        self.module_registry = module_registry

        # One room manager per application.
        # All gateways belonging to this application share it.
        self.room_manager = websocket_manager or WebSocketManager()

        self.guard_consumer = GuardConsumer(module_registry)
        self.pipe_consumer = PipeConsumer(module_registry)
        self.interceptor_consumer = InterceptorConsumer(
            module_registry
        )
        self.exception_filter_consumer = ExceptionFilterConsumer(
            module_registry
        )

        self._instances = {}
        self._definitions = []
        self._initialized_gateways = []
        self._initialized = False
        self._application_context = None

        self._discover_gateways()
        self._playground_gateway_metadata = tuple(
            {
                "path": definition["path"],
                "events": tuple(sorted(definition["handlers"])),
            }
            for definition in self._definitions
        )

    # --------------------------------------------------
    # Metadata helpers
    # --------------------------------------------------

    @staticmethod
    def _get_guards(target):
        guards = getattr(target, "__pynest_guards__", ())
        return tuple(guards or ())

    @staticmethod
    def _combine_guards(*targets):
        result = []

        for target in targets:
            result.extend(
                WebSocketGatewayManager._get_guards(target)
            )

        return tuple(result)

    @staticmethod
    def _get_message_guards(gateway_class, handler):
        """
        Return gateway-level per-message guards and handler guards.

        Ordinary gateway guards remain connection-level guards.
        Guards marked with __pynest_websocket_per_message__ execute
        for every incoming message.
        """
        result = []

        for guard in WebSocketGatewayManager._get_guards(
            gateway_class
        ):
            if getattr(
                guard,
                "__pynest_websocket_per_message__",
                False,
            ):
                result.append(guard)

        result.extend(
            WebSocketGatewayManager._get_guards(handler)
        )

        # Preserve order while preventing duplicate execution.
        return tuple(dict.fromkeys(result))

    @staticmethod
    def _get_connection_guards(gateway_class):
        """
        Return gateway guards that should execute during handshake.

        Per-message guards, such as RateLimitGuard, must not consume
        their quota during the initial connection handshake.
        """
        return tuple(
            guard
            for guard in WebSocketGatewayManager._get_guards(
                gateway_class
            )
            if not getattr(
                guard,
                "__pynest_websocket_per_message__",
                False,
            )
        )

    @staticmethod
    def _get_pipes(target):
        pipes = getattr(target, "__pynest_pipes__", ())
        return tuple(pipes or ())

    @staticmethod
    def _combine_pipes(*targets):
        result = []

        for target in targets:
            result.extend(
                WebSocketGatewayManager._get_pipes(target)
            )

        return tuple(result)

    @staticmethod
    def _get_interceptors(target):
        interceptors = getattr(
            target,
            "__pynest_interceptors__",
            (),
        )

        return tuple(interceptors or ())

    @staticmethod
    def _combine_interceptors(*targets):
        result = []

        for target in targets:
            result.extend(
                WebSocketGatewayManager._get_interceptors(target)
            )

        return tuple(result)

    @staticmethod
    def _get_filters(target):
        filters = getattr(
            target,
            "__pynest_filters__",
            (),
        )

        return tuple(filters or ())

    @staticmethod
    def _combine_filters(*targets):
        result = []

        for target in targets:
            if target is not None:
                result.extend(
                    WebSocketGatewayManager._get_filters(target)
                )

        return tuple(result)

    # --------------------------------------------------
    # Gateway discovery
    # --------------------------------------------------

    def _module_entries(self):
        registered = getattr(
            self.module_registry,
            "modules",
            {},
        )

        if isinstance(registered, dict):
            return list(registered.items())

        return [
            (
                module,
                getattr(module, "__pynest_module__", None),
            )
            for module in registered
        ]

    def _discover_gateways(self):
        paths = set()
        discovered = {}

        for module_class, metadata in self._module_entries():
            if metadata is None:
                continue

            registrations = [
                (gateway_class, gateway_class, False)
                for gateway_class in getattr(metadata, "gateways", ())
            ]

            for provider in getattr(metadata, "providers", ()):
                try:
                    provider_definition = self.module_registry._normalize_provider(
                        provider
                    )
                except Exception:
                    continue
                gateway_class = provider_definition["use_class"]
                if (
                    inspect.isclass(gateway_class)
                    and getattr(
                        gateway_class,
                        "__pynest_websocket_gateway__",
                        None,
                    ) is not None
                ):
                    registrations.append(
                        (gateway_class, provider_definition["provide"], True)
                    )

            for gateway_class, token, is_provider in registrations:
                gateway_metadata = getattr(
                    gateway_class,
                    "__pynest_websocket_gateway__",
                    None,
                )

                if gateway_metadata is None:
                    raise ModuleDefinitionException(
                        f"{gateway_class.__name__} is registered as a "
                        "gateway but is missing @WebSocketGateway."
                    )

                previous = discovered.get(gateway_class)
                if previous is not None:
                    if is_provider:
                        previous["provider"] = True
                        previous["token"] = token
                        previous["module"] = module_class
                    continue

                path = gateway_metadata.path

                if path in paths:
                    raise ModuleDefinitionException(
                        f"Duplicate WebSocket gateway path: {path}"
                    )

                paths.add(path)

                handlers = {}

                for _, method in inspect.getmembers(
                    gateway_class,
                    predicate=callable,
                ):
                    event = getattr(
                        method,
                        "__pynest_subscribe_message__",
                        None,
                    )

                    if event is None:
                        continue

                    if event in handlers:
                        raise ModuleDefinitionException(
                            f"Duplicate WebSocket event {event!r} "
                            f"in {gateway_class.__name__}."
                        )

                    self._validate_handler(
                        gateway_class,
                        method,
                        event,
                    )

                    handlers[event] = method.__name__

                definition = {
                    "module": module_class,
                    "class": gateway_class,
                    "token": token,
                    "provider": is_provider,
                    "path": path,
                    "handlers": handlers,
                }
                self._definitions.append(definition)
                discovered[gateway_class] = definition

    @property
    def gateway_paths(self) -> tuple[str, ...]:
        """Registered gateway paths in their discovery order."""
        return tuple(definition["path"] for definition in self._definitions)

    @property
    def playground_metadata(self) -> dict:
        """Return a safe copy of cached gateway paths and event names."""
        return {
            "gateways": [
                {"path": item["path"], "events": list(item["events"])}
                for item in self._playground_gateway_metadata
            ]
        }

    @staticmethod
    def _validate_handler(gateway_class, method, event):
        signature = inspect.signature(method)

        try:
            hints = get_type_hints(method)
        except Exception as exc:
            raise ModuleDefinitionException(
                f"Could not resolve type hints for "
                f"{gateway_class.__name__}.{method.__name__}."
            ) from exc

        for name, parameter in signature.parameters.items():
            if name in {"self", "cls"}:
                continue

            if parameter.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue

            if parameter.kind == inspect.Parameter.POSITIONAL_ONLY:
                raise ModuleDefinitionException(
                    f"Positional-only parameters are not supported in "
                    f"WebSocket handler "
                    f"{gateway_class.__name__}.{method.__name__}."
                )

            default = parameter.default

            if isinstance(default, ParameterDecorator):
                source = default.metadata.source

                if source not in {"websocket", "message_body"}:
                    raise ModuleDefinitionException(
                        f"Unsupported parameter decorator on "
                        f"{gateway_class.__name__}.{method.__name__}: "
                        f"{source!r}."
                    )

                continue

            if default is not inspect.Parameter.empty:
                continue

            dependency = hints.get(
                name,
                parameter.annotation,
            )

            if dependency is inspect.Parameter.empty:
                raise ModuleDefinitionException(
                    f"WebSocket handler parameter "
                    f"{gateway_class.__name__}.{method.__name__}"
                    f"({name}) must use ConnectedSocket() or "
                    "MessageBody(), have a default value, or declare "
                    "a provider dependency type."
                )

    # --------------------------------------------------
    # Route registration
    # --------------------------------------------------

    def register_routes(self):
        for definition in self._definitions:
            self.app.add_api_websocket_route(
                definition["path"],
                self._make_endpoint(definition),
                name=f"{definition['class'].__name__}_websocket",
            )

    # --------------------------------------------------
    # Gateway lifecycle
    # --------------------------------------------------

    async def initialize(self):
        """
        Instantiate and initialize all registered gateways.

        Gateways are instantiated through the module registry and share
        the application-level resolution context.

        If initialization fails, successfully initialized gateways are
        destroyed in reverse order before the original exception is raised.
        """
        if self._initialized:
            return

        if self._application_context is not None:
            raise RuntimeError(
                "WebSocket gateway initialization is already in progress."
            )

        self._application_context = ResolutionContext()
        self._instances = {}
        self._initialized_gateways = []

        try:
            await self.room_manager.initialize()
            for definition in self._definitions:
                gateway_class = definition["class"]
                module_class = definition["module"]

                if definition["provider"]:
                    gateway = await self.module_registry.resolve_async(
                        module_class,
                        definition["token"],
                    )
                else:
                    gateway = await self.module_registry.instantiate_async(
                        module_class,
                        gateway_class,
                        context=self._application_context,
                    )

                    self._application_context.set(gateway_class, gateway)

                self._instances[gateway_class] = gateway

                # Bind the shared application-level room manager
                # before executing the gateway initialization hook.
                if isinstance(gateway, WebSocketGatewayBase):
                    gateway._bind_room_manager(
                        self.room_manager,
                        namespace=definition["path"],
                    )

                # Provider gateways are initialized by the application
                # container after this manager binds its room APIs. Legacy
                # gateways retain the manager-owned lifecycle behavior.
                on_init = (
                    None
                    if definition["provider"]
                    else getattr(gateway, "on_init", None)
                )

                if callable(on_init):
                    result = on_init()

                    if inspect.isawaitable(result):
                        await result

                self._initialized_gateways.append(
                    (gateway_class, gateway, definition["provider"])
                )

            self._initialized = True

        except Exception:
            logger.exception(
                "WebSocket gateway initialization failed."
            )

            try:
                await self.room_manager.shutdown()
            except Exception:
                logger.exception("Error rolling back WebSocket adapter initialization.")

            for gateway_class, gateway, managed_by_container in reversed(
                self._initialized_gateways
            ):
                if managed_by_container:
                    continue
                try:
                    on_destroy = getattr(
                        gateway,
                        "on_destroy",
                        None,
                    )

                    if callable(on_destroy):
                        result = on_destroy()

                        if inspect.isawaitable(result):
                            await result

                except Exception:
                    logger.exception(
                        "Error rolling back WebSocket gateway %s",
                        gateway_class.__name__,
                    )

            self._initialized_gateways.clear()
            self._instances.clear()
            self._initialized = False

            raise

    async def shutdown(self):
        """
        Destroy initialized gateways in reverse order.

        All gateway shutdown hooks are attempted, even if one fails.
        The first shutdown exception is propagated after cleanup.
        """
        first_error = None

        try:
            for gateway_class, gateway, managed_by_container in reversed(
                self._initialized_gateways
            ):
                try:
                    if managed_by_container:
                        continue
                    on_destroy = getattr(
                        gateway,
                        "on_destroy",
                        None,
                    )

                    if callable(on_destroy):
                        result = on_destroy()

                        if inspect.isawaitable(result):
                            await result

                except Exception as exception:
                    logger.exception(
                        "Error shutting down WebSocket gateway %s",
                        gateway_class.__name__,
                    )

                    if first_error is None:
                        first_error = exception

        finally:
            try:
                await self.room_manager.shutdown()
            except Exception as exception:
                logger.exception("Error shutting down WebSocket adapter.")
                if first_error is None:
                    first_error = exception

            self._initialized_gateways.clear()
            self._instances.clear()
            self._initialized = False

            if self._application_context is not None:
                try:
                    await self._application_context.close()

                except Exception as exception:
                    logger.exception(
                        "Error closing WebSocket application context."
                    )

                    if first_error is None:
                        first_error = exception

                finally:
                    self._application_context = None

        if first_error is not None:
            raise first_error

    # --------------------------------------------------
    # WebSocket endpoint
    # --------------------------------------------------

    def _make_endpoint(self, definition):

        async def endpoint(websocket: WebSocket):
            gateway_class = definition["class"]

            gateway = self._instances.get(gateway_class)

            if gateway is None:
                await websocket.close(code=1011)
                return

            connection_context = ResolutionContext()
            connected = False
            room_connected = False

            try:
                # Only ordinary gateway guards execute during handshake.
                # Per-message guards execute inside _receive_messages.
                connection_guards = self._get_connection_guards(
                    gateway_class
                )

                if connection_guards:
                    execution_context = ExecutionContext(
                        controller_class=gateway_class,
                        handler=getattr(
                            gateway,
                            "handle_connection",
                            None,
                        ),
                        websocket=websocket,
                        gateway=gateway,
                    )

                    allowed = await self.guard_consumer.can_activate(
                        definition["module"],
                        connection_guards,
                        execution_context,
                        resolution_context=connection_context,
                    )

                    if not allowed:
                        await websocket.close(code=1008)
                        return

                await websocket.accept()
                connected = True

                # Register this client with the application-level
                # room manager immediately after accepting it.
                await self.room_manager.register_connection(
                    websocket,
                    user_id=self._authenticated_user_id(websocket),
                    gateway=gateway_class,
                    namespace=definition["path"],
                )
                room_connected = True

                try:
                    await self._call_lifecycle(
                        gateway,
                        "handle_connection",
                        websocket,
                    )

                except Exception as exception:
                    logger.exception(
                        "WebSocket connection lifecycle hook failed "
                        "for %s",
                        gateway_class.__name__,
                    )

                    handled = await self._handle_lifecycle_exception(
                        definition=definition,
                        hook_name="handle_connection",
                        exception=exception,
                        websocket=websocket,
                        connection_context=connection_context,
                        send_response=True,
                    )

                    if not handled:
                        await websocket.close(code=1011)
                        return

                await self._receive_messages(
                    websocket=websocket,
                    gateway=gateway,
                    definition=definition,
                    connection_context=connection_context,
                )

            except WebSocketDisconnect:
                pass

            except Exception:
                logger.exception(
                    "WebSocket connection failed for gateway %s",
                    gateway_class.__name__,
                )

                try:
                    await websocket.close(code=1011)
                except Exception:
                    pass

            finally:
                if connected:
                    try:
                        await self._call_lifecycle(
                            gateway,
                            "handle_disconnect",
                            websocket,
                        )

                    except Exception as exception:
                        logger.exception(
                            "WebSocket disconnect hook failed for %s",
                            gateway_class.__name__,
                        )

                        await self._handle_lifecycle_exception(
                            definition=definition,
                            hook_name="handle_disconnect",
                            exception=exception,
                            websocket=websocket,
                            connection_context=connection_context,
                            send_response=False,
                        )

                # Always remove the client from all rooms, even if
                # its gateway disconnect hook fails.
                if room_connected:
                    try:
                        await self.room_manager.disconnect(websocket)

                    except Exception:
                        logger.exception(
                            "Failed to clean up WebSocket room "
                            "memberships for gateway %s",
                            gateway_class.__name__,
                        )

                await connection_context.close()

        return endpoint

    @staticmethod
    def _authenticated_user_id(websocket):
        """Read only an identity attached by server-side authentication."""
        user = getattr(websocket, "scope", {}).get("user")
        if user is None:
            user = getattr(websocket, "state", None)
            user = getattr(user, "user", None)
        if not bool(getattr(user, "is_authenticated", False)):
            return None
        user_id = getattr(user, "id", None)
        if user_id is None:
            user_id = getattr(user, "sub", None)
        if user_id is None:
            return None
        return str(user_id)

    # --------------------------------------------------
    # Incoming messages
    # --------------------------------------------------

    async def _receive_messages(
        self,
        websocket,
        gateway,
        definition,
        connection_context,
    ):
        while True:
            raw_message = await websocket.receive_text()

            try:
                message = json.loads(raw_message)

            except (TypeError, ValueError):
                await self._send_error(
                    websocket,
                    "Invalid JSON message.",
                )
                continue

            if not isinstance(message, Mapping):
                await self._send_error(
                    websocket,
                    "Message must be a JSON object.",
                )
                continue

            event = message.get("event")

            if not isinstance(event, str) or not event.strip():
                await self._send_error(
                    websocket,
                    "Message must contain a non-empty string event.",
                )
                continue

            method_name = definition["handlers"].get(event)

            if method_name is None:
                await self._send_error(
                    websocket,
                    f"Unsupported event: {event}.",
                )
                continue

            handler = getattr(gateway, method_name)

            handler_definition = getattr(
                definition["class"],
                method_name,
            )

            data = message.get("data")

            execution_context = ExecutionContext(
                controller_class=definition["class"],
                handler=handler_definition,
                websocket=websocket,
                gateway=gateway,
                data=data,
                event=event,
            )

            try:
                # Gateway-level per-message guards and handler-level
                # guards are both executed here.
                handler_guards = self._get_message_guards(
                    definition["class"],
                    handler_definition,
                )

                if handler_guards:
                    allowed = await self.guard_consumer.can_activate(
                        definition["module"],
                        handler_guards,
                        execution_context,
                        resolution_context=connection_context,
                    )

                    if not allowed:
                        await self._send_error(
                            websocket,
                            "Forbidden.",
                        )
                        continue

                interceptors = self._combine_interceptors(
                    definition["class"],
                    handler_definition,
                )

                async def execute_handler():
                    transformed_data = await self._transform_message_data(
                        data=data,
                        gateway_class=definition["class"],
                        handler=handler_definition,
                        module_class=definition["module"],
                        connection_context=connection_context,
                    )

                    return await self._invoke_handler(
                        handler=handler,
                        websocket=websocket,
                        data=transformed_data,
                        module_class=definition["module"],
                        connection_context=connection_context,
                    )

                if interceptors:
                    result = await self.interceptor_consumer.execute(
                        module_class=definition["module"],
                        interceptors=interceptors,
                        context=execution_context,
                        resolution_context=connection_context,
                        handler=execute_handler,
                    )
                else:
                    result = await execute_handler()

            except WebSocketRateLimitExceeded as exception:
                await websocket.send_json(
                    {
                        "event": "error",
                        "data": {
                            "code": exception.code,
                            "message": str(exception),
                            "limit": exception.limit,
                            "remaining": exception.remaining,
                            "retry_after": exception.retry_after,
                        },
                    }
                )
                continue

            except Exception as exception:
                logger.exception(
                    "WebSocket handler failed for event %s",
                    event,
                )

                await self._handle_handler_exception(
                    definition=definition,
                    handler_definition=handler_definition,
                    exception=exception,
                    execution_context=execution_context,
                    connection_context=connection_context,
                    websocket=websocket,
                )

                continue

            if result is not None:
                if (
                    isinstance(result, Mapping)
                    and isinstance(result.get("event"), str)
                ):
                    await websocket.send_json(dict(result))

                else:
                    await websocket.send_json(
                        {
                            "event": event,
                            "data": result,
                        }
                    )

    # --------------------------------------------------
    # Handler exception filters
    # --------------------------------------------------

    async def _handle_handler_exception(
        self,
        definition,
        handler_definition,
        exception,
        execution_context,
        connection_context,
        websocket,
    ):
        filters = self._combine_filters(
            handler_definition,
            definition["class"],
        )

        global_filters = tuple(
            getattr(
                self.app.state,
                "global_exception_filters",
                (),
            ) or ()
        )

        filters = (*filters, *global_filters)

        try:
            result = await self.exception_filter_consumer.handle(
                module_class=definition["module"],
                filters=filters,
                exception=exception,
                context=execution_context,
                resolution_context=connection_context,
            )

            if result is None:
                await self._send_error(
                    websocket,
                    "An error occurred while handling the event.",
                )
                return

            if not isinstance(result, Mapping):
                raise TypeError(
                    "WebSocket exception filters must return "
                    "a mapping or None."
                )

            if isinstance(result.get("event"), str):
                response = dict(result)
            else:
                response = {
                    "event": "error",
                    "data": dict(result),
                }

            await websocket.send_json(response)

        except Exception:
            logger.exception(
                "An exception occurred while executing a "
                "WebSocket exception filter."
            )

            await self._send_error(
                websocket,
                "An error occurred while handling the event.",
            )

    # --------------------------------------------------
    # Lifecycle exception filters
    # --------------------------------------------------

    async def _handle_lifecycle_exception(
        self,
        definition,
        hook_name,
        exception,
        websocket,
        connection_context,
        send_response=True,
    ):
        gateway_class = definition["class"]

        handler_definition = getattr(
            gateway_class,
            hook_name,
            None,
        )

        execution_context = ExecutionContext(
            controller_class=gateway_class,
            handler=handler_definition,
            websocket=websocket,
            gateway=self._instances.get(gateway_class),
        )

        filters = self._combine_filters(
            handler_definition,
            gateway_class,
        )

        global_filters = tuple(
            getattr(
                self.app.state,
                "global_exception_filters",
                (),
            ) or ()
        )

        filters = (*filters, *global_filters)

        try:
            result = await self.exception_filter_consumer.handle(
                module_class=definition["module"],
                filters=filters,
                exception=exception,
                context=execution_context,
                resolution_context=connection_context,
            )

            if result is None:
                return False

            if not isinstance(result, Mapping):
                raise TypeError(
                    "WebSocket lifecycle exception filters must "
                    "return a mapping or None."
                )

            if not send_response:
                return True

            if isinstance(result.get("event"), str):
                response = dict(result)
            else:
                response = {
                    "event": "error",
                    "data": dict(result),
                }

            await websocket.send_json(response)

            return True

        except Exception:
            logger.exception(
                "Exception filter failed while handling WebSocket "
                "lifecycle exception in %s.%s",
                gateway_class.__name__,
                hook_name,
            )

            return False

    # --------------------------------------------------
    # WebSocket message pipes
    # --------------------------------------------------

    async def _transform_message_data(
        self,
        data,
        gateway_class,
        handler,
        module_class,
        connection_context,
    ):
        pipes = self._combine_pipes(
            gateway_class,
            handler,
        )

        if not pipes:
            return data

        signature = inspect.signature(handler)

        try:
            hints = get_type_hints(handler)

        except Exception as exc:
            raise ModuleDefinitionException(
                f"Could not resolve type hints for "
                f"{handler.__qualname__}."
            ) from exc

        body_parameters = []

        for name, parameter in signature.parameters.items():
            if name in {"self", "cls"}:
                continue

            default = parameter.default

            if not isinstance(default, ParameterDecorator):
                continue

            if default.metadata.source != "message_body":
                continue

            body_parameters.append(
                (name, parameter)
            )

        if not body_parameters:
            return data

        if len(body_parameters) > 1:
            raise ModuleDefinitionException(
                f"WebSocket handler {handler.__qualname__} "
                "cannot declare more than one MessageBody parameter."
            )

        name, parameter = body_parameters[0]

        metadata = PipeMetadata(
            parameter_name=name,
            annotation=hints.get(
                name,
                parameter.annotation,
            ),
            kind=parameter.kind,
            controller=gateway_class,
            handler=handler,
        )

        return await self.pipe_consumer.execute(
            module_class=module_class,
            pipes=pipes,
            value=data,
            metadata=metadata,
            resolution_context=connection_context,
        )

    # --------------------------------------------------
    # Handler parameter resolution
    # --------------------------------------------------

    async def _invoke_handler(
        self,
        handler,
        websocket,
        data,
        module_class,
        connection_context,
    ):
        signature = inspect.signature(handler)

        try:
            hints = get_type_hints(handler)

        except Exception as exc:
            raise ModuleDefinitionException(
                f"Could not resolve handler type hints for "
                f"{handler.__qualname__}."
            ) from exc

        kwargs = {}

        for name, parameter in signature.parameters.items():

            if parameter.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue

            default = parameter.default

            if isinstance(default, ParameterDecorator):
                source = default.metadata.source

                if source == "websocket":
                    kwargs[name] = websocket

                elif source == "message_body":
                    kwargs[name] = data

                else:
                    raise ModuleDefinitionException(
                        f"Unsupported WebSocket parameter source: "
                        f"{source!r}."
                    )

                continue

            if default is not inspect.Parameter.empty:
                continue

            dependency = hints.get(
                name,
                parameter.annotation,
            )

            if dependency is inspect.Parameter.empty:
                raise ModuleDefinitionException(
                    f"Missing dependency annotation for "
                    f"{handler.__qualname__}.{name}."
                )

            kwargs[name] = await self.module_registry.resolve_async(
                module_class,
                dependency,
                context=connection_context,
            )

        result = handler(**kwargs)

        if inspect.isawaitable(result):
            return await result

        return result

    # --------------------------------------------------
    # Lifecycle helpers
    # --------------------------------------------------

    @staticmethod
    async def _call_lifecycle(
        gateway,
        hook_name,
        websocket,
    ):
        hook = getattr(
            gateway,
            hook_name,
            None,
        )

        if not callable(hook):
            return

        result = hook(websocket)

        if inspect.isawaitable(result):
            await result

    # --------------------------------------------------
    # Error responses
    # --------------------------------------------------

    @staticmethod
    async def _send_error(
        websocket,
        message,
    ):
        await websocket.send_json(
            {
                "event": "error",
                "data": {
                    "message": message,
                },
            }
        )
