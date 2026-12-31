
import inspect
from contextlib import asynccontextmanager
from collections.abc import AsyncIterable, AsyncIterator, Iterable
from fnmatch import fnmatchcase
from typing import get_type_hints

from pynest.events import (
    EventDiscovery,
    EventEmitter,
    EventEmitterModule,
)

from pynest.decorators.api import get_api_documentation

from fastapi import (
    FastAPI,
    Request,
    HTTPException,
    Path as FastAPIPath,
    Query as FastAPIQuery,
    Body as FastAPIBody,
    Header as FastAPIHeader,
    File as FastAPIFile,
    UploadFile,
)

from fastapi.responses import (
    JSONResponse,
    Response,
    RedirectResponse,
    StreamingResponse,
)

from fastapi.encoders import jsonable_encoder
from starlette.concurrency import iterate_in_threadpool, run_in_threadpool

from pydantic import TypeAdapter

from pynest.core.container import Container
from pynest.core.module_registry import ModuleRegistry
from pynest.core.controller_factory import ControllerFactory
from pynest.core.route_explorer import RouteExplorer
from pynest.core.route_validator import RouteValidator
from pynest.core.resolution_context import ResolutionContext
from pynest.core.guard_consumer import GuardConsumer
from pynest.core.guards import CanActivate
from pynest.core.execution_context import ExecutionContext
from pynest.core.exception_filter import ExceptionFilter
from pynest.core.exception_filter_consumer import ExceptionFilterConsumer
from pynest.core.interceptor import Interceptor
from pynest.core.interceptor_consumer import InterceptorConsumer
from pynest.core.pipe import Pipe, PipeMetadata
from pynest.core.pipe_consumer import PipeConsumer
from pynest.core.middleware import Middleware
from pynest.core.middleware_consumer import MiddlewareConsumer
from pynest.core.middleware_config import MiddlewareConfiguration
from pynest.core.parameter_resolver import ParameterResolver
from pynest.core.exceptions import ModuleDefinitionException
from pynest.core.sse import encode_sse_stream
from pynest.core.websocket import WebSocketGatewayManager
from pynest.core.websocket_rooms import WebSocketManager
from pynest.websocket_playground.module import WebSocketPlaygroundOptions
from pynest.websocket_playground.routes import register_websocket_playground

from pynest.integrations.file_validation import (
    validate_uploaded_parameter,
)

from pynest.scheduler import (
    SchedulerDiscovery,
    SchedulerModule,
    SchedulerService,
)

from pynest.health import (
    HealthModule,
    HealthService,
)


def _get_websocket_playground_options(module_registry):
    configured_modules = []

    for module_class in module_registry.modules:
        metadata = module_registry._get_metadata(module_class)
        if any(
            module_registry._normalize_provider(provider)["provide"]
            is WebSocketPlaygroundOptions
            for provider in metadata.providers
        ):
            configured_modules.append(module_class)

    if len(configured_modules) > 1:
        raise ModuleDefinitionException(
            "WebSocketModule.for_root() can be configured only once."
        )

    if not configured_modules:
        return None

    module_class = configured_modules[0]
    return (
        module_class,
        module_registry.resolve(module_class, WebSocketPlaygroundOptions),
    )


def create_fastapi_app(
    container: Container,
    modules: list[type] | None = None,
    exception_filters: list[type] | None = None,
    interceptors: list[type] | None = None,
    pipes: list[type] | None = None,
    middlewares: list[type] | None = None,
    global_guards: list[type] | tuple[type, ...] | None = None,
    _sync_controller_threadpool: bool = False,
    **fastapi_options,
) -> FastAPI:

    # -----------------------------------------
    # 1. Initialize framework components
    # -----------------------------------------

    module_registry = ModuleRegistry(container)
    controller_factory = ControllerFactory(module_registry)
    route_explorer = RouteExplorer()
    route_validator = RouteValidator()
    guard_consumer = GuardConsumer(module_registry)

    exception_filter_consumer = ExceptionFilterConsumer(
        module_registry
    )

    interceptor_consumer = InterceptorConsumer(
        module_registry
    )

    pipe_consumer = PipeConsumer(module_registry)

    middleware_consumer = MiddlewareConsumer(
        module_registry
    )

    parameter_resolver = ParameterResolver()

    global_guards = tuple(global_guards or ())
    global_exception_filters = tuple(exception_filters or ())
    global_interceptors = tuple(interceptors or ())
    global_pipes = tuple(pipes or ())
    global_middlewares = tuple(middlewares or ())

    # The manager is created after the FastAPI application.
    # The lifespan reads it from this holder.
    websocket_manager_holder = {
        "manager": None,
    }

    # -----------------------------------------
    # 2. Validation helpers
    # -----------------------------------------

    def validate_classes(classes, base_class, label):

        for implementation in classes:

            if not inspect.isclass(implementation):
                raise ModuleDefinitionException(
                    f"{label} must be a class."
                )

            if not issubclass(implementation, base_class):
                raise ModuleDefinitionException(
                    f"{implementation.__name__} must implement "
                    f"{label}."
                )

    # -----------------------------------------
    # 3. Validate global guards
    # -----------------------------------------

    validate_classes(
        global_guards,
        CanActivate,
        "Guard",
    )

    # -----------------------------------------
    # 4. Validate global exception filters
    # -----------------------------------------

    for filter_class in global_exception_filters:

        if not inspect.isclass(filter_class):
            raise ModuleDefinitionException(
                "Exception filter must be a class."
            )

        if not issubclass(filter_class, ExceptionFilter):
            raise ModuleDefinitionException(
                f"{filter_class.__name__} must implement ExceptionFilter."
            )

        caught_exceptions = getattr(
            filter_class,
            "__pynest_catch_exceptions__",
            (),
        )

        if not isinstance(caught_exceptions, tuple) or not all(
            inspect.isclass(exc) and issubclass(exc, Exception)
            for exc in caught_exceptions
        ):
            raise ModuleDefinitionException(
                f"{filter_class.__name__} has invalid exception types."
            )

    # -----------------------------------------
    # 5. Validate global interceptors, pipes,
    #    and middleware
    # -----------------------------------------

    validate_classes(
        global_interceptors,
        Interceptor,
        "Interceptor",
    )

    validate_classes(
        global_pipes,
        Pipe,
        "Pipe",
    )

    validate_classes(
        global_middlewares,
        Middleware,
        "Middleware",
    )

    # -----------------------------------------
    # 6. Register modules
    # -----------------------------------------

    if modules:
        for module_class in modules:
            module_registry.register(module_class)

    registered_modules = module_registry.modules

    websocket_manager_modules = []
    for module_class in registered_modules:
        metadata = module_registry._get_metadata(module_class)
        if any(
            module_registry._provider_token(provider) is WebSocketManager
            for provider in metadata.providers
        ):
            websocket_manager_modules.append(module_class)

    if len(websocket_manager_modules) > 1:
        raise ModuleDefinitionException(
            "WebSocketManager must have one application-level provider."
        )

    shared_websocket_manager = (
        module_registry.resolve(
            websocket_manager_modules[0],
            WebSocketManager,
        )
        if websocket_manager_modules
        else None
    )
    websocket_playground_configuration = _get_websocket_playground_options(
        module_registry
    )

    # -----------------------------------------
    # 6.1 Detect SchedulerModule
    # -----------------------------------------

    scheduler_modules = [
        module_class
        for module_class in registered_modules
        if inspect.isclass(module_class)
        and issubclass(module_class, SchedulerModule)
    ]

    if len(scheduler_modules) > 1:
        raise ModuleDefinitionException(
            "Only one SchedulerModule can be registered "
            "in an application."
        )

    scheduler_module_class = (
        scheduler_modules[0]
        if scheduler_modules
        else None
    )

        # -----------------------------------------
    # 6.2 Detect EventEmitterModule
    # -----------------------------------------

    event_modules = [
        module_class
        for module_class in registered_modules
        if inspect.isclass(module_class)
        and issubclass(module_class, EventEmitterModule)
    ]

    if len(event_modules) > 1:
        raise ModuleDefinitionException(
            "Only one EventEmitterModule can be registered "
            "in an application."
        )

    event_module_class = (
        event_modules[0]
        if event_modules
        else None
    )

    # -----------------------------------------
    # 6.3 Detect HealthModule
    # -----------------------------------------

    health_modules = [
        module_class
        for module_class in registered_modules
        if inspect.isclass(module_class)
        and issubclass(module_class, HealthModule)
    ]

    if len(health_modules) > 1:
        raise ModuleDefinitionException(
            "Only one HealthModule can be registered "
            "in an application."
        )

    health_module_class = (
        health_modules[0]
        if health_modules
        else None
    )

    # -----------------------------------------
    # 7. Discover module middleware
    # -----------------------------------------

    module_middleware_configurations = (
        module_registry.configure_middlewares()
    )

    for configuration in module_middleware_configurations:

        if not isinstance(
            configuration,
            MiddlewareConfiguration,
        ):
            raise ModuleDefinitionException(
                "Invalid middleware configuration."
            )

        validate_classes(
            configuration.middlewares,
            Middleware,
            "Middleware",
        )

   
    # -----------------------------------------
    # 8. Application lifecycle
    # -----------------------------------------

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:

        websocket_manager = websocket_manager_holder["manager"]

        scheduler_service = None
        scheduler_discovery = None

        event_emitter = None
        event_discovery = None

        health_service = None

        try:
            # -----------------------------------------
            # 8.1 Initialize application providers
            # -----------------------------------------

            await container.initialize()

            if (
                websocket_manager is not None
                and websocket_playground_configuration is not None
            ):
                from pynest.core.websocket_adapter import WebSocketAdapter

                adapter_module, _ = websocket_playground_configuration
                adapter = await module_registry.resolve_async(
                    adapter_module,
                    WebSocketAdapter,
                )
                websocket_manager.room_manager.set_adapter(adapter)

            # -----------------------------------------
            # 8.2 Initialize WebSocket gateways
            # -----------------------------------------

            if websocket_manager is not None:
                await websocket_manager.initialize()

            # Providers created during gateway construction
            # must also receive their lifecycle initialization.
            await container.initialize()

            # -----------------------------------------
            # 8.3 Initialize Event Emitter
            # -----------------------------------------

            if event_module_class is not None:

                event_emitter = await module_registry.resolve_async(
                    event_module_class,
                    EventEmitter,
                )

                event_discovery = EventDiscovery(
                    module_registry=module_registry,
                    event_emitter=event_emitter,
                )

                app.state.event_emitter = event_emitter
                app.state.event_discovery = event_discovery

                # Discover decorated event handlers.
                await event_discovery.discover()

                # Initialize providers instantiated during discovery.
                await container.initialize()

            # -----------------------------------------
            # 8.4 Initialize scheduler
            # -----------------------------------------

            if scheduler_module_class is not None:

                scheduler_service = (
                    await module_registry.resolve_async(
                        scheduler_module_class,
                        SchedulerService,
                    )
                )

                app.state.scheduler_service = scheduler_service

                scheduler_discovery = SchedulerDiscovery(
                    module_registry=module_registry,
                    scheduler_registry=scheduler_service.registry,
                )

                app.state.scheduler_discovery = scheduler_discovery

                await scheduler_discovery.discover()

                # Initialize providers instantiated during discovery.
                await container.initialize()

                await scheduler_service.start()

            # -----------------------------------------
            # 8.5 Initialize Health Checks
            # -----------------------------------------

            if health_module_class is not None:

                health_service = await module_registry.resolve_async(
                    health_module_class,
                    HealthService,
                )

                app.state.health_service = health_service

                # Initialize providers created during resolution.
                await container.initialize()

            yield

        finally:
            # -----------------------------------------
            # 8.5 Stop scheduler
            # -----------------------------------------

            try:
                if scheduler_service is not None:
                    await scheduler_service.stop()

            finally:
                # -----------------------------------------
                # 8.6 Unregister event listeners
                # -----------------------------------------

                try:
                    if event_discovery is not None:
                        await event_discovery.close()

                finally:
                    # -----------------------------------------
                    # 8.7 Shut down WebSocket gateways
                    # -----------------------------------------

                    try:
                        if websocket_manager is not None:
                            await websocket_manager.shutdown()

                    finally:
                        # -----------------------------------------
                        # 8.8 Shut down application container
                        # -----------------------------------------

                        await container.shutdown()


    app = FastAPI(
        lifespan=lifespan,
        **fastapi_options,
    )

    # -----------------------------------------
    # 9. WebSocket gateway registration
    # -----------------------------------------

    websocket_manager = WebSocketGatewayManager(
        app=app,
        module_registry=module_registry,
        websocket_manager=shared_websocket_manager,
    )

    websocket_manager.register_routes()

    playground_options = (
        websocket_playground_configuration[1]
        if websocket_playground_configuration is not None
        else None
    )
    if playground_options is not None and playground_options.enabled:
        register_websocket_playground(
            app,
            gateway_manager=websocket_manager,
            path=playground_options.path,
        )

    websocket_manager_holder["manager"] = websocket_manager

    # -----------------------------------------
    # 10. Expose framework components
    # -----------------------------------------

    app.state.container = container
    app.state.module_registry = module_registry
    app.state.controller_factory = controller_factory
    app.state.route_explorer = route_explorer
    app.state.guard_consumer = guard_consumer
    app.state.exception_filter_consumer = exception_filter_consumer
    app.state.interceptor_consumer = interceptor_consumer
    app.state.pipe_consumer = pipe_consumer
    app.state.middleware_consumer = middleware_consumer
    app.state.parameter_resolver = parameter_resolver

    app.state.websocket_gateway_manager = websocket_manager
    app.state.websocket_playground_options = playground_options

    # Scheduler is optional and is populated during lifespan startup.
    app.state.scheduler_service = None
    app.state.scheduler_discovery = None

    app.state.event_emitter = None
    app.state.event_discovery = None

    # Health checks are optional and populated during startup.
    app.state.health_service = None

    app.state.global_guards = global_guards
    app.state.global_exception_filters = global_exception_filters
    app.state.global_interceptors = global_interceptors
    app.state.global_pipes = global_pipes
    app.state.global_middlewares = global_middlewares

    app.state.middleware_configurations = (
        module_middleware_configurations
    )

    # -----------------------------------------
    # 11. Discover HTTP routes
    # -----------------------------------------

    all_routes = []

    for module_class in registered_modules:

        module_metadata = getattr(
            module_class,
            "__pynest_module__",
        )

        for controller_class in module_metadata.controllers:

            routes = route_explorer.explore(
                controller_class
            )

            for route in routes:
                all_routes.append(
                    (route, module_class)
                )

    # -----------------------------------------
    # 12. Validate HTTP routes
    # -----------------------------------------

    route_validator.validate([
        route
        for route, module_class in all_routes
    ])

    # -----------------------------------------
    # 12.1 Register Health Check Endpoint
    # -----------------------------------------

    if health_module_class is not None:

        if any(
            route.path == "/health"
            and route.method.upper() == "GET"
            for route, module_class in all_routes
        ):
            raise ModuleDefinitionException(
                "GET /health is reserved when HealthModule is registered."
            )

        async def health_endpoint(request: Request):

            health_service = request.app.state.health_service

            if health_service is None:
                raise HTTPException(
                    status_code=503,
                    detail="Health service is not initialized.",
                )

            report = await health_service.check()

            return JSONResponse(
                status_code=200 if report.is_healthy else 503,
                content=jsonable_encoder(report.to_dict()),
            )

        app.add_api_route(
            path="/health",
            endpoint=health_endpoint,
            methods=["GET"],
            name="pynest_health_check",
            summary="Application health check",
            description=(
                "Returns the health status of registered "
                "application health indicators."
            ),
            tags=["Health"],
        )

    # -----------------------------------------
    # 13. Middleware route matching
    # -----------------------------------------

    def get_module_middlewares(route):

        matched = []

        for configuration in module_middleware_configurations:

            for pattern in configuration.routes:

                if not isinstance(pattern, str):
                    raise ModuleDefinitionException(
                        "Middleware route patterns must be strings."
                    )

                if (
                    pattern == "*"
                    or fnmatchcase(route.path, pattern)
                ):
                    matched.extend(
                        configuration.middlewares
                    )
                    break

        return tuple(matched)

    # -----------------------------------------
    # 14. Cookie response helper
    # -----------------------------------------

    def apply_cookie_operations(response, operations):

        for operation in operations:

            if operation["operation"] == "set":

                response.set_cookie(
                    key=operation["name"],
                    value=operation["value"],
                    max_age=operation["max_age"],
                    expires=operation["expires"],
                    path=operation["path"],
                    domain=operation["domain"],
                    secure=operation["secure"],
                    httponly=operation["httponly"],
                    samesite=operation["samesite"],
                )

            elif operation["operation"] == "clear":

                response.delete_cookie(
                    key=operation["name"],
                    path=operation["path"],
                    domain=operation["domain"],
                    secure=operation["secure"],
                    httponly=operation["httponly"],
                    samesite=operation["samesite"],
                )

            else:
                raise ModuleDefinitionException(
                    f"Unsupported cookie operation: "
                    f"'{operation['operation']}'."
                )

        return response

    # -----------------------------------------
    # 15. Build request-aware endpoints
    # -----------------------------------------

    def create_endpoint(route, module_class):

        original_handler = getattr(
            route.controller,
            route.handler_name,
        )

        # -----------------------------------------
        # 15.1 Response serializer
        # -----------------------------------------

        serializer = getattr(
            original_handler,
            "__pynest_serializer__",
            None,
        )

        if serializer is None:
            serializer = getattr(
                route.controller,
                "__pynest_serializer__",
                None,
            )

        response_adapter = None

        if serializer is not None:
            try:
                response_adapter = TypeAdapter(serializer)

            except Exception as exc:
                raise ModuleDefinitionException(
                    f"Invalid response serializer on "
                    f"{route.controller.__name__}.{route.handler_name}: {exc}"
                ) from exc

        # -----------------------------------------
        # 15.2 HTTP response decorator metadata
        # -----------------------------------------

        http_status_code = getattr(
            original_handler,
            "__pynest_http_code__",
            None,
        )

        response_headers = getattr(
            original_handler,
            "__pynest_headers__",
            (),
        )

        redirect_metadata = getattr(
            original_handler,
            "__pynest_redirect__",
            None,
        )

        # -----------------------------------------
        # 15.3 Cookie decorator metadata
        # -----------------------------------------

        cookie_operations = getattr(
            original_handler,
            "__pynest_cookies__",
            (),
        )

        original_signature = inspect.signature(
            original_handler
        )

        parameters = list(
            original_signature.parameters.values()
        )

        if parameters and parameters[0].name in {"self", "cls"}:
            parameters.pop(0)

        try:
            resolved_hints = get_type_hints(
                original_handler,
                include_extras=True,
            )

        except (NameError, TypeError):
            resolved_hints = {}

        # -----------------------------------------
        # 15.4 Convert PyNest parameter metadata
        #      into FastAPI parameter definitions
        # -----------------------------------------

        endpoint_parameters = []

        for parameter in parameters:

            annotation = resolved_hints.get(
                parameter.name,
                parameter.annotation,
            )

            metadata = route.parameters.get(
                parameter.name
            )

            if metadata is None:

                endpoint_parameters.append(
                    parameter.replace(
                        annotation=annotation
                    )
                )

                continue

            if metadata.source == "path":

                if metadata.default is not ...:
                    raise ModuleDefinitionException(
                        f"Path parameter '{parameter.name}' "
                        "cannot have a default value."
                    )

                default = FastAPIPath(
                    ...,
                    alias=metadata.name,
                )

            elif metadata.source == "query":

                default = FastAPIQuery(
                    metadata.default,
                    alias=metadata.name,
                )

            elif metadata.source == "body":

                default = FastAPIBody(
                    metadata.default,
                )

            elif metadata.source == "headers":

                default = FastAPIHeader(
                    metadata.default,
                    alias=metadata.name,
                )

            elif metadata.source == "uploaded_file":

                annotation = UploadFile

                default = FastAPIFile(
                    ...,
                    alias=metadata.name,
                )

            elif metadata.source == "uploaded_files":

                annotation = list[UploadFile]

                default = FastAPIFile(
                    ...,
                    alias=metadata.name,
                )

            elif metadata.source in {
                "request",
                "current_user",
                "ip",
                "cookie",
            }:

                endpoint_parameters.append(
                    parameter.replace(
                        annotation=Request,
                        default=inspect.Parameter.empty,
                    )
                )

                continue

            else:

                raise ModuleDefinitionException(
                    f"Unsupported parameter source: "
                    f"'{metadata.source}'."
                )

            endpoint_parameters.append(
                parameter.replace(
                    annotation=annotation,
                    default=default,
                )
            )

        parameters = endpoint_parameters

        # -----------------------------------------
        # 15.5 Add internal FastAPI Request parameter
        # -----------------------------------------

        request_parameter_name = "_pynest_request"

        while request_parameter_name in {
            parameter.name for parameter in parameters
        }:
            request_parameter_name += "_"

        request_parameter = inspect.Parameter(
            request_parameter_name,
            kind=inspect.Parameter.KEYWORD_ONLY,
            annotation=Request,
        )

        insert_index = len(parameters)

        for index, parameter in enumerate(parameters):

            if parameter.kind == inspect.Parameter.VAR_KEYWORD:
                insert_index = index
                break

        parameters.insert(
            insert_index,
            request_parameter,
        )

        return_annotation = resolved_hints.get(
            "return",
            original_signature.return_annotation,
        )

        endpoint_signature = inspect.Signature(
            parameters=parameters,
            return_annotation=return_annotation,
        )

        # -----------------------------------------
        # 15.6 Collect middleware metadata
        # -----------------------------------------

        controller_middlewares = getattr(
            route.controller,
            "__pynest_middlewares__",
            (),
        )

        route_middlewares = getattr(
            original_handler,
            "__pynest_middlewares__",
            (),
        )

        module_middlewares = get_module_middlewares(
            route
        )

        all_middlewares = (
            *global_middlewares,
            *module_middlewares,
            *controller_middlewares,
            *route_middlewares,
        )

        validate_classes(
            all_middlewares,
            Middleware,
            "Middleware",
        )

        # -----------------------------------------
        # 15.7 Endpoint
        # -----------------------------------------

        async def endpoint(*args, **kwargs):

            request = kwargs.pop(
                request_parameter_name
            )

            context = ResolutionContext()

            # SSE streams outlive the endpoint function.
            # Their request scope must remain open until
            # the streaming generator finishes or is cancelled.
            defer_context_cleanup = False

            execution_context = ExecutionContext(
                controller_class=route.controller,
                handler=original_handler,
                request=request,
            )

            try:

                # -----------------------------------------
                # 16. Actual request pipeline
                # -----------------------------------------

                async def execute_request_pipeline(current_request):

                    # -----------------------------------------
                    # 16.1 Public route detection
                    # -----------------------------------------

                    is_public = getattr(
                        original_handler,
                        "__pynest_public__",
                        False,
                    )

                    # -----------------------------------------
                    # 16.2 Collect controller and route guards
                    # -----------------------------------------

                    controller_guards = getattr(
                        route.controller,
                        "__pynest_guards__",
                        (),
                    )

                    route_guards = getattr(
                        original_handler,
                        "__pynest_guards__",
                        (),
                    )

                    # Public routes bypass local guards only.
                    local_guards = (
                        ()
                        if is_public
                        else (
                            *controller_guards,
                            *route_guards,
                        )
                    )

                    # -----------------------------------------
                    # 16.3 Combine global and local guards
                    # -----------------------------------------

                    guards = tuple(
                        dict.fromkeys(
                            (
                                *global_guards,
                                *local_guards,
                            )
                        )
                    )

                    # -----------------------------------------
                    # 16.4 Execute guards
                    # -----------------------------------------

                    if guards:

                        allowed = await guard_consumer.can_activate(
                            module_class=module_class,
                            guards=guards,
                            execution_context=execution_context,
                            resolution_context=context,
                        )

                        if not allowed:
                            raise HTTPException(
                                status_code=403,
                                detail="Forbidden",
                            )

                    # -----------------------------------------
                    # 16.5 Create controller
                    # -----------------------------------------

                    controller = await controller_factory.create_async(
                        module_class,
                        route.controller,
                        context,
                    )

                    context.set(
                        route.controller,
                        controller,
                    )

                    await context.initialize_instance(
                        controller
                    )

                    handler = getattr(
                        controller,
                        route.handler_name,
                    )

                    # -----------------------------------------
                    # 17. Bind handler arguments
                    # -----------------------------------------

                    bound_arguments = (
                        original_signature.bind_partial(
                            controller,
                            *args,
                            **kwargs,
                        )
                    )

                    # -----------------------------------------
                    # 17.1 Resolve request-derived parameters
                    # -----------------------------------------

                    for parameter_name, metadata in route.parameters.items():

                        if metadata.source not in {
                            "request",
                            "current_user",
                            "ip",
                            "cookie",
                        }:
                            continue

                        bound_arguments.arguments[
                            parameter_name
                        ] = parameter_resolver.resolve(
                            metadata=metadata,
                            request=current_request,
                        )

                    # -----------------------------------------
                    # 17.2 Apply declared Python defaults
                    # -----------------------------------------

                    for parameter in original_signature.parameters.values():

                        if parameter.name in {"self", "cls"}:
                            continue

                        if parameter.name in bound_arguments.arguments:
                            continue

                        metadata = route.parameters.get(
                            parameter.name
                        )

                        if metadata is not None and metadata.default is not ...:
                            bound_arguments.arguments[
                                parameter.name
                            ] = metadata.default

                    # -----------------------------------------
                    # 17.3 Validate uploaded files
                    # -----------------------------------------

                    for parameter_name, metadata in route.parameters.items():

                        if metadata.source not in {
                            "uploaded_file",
                            "uploaded_files",
                        }:
                            continue

                        if parameter_name not in bound_arguments.arguments:
                            continue

                        await validate_uploaded_parameter(
                            bound_arguments.arguments[parameter_name],
                            metadata,
                        )

                    # -----------------------------------------
                    # 17.4 Execute pipes
                    # -----------------------------------------

                    controller_pipes = getattr(
                        route.controller,
                        "__pynest_pipes__",
                        (),
                    )

                    route_pipes = getattr(
                        original_handler,
                        "__pynest_pipes__",
                        (),
                    )

                    all_pipes = (
                        *global_pipes,
                        *controller_pipes,
                        *route_pipes,
                    )

                    for parameter in original_signature.parameters.values():

                        if parameter.name in {"self", "cls"}:
                            continue

                        if parameter.name not in bound_arguments.arguments:
                            continue

                        if parameter.kind in {
                            inspect.Parameter.VAR_POSITIONAL,
                            inspect.Parameter.VAR_KEYWORD,
                        }:
                            continue

                        value = bound_arguments.arguments[
                            parameter.name
                        ]

                        metadata = PipeMetadata(
                            parameter_name=parameter.name,
                            annotation=resolved_hints.get(
                                parameter.name,
                                parameter.annotation,
                            ),
                            kind=parameter.kind,
                            controller=route.controller,
                            handler=original_handler,
                        )

                        transformed_value = await pipe_consumer.execute(
                            module_class=module_class,
                            pipes=all_pipes,
                            value=value,
                            metadata=metadata,
                            resolution_context=context,
                        )

                        bound_arguments.arguments[
                            parameter.name
                        ] = transformed_value

                    # -----------------------------------------
                    # 18. Execute controller handler
                    # -----------------------------------------

                    async def execute_handler():
                        if (
                            _sync_controller_threadpool
                            and not inspect.iscoroutinefunction(handler)
                        ):
                            result = await run_in_threadpool(
                                handler,
                                *bound_arguments.args[1:],
                                **bound_arguments.kwargs,
                            )
                            if inspect.isawaitable(result):
                                result = await result
                            return result
                        result = handler(
                            *bound_arguments.args[1:],
                            **bound_arguments.kwargs,
                        )
                        if inspect.isawaitable(result):
                            result = await result
                        return result

                    # -----------------------------------------
                    # 19. Interceptors
                    # -----------------------------------------

                    controller_interceptors = getattr(
                        route.controller,
                        "__pynest_interceptors__",
                        (),
                    )

                    route_interceptors = getattr(
                        original_handler,
                        "__pynest_interceptors__",
                        (),
                    )

                    all_interceptors = (
                        *global_interceptors,
                        *controller_interceptors,
                        *route_interceptors,
                    )

                    return await interceptor_consumer.execute(
                        module_class=module_class,
                        interceptors=all_interceptors,
                        context=execution_context,
                        resolution_context=context,
                        handler=execute_handler,
                    )

                # -----------------------------------------
                # 20. Execute middleware pipeline
                # -----------------------------------------

                async def call_next(current_request):

                    return await execute_request_pipeline(
                        current_request
                    )

                result = await middleware_consumer.execute(
                    module_class=module_class,
                    middlewares=all_middlewares,
                    request=request,
                    call_next=call_next,
                    resolution_context=context,
                )

                # -----------------------------------------
                # 20.1 Server-Sent Events
                # -----------------------------------------

                response_type = getattr(
                    route,
                    "response_type",
                    "http",
                )

                if response_type == "sse":

                    if isinstance(result, Response):
                        raise TypeError(
                            "SSE handlers must return an iterable "
                            "of events, not a FastAPI Response."
                        )

                    if (
                        isinstance(
                            result,
                            (str, bytes, bytearray, dict),
                        )
                        or not (
                            isinstance(result, AsyncIterable)
                            or isinstance(result, Iterable)
                        )
                    ):
                        raise TypeError(
                            "SSE handlers must return a synchronous "
                            "or asynchronous iterable."
                        )

                    async def stream_content():

                        try:
                            async for chunk in encode_sse_stream(
                                result
                            ):
                                yield chunk

                        finally:
                            # Keep request-scoped dependencies alive
                            # while the client is receiving the stream.
                            await context.close()

                    sse_headers = {
                        "Cache-Control": "no-cache",
                        "Connection": "keep-alive",
                        "X-Accel-Buffering": "no",
                    }

                    for header_name, header_value in response_headers:
                        sse_headers[header_name] = header_value

                    response = StreamingResponse(
                        stream_content(),
                        media_type="text/event-stream",
                        headers=sse_headers,
                        status_code=http_status_code or 200,
                    )

                    apply_cookie_operations(
                        response,
                        cookie_operations,
                    )

                    # Cleanup is now owned by stream_content().
                    defer_context_cleanup = True

                    return response

                # -----------------------------------------
                # 21. Response serialization
                # -----------------------------------------

                is_django_response = any(
                    base.__module__.startswith("django.http")
                    for base in type(result).__mro__
                )
                if (
                    is_django_response
                    and hasattr(result, "status_code")
                    and hasattr(result, "headers")
                ):
                    django_response = result
                    if (
                        hasattr(django_response, "is_rendered")
                        and not django_response.is_rendered
                    ):
                        await run_in_threadpool(django_response.render)
                    django_headers = dict(django_response.headers.items())
                    if getattr(django_response, "streaming", False):
                        content = django_response.streaming_content
                        if not isinstance(content, AsyncIterable):
                            content = iterate_in_threadpool(content)
                        result = StreamingResponse(
                            content,
                            status_code=django_response.status_code,
                            headers=django_headers,
                        )
                    else:
                        result = Response(
                            content=django_response.content,
                            status_code=django_response.status_code,
                            headers=django_headers,
                        )
                    for morsel in getattr(
                        getattr(django_response, "cookies", None),
                        "values",
                        lambda: (),
                    )():
                        result.raw_headers.append(
                            (b"set-cookie", morsel.OutputString().encode("latin-1"))
                        )

                if (
                    response_adapter is not None
                    and not isinstance(result, Response)
                    and redirect_metadata is None
                ):
                    validated_result = response_adapter.validate_python(
                        result
                    )

                    result = response_adapter.dump_python(
                        validated_result,
                        mode="json",
                        by_alias=True,
                    )

                # -----------------------------------------
                # 22. Redirect handling
                # -----------------------------------------

                if (
                    redirect_metadata is not None
                    and not isinstance(result, Response)
                ):
                    response = RedirectResponse(
                        url=redirect_metadata["url"],
                        status_code=redirect_metadata["status_code"],
                        headers=dict(response_headers),
                    )

                    return apply_cookie_operations(
                        response,
                        cookie_operations,
                    )

                # -----------------------------------------
                # 23. Direct FastAPI Response handling
                # -----------------------------------------

                if isinstance(result, Response):

                    for header_name, header_value in response_headers:
                        result.headers[header_name] = header_value

                    return apply_cookie_operations(
                        result,
                        cookie_operations,
                    )

                # -----------------------------------------
                # 24. Decorated status codes, headers,
                #     and cookies
                # -----------------------------------------

                if (
                    http_status_code is not None
                    or response_headers
                    or cookie_operations
                ):
                    headers = {}

                    for header_name, header_value in response_headers:
                        headers[header_name] = header_value

                    response = JSONResponse(
                        content=jsonable_encoder(result),
                        status_code=http_status_code or 200,
                        headers=headers,
                    )

                    return apply_cookie_operations(
                        response,
                        cookie_operations,
                    )

                return result

            except Exception as exception:

                # -----------------------------------------
                # 25. Exception filters
                # -----------------------------------------

                route_filters = getattr(
                    original_handler,
                    "__pynest_filters__",
                    (),
                )

                controller_filters = getattr(
                    route.controller,
                    "__pynest_filters__",
                    (),
                )

                filters = (
                    *route_filters,
                    *controller_filters,
                    *global_exception_filters,
                )

                filter_result = await exception_filter_consumer.handle(
                    module_class=module_class,
                    filters=filters,
                    exception=exception,
                    context=execution_context,
                    resolution_context=context,
                )

                if filter_result is None:
                    raise

                if isinstance(filter_result, Response):
                    return filter_result

                if isinstance(filter_result, dict):

                    status_code = filter_result.get(
                        "statusCode",
                        500,
                    )

                    if (
                        isinstance(status_code, bool)
                        or not isinstance(status_code, int)
                        or not 100 <= status_code <= 599
                    ):
                        raise ValueError(
                            "Exception filter returned an invalid HTTP status code."
                        )

                    return JSONResponse(
                        content=filter_result,
                        status_code=status_code,
                    )

                raise TypeError(
                    "Exception filters must return a dictionary, "
                    "a FastAPI Response, or None."
                )

            finally:

                # -----------------------------------------
                # 26. Request lifecycle cleanup
                # -----------------------------------------

                if not defer_context_cleanup:
                    await context.close()

        endpoint.__name__ = (
            f"{route.controller.__name__}_{route.handler_name}"
        )

        endpoint.__signature__ = endpoint_signature

        return endpoint

    # -----------------------------------------
    # 27. Register HTTP endpoints and documentation
    # -----------------------------------------

    openapi_documentation = {}
    openapi_security_schemes = {}

    for route, module_class in all_routes:

        endpoint = create_endpoint(
            route,
            module_class,
        )

        original_handler = getattr(
            route.controller,
            route.handler_name,
        )

        documentation = get_api_documentation(
            route.controller,
            original_handler,
        )

        route_options = {}

        if documentation.tags:
            route_options["tags"] = list(documentation.tags)

        operation = documentation.operation or {}

        for source_key, fastapi_key in (
            ("summary", "summary"),
            ("description", "description"),
            ("operation_id", "operation_id"),
            ("deprecated", "deprecated"),
        ):
            value = operation.get(source_key)

            if value is not None:
                route_options[fastapi_key] = value

        if documentation.responses:
            route_options["responses"] = documentation.responses

        app.add_api_route(
            path=route.path,
            endpoint=endpoint,
            methods=[route.method],
            **route_options,
        )

        openapi_documentation[
            (route.path, route.method.lower())
        ] = documentation

        for scheme_name, scheme in documentation.security_schemes:
            existing = openapi_security_schemes.get(scheme_name)

            if existing is not None and existing != scheme:
                raise ModuleDefinitionException(
                    f"Conflicting OpenAPI security scheme: "
                    f"{scheme_name}"
                )

            openapi_security_schemes[scheme_name] = scheme

    # -----------------------------------------
    # 28. Extend FastAPI OpenAPI generation
    # -----------------------------------------

    original_openapi = app.openapi

    def custom_openapi():

        schema = original_openapi()

        if not schema:
            return schema

        components = schema.setdefault("components", {})

        security_schemes = components.setdefault(
            "securitySchemes",
            {},
        )

        security_schemes.update(openapi_security_schemes)

        paths = schema.get("paths", {})

        for (path, method), documentation in (
            openapi_documentation.items()
        ):

            path_item = paths.get(path)

            if path_item is None:
                continue

            operation_schema = path_item.get(method)

            if operation_schema is None:
                continue

            # -------------------------------
            # Security
            # -------------------------------

            if documentation.security:
                operation_schema["security"] = list(
                    documentation.security
                )

            # -------------------------------
            # Additional parameters
            # -------------------------------

            if documentation.parameters:

                existing_parameters = operation_schema.setdefault(
                    "parameters",
                    [],
                )

                for parameter in documentation.parameters:

                    identity = (
                        parameter["name"],
                        parameter["in"],
                    )

                    existing_index = next(
                        (
                            index
                            for index, existing in enumerate(
                                existing_parameters
                            )
                            if (
                                existing.get("name"),
                                existing.get("in"),
                            ) == identity
                        ),
                        None,
                    )

                    if existing_index is None:
                        existing_parameters.append(
                            dict(parameter)
                        )
                    else:
                        existing_parameters[
                            existing_index
                        ].update(parameter)

            # -------------------------------
            # Request body
            # -------------------------------

            if documentation.request_body is not None:

                operation_schema["requestBody"] = dict(
                    documentation.request_body
                )

        return schema

    app.openapi = custom_openapi

    return app
