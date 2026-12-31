
"""Public API for the PyNest framework."""

# Core exceptions and interfaces
from pynest.core import (
    CanActivate,
    CircularDependencyException,
    CircularModuleImportException,
    DependencyResolutionException,
    ExceptionFilter,
    Interceptor,
    ModuleDefinitionException,
    ModuleVisibilityException,
    ProviderNotFoundException,
    PyNestException,
    RolesGuard,
    RouteConflictException,
    SSEvent,
    WebSocketRateLimitExceeded,
)

# Core framework components
from pynest.core.container import Container
from pynest.core.controller_factory import ControllerFactory
from pynest.core.module_registry import ModuleRegistry
from pynest.core.route_explorer import RouteExplorer
from pynest.core.pipe import Pipe, PipeMetadata
from pynest.core.middleware import Middleware
from pynest.core.middleware_consumer import MiddlewareConsumer
from pynest.core.websocket_rooms import (
    WebSocketGatewayBase,
    WebSocketManager,
    WebSocketRoomManager,
    WebSocketConnection,
)
from pynest.core.websocket_adapter import WebSocketAdapter, MemoryWebSocketAdapter
from pynest.core.websocket_module import WebSocketModule

# Module definitions
from pynest.decorators.module import DynamicModule, ModuleMetadata

# Application decorators and HTTP APIs
from pynest.decorators import (
    ApiBasicAuth,
    ApiBearerAuth,
    ApiBody,
    ApiHeader,
    ApiOperation,
    ApiParam,
    ApiQuery,
    ApiResponse,
    ApiTags,
    Body,
    CacheEvict,
    CacheKey,
    CacheLock,
    CachePut,
    CacheTTL,
    Catch,
    ClearCookie,
    ConnectedSocket,
    Controller,
    Cookie,
    CurrentUser,
    Delete,
    Get,
    Header,
    Headers,
    HttpCode,
    Injectable,
    Ip,
    MessageBody,
    Module,
    ParameterDecorator,
    ParameterMetadata,
    Param,
    Patch,
    Post,
    Provider,
    Public,
    Put,
    Query,
    Redirect,
    Request,
    Serialize,
    SetCookie,
    SetMetadata,
    Sse,
    SubscribeMessage,
    UploadedFile,
    UploadedFiles,
    UseFilters,
    UseGuards,
    UseInterceptors,
    UseMiddleware,
    UsePipes,
    WebSocketGateway,
)

# FastAPI integration
from pynest.integrations.fastapi import create_fastapi_app

# Database
from pynest.database import (
    DatabaseConnectionToken,
    DatabaseModule,
    DatabaseOptions,
    DatabaseService,
    DatabaseServiceToken,
    get_connection_token,
    get_database_service_token,
)

# Configuration
from pynest.config import (
    ConfigModule,
    ConfigService,
    ConfigurationException,
    load_env_file,
)

# Logging
from pynest.logger import (
    LOGGER_OPTIONS,
    LoggerModule,
    LoggerOptions,
    LoggerService,
)

# Cache
from pynest.integrations.cache import (
    CacheLockLease,
    CacheModule,
    CacheOptions,
    CacheService,
)

from pynest.interceptors import (
    CacheInterceptor,
    FileInterceptor,
    FilesInterceptor,
)

# Database integrations
from pynest.integrations import (
    BeanieModule,
    BeanieOptions,
    BeanieService,
    BeanieServiceToken,
    MongoDBDatabaseToken,
    MongoDBModule,
    MongoDBOptions,
    PostgreSQLModule,
    PostgreSQLOptions,
    SQLAlchemyModule,
    SQLAlchemyOptions,
    SQLAlchemySessionFactoryToken,
    get_beanie_service_token,
    get_mongodb_client_token,
    get_mongodb_database_token,
    get_sqlalchemy_session_factory_token,
    ping_mongodb,
)

# Redis
from pynest.integrations.redis import (
    RedisModule,
    RedisOptions,
    RedisWebSocketAdapter,
    get_redis_client_token,
    ping_redis,
)

# Rate limiting
from pynest.integrations.ratelimit import (
    MemoryRateLimitStore,
    RateLimitGuard,
    RateLimitModule,
    RateLimitOptions,
    RateLimitResult,
    RateLimitService,
    RateLimitStore,
    RedisRateLimitStore,
    SkipThrottle,
    Throttle,
)

# Scheduler
from pynest.scheduler import (
    Cron,
    Interval,
    RegisteredJob,
    ScheduledJobMetadata,
    SchedulerDiscovery,
    SchedulerModule,
    SchedulerRegistry,
    SchedulerService,
    Timeout,
)

# Events
from pynest.events import (
    EventDiscovery,
    EventEmitter,
    EventEmitterModule,
    EventListener,
    EventListenerMetadata,
    OnEvent,
)

# Health checks
from pynest.health import (
    DiskHealthIndicator,
    HealthCheckReport,
    HealthCheckResult,
    HealthIndicator,
    HealthModule,
    HealthService,
    HealthStatus,
    MemoryHealthIndicator,
)

# Storage
from pynest.storage import (
    LocalFileStorage,
    Storage,
)
from pynest.cli import main
from pynest.cli.commands import (
    create_controller,
    create_module,
    create_project,
    create_resource,
    create_service,
)


__all__ = [
    # Core dependency injection and framework components
    "Container",
    "ModuleRegistry",
    "ControllerFactory",
    "RouteExplorer",
    "PyNestException",
    "ProviderNotFoundException",
    "CircularDependencyException",
    "DependencyResolutionException",
    "ModuleDefinitionException",
    "CircularModuleImportException",
    "ModuleVisibilityException",
    "RouteConflictException",
    "WebSocketRateLimitExceeded",
    "CanActivate",
    "RolesGuard",
    "DynamicModule",
    "ModuleMetadata",

    # Application decorators and modules
    "Injectable",
    "Module",
    "Provider",
    "Controller",
    "Get",
    "Post",
    "Put",
    "Delete",
    "Patch",
    "Sse",
    "create_fastapi_app",

    # Guards, filters, interceptors and pipes
    "UseGuards",
    "Public",
    "SetMetadata",
    "Catch",
    "UseFilters",
    "ExceptionFilter",
    "Interceptor",
    "UseInterceptors",
    "Pipe",
    "PipeMetadata",
    "UsePipes",

    # Middleware
    "Middleware",
    "UseMiddleware",
    "MiddlewareConsumer",

    # Request parameters
    "ParameterMetadata",
    "ParameterDecorator",
    "Param",
    "Query",
    "Body",
    "Headers",
    "Cookie",
    "Request",
    "CurrentUser",
    "Ip",
    "UploadedFile",
    "UploadedFiles",
    "ConnectedSocket",
    "MessageBody",

    # HTTP response handling
    "Serialize",
    "HttpCode",
    "Header",
    "Redirect",
    "SetCookie",
    "ClearCookie",
    "SSEvent",

    # API documentation
    "ApiTags",
    "ApiOperation",
    "ApiResponse",
    "ApiBearerAuth",
    "ApiBasicAuth",
    "ApiQuery",
    "ApiParam",
    "ApiHeader",
    "ApiBody",

    # Cache
    "CacheTTL",
    "CacheKey",
    "CacheEvict",
    "CachePut",
    "CacheLock",
    "CacheInterceptor",
    "CacheModule",
    "CacheOptions",
    "CacheService",
    "CacheLockLease",

    # WebSockets
    "WebSocketGateway",
    "SubscribeMessage",
    "WebSocketGatewayBase",
    "WebSocketManager",
    "WebSocketRoomManager",
    "WebSocketConnection",
    "WebSocketModule",
    "WebSocketAdapter",
    "MemoryWebSocketAdapter",

    # Logging
    "LoggerModule",
    "LoggerService",
    "LoggerOptions",
    "LOGGER_OPTIONS",

    # Database
    "DatabaseModule",
    "DatabaseService",
    "DatabaseOptions",
    "DatabaseConnectionToken",
    "DatabaseServiceToken",
    "get_connection_token",
    "get_database_service_token",

    # Beanie integration
    "BeanieModule",
    "BeanieOptions",
    "BeanieService",
    "BeanieServiceToken",
    "get_beanie_service_token",

    # MongoDB integration
    "MongoDBModule",
    "MongoDBOptions",
    "MongoDBDatabaseToken",
    "get_mongodb_client_token",
    "get_mongodb_database_token",
    "ping_mongodb",

    # PostgreSQL integration
    "PostgreSQLModule",
    "PostgreSQLOptions",

    # SQLAlchemy integration
    "SQLAlchemyModule",
    "SQLAlchemyOptions",
    "SQLAlchemySessionFactoryToken",
    "get_sqlalchemy_session_factory_token",

    # Redis
    "RedisModule",
    "RedisOptions",
    "RedisWebSocketAdapter",
    "get_redis_client_token",
    "ping_redis",

    # Rate limiting
    "MemoryRateLimitStore",
    "RedisRateLimitStore",
    "RateLimitStore",
    "RateLimitOptions",
    "RateLimitResult",
    "RateLimitService",
    "RateLimitGuard",
    "RateLimitModule",
    "Throttle",
    "SkipThrottle",

    # Scheduler
    "Cron",
    "Interval",
    "Timeout",
    "ScheduledJobMetadata",
    "RegisteredJob",
    "SchedulerRegistry",
    "SchedulerService",
    "SchedulerDiscovery",
    "SchedulerModule",

    # Events
    "EventEmitter",
    "EventListener",
    "OnEvent",
    "EventListenerMetadata",
    "EventDiscovery",
    "EventEmitterModule",

    # Health checks
    "HealthIndicator",
    "HealthCheckResult",
    "HealthCheckReport",
    "HealthStatus",
    "HealthService",
    "MemoryHealthIndicator",
    "DiskHealthIndicator",
    "HealthModule",

    # Configuration
    "ConfigService",
    "ConfigModule",
    "ConfigurationException",
    "load_env_file",

    # Storage
    "Storage",
    "LocalFileStorage",

    # File handling
    "FileInterceptor",
    "FilesInterceptor",

    # CLI
    "main",
    "create_controller",
    "create_module",
    "create_project",
    "create_resource",
    "create_service",
]
