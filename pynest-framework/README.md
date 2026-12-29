
# PyNest

**A modular Python backend framework inspired by NestJS and powered by FastAPI.**

PyNest brings structured application architecture, dependency injection, decorators, modules, and developer-friendly tooling to Python backend development.

The goal of PyNest is to make building scalable, maintainable, and well-organized Python backend applications easier.

## Features

- **Dependency Injection:** Singleton, transient, and request-scoped providers.
- **Modular Architecture:** Structured modules, dynamic modules, and reusable providers.
- **Controllers and Routing:** Decorator-based controllers and HTTP routing.
- **Request Lifecycle:** Guards, interceptors, pipes, middleware, and exception filters.
- **WebSockets:** WebSocket gateways, message handlers, and room management.
- **Task Scheduling:** Cron, interval, and timeout-based scheduled jobs.
- **Event-Driven Architecture:** Event emitters and event listeners.
- **Rate Limiting:** Configurable rate-limiting policies.
- **Health Checks:** Application health monitoring services and indicators.
- **Configuration:** Environment-based configuration management.
- **Logging:** Structured application logging.
- **Database Integrations:** Support for database integrations.
- **Storage Integrations:** Reusable storage services.
- **CLI:** Project scaffolding and component generation.
- **FastAPI Integration:** Built on top of FastAPI.

## Requirements

- Python 3.11 or later.

## Installation

Install PyNest using pip:

```bash
pip install pynest-framework
```

## Create a Project

Create a new PyNest application:

```bash
pynest new my-api
```

Navigate into the generated project:

```bash
cd my-api
```

Install development dependencies:

```bash
pip install -e ".[dev]"
```

Start the application:

```bash
uvicorn my_api.main:app --reload --app-dir src
```

Your application will be available at:

```text
http://127.0.0.1:8000
```

## Request Validation with Pydantic

PyNest pipes can validate and transform controller parameters. A common setup
uses Pydantic models as request DTOs and a pipe to call
`model_validate()` on values whose parameter annotation is a Pydantic model.
The pipe can be registered globally, on a controller, or on one route.

Define a DTO:

```python
# users/dto.py
from pydantic import BaseModel, EmailStr, Field


class CreateUserDto(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
```

Create a reusable validation pipe. It leaves parameters without a Pydantic
model annotation unchanged and returns a validated DTO for matching
parameters. Invalid input becomes an HTTP 422 response.

```python
# common/validation_pipe.py
from fastapi import HTTPException
from pydantic import BaseModel, ValidationError

from pynest import Pipe, PipeMetadata


class ValidationPipe(Pipe):
    async def transform(self, value, metadata: PipeMetadata):
        model = metadata.annotation

        if not isinstance(model, type) or not issubclass(model, BaseModel):
            return value

        try:
            return model.model_validate(value)
        except ValidationError as exc:
            raise HTTPException(
                status_code=422,
                detail=exc.errors(include_url=False),
            ) from exc
```

Use the DTO as the controller parameter type:

```python
# users/users_controller.py
from pynest import Controller, Post

from users.dto import CreateUserDto


@Controller("/users")
class UsersController:
    @Post("/")
    async def create(self, payload: CreateUserDto):
        # payload is a validated CreateUserDto
        return payload.model_dump()
```

### Register Validation Globally

Pass the pipe class in the `pipes` argument when creating the app. Global
pipes run for every bound controller parameter; the annotation check in
`ValidationPipe` limits validation to Pydantic DTO parameters.

```python
from pynest import Container, create_fastapi_app

from common.validation_pipe import ValidationPipe
from users.users_module import UsersModule


app = create_fastapi_app(
    container=Container(),
    modules=[UsersModule],
    pipes=[ValidationPipe],
)
```

### Apply Validation to a Controller or Route

Use `UsePipes` to apply a pipe to one controller or handler. These examples
use the same DTO-aware `ValidationPipe`, so only parameters annotated with a
Pydantic model are validated.

```python
from pynest import Controller, Post, UsePipes

from common.validation_pipe import ValidationPipe
from users.dto import CreateUserDto


@Controller("/users")
@UsePipes(ValidationPipe)  # all handlers on this controller
class UsersController:
    @Post("/")
    async def create(self, payload: CreateUserDto):
        return payload.model_dump()
```

For a single handler, put `@UsePipes` on that handler:

```python
@Controller("/users")
class UsersController:
    @Post("/")
    @UsePipes(ValidationPipe)
    async def create(self, payload: CreateUserDto):
        return payload.model_dump()
```

### Validate Only a Particular DTO

If validation should run only for one DTO type, make a targeted pipe. Here,
`CreateUserValidationPipe` ignores other parameter annotations and validates
only `CreateUserDto`. Apply it globally, at controller level, or at route
level using the same registration patterns above.

```python
from fastapi import HTTPException
from pydantic import ValidationError

from pynest import Pipe, PipeMetadata
from users.dto import CreateUserDto


class CreateUserValidationPipe(Pipe):
    async def transform(self, value, metadata: PipeMetadata):
        if metadata.annotation is not CreateUserDto:
            return value

        try:
            return CreateUserDto.model_validate(value)
        except ValidationError as exc:
            raise HTTPException(
                status_code=422,
                detail=exc.errors(include_url=False),
            ) from exc
```

Pass pipe **classes** (not instances) to `pipes` or `UsePipes`. PyNest runs
global pipes first, then controller pipes, then route pipes. If using
`EmailStr`, install Pydantic's email validation dependency with
`pip install email-validator`.

## Generate Components

Generate a controller:

```bash
pynest generate controller users
```

Generate a service:

```bash
pynest generate service users
```

Generate a module:

```bash
pynest generate module users
```

Generate a complete resource to create its controller, service, module, and
register the feature module in `AppModule`:

```bash
pynest generate resource users
```

Generate common application configuration or SQLAlchemy setup:

```bash
pynest generate config
pynest generate database
```

The config generator registers `ConfigModule` and creates a local `.env` from
`.env.example` when needed. The database generator also creates the config
setup if it is missing. Install SQLAlchemy support with
`pip install "pynest-framework[sqlalchemy]"`.

Generate rate-limit setup with in-memory storage (the default), or use Redis
for counters shared by multiple workers and servers:

```bash
pynest g ratelimit
pynest g ratelimit --memory
pynest g ratelimit --redis
```

The command creates `src/<package>/ratelimit/ratelimit_module.py` and imports
its `RateLimitModule` into `AppModule`. The generated file includes route-level
and global `RateLimitGuard` registration examples. Redis mode reads `REDIS_URL`
and needs `pip install "pynest-framework[redis]"`.

You can also use the shorthand command:

```bash
pynest g controller users
```

Run:

```bash
pynest --help
```

to see the available CLI commands.

## Optional Integrations

PyNest provides optional dependencies for additional integrations.

Install the integrations you need:

```bash
# SQLAlchemy
pip install "pynest-framework[sqlalchemy]"

# PostgreSQL
pip install "pynest-framework[postgresql]"

# MongoDB
pip install "pynest-framework[mongodb]"

# Beanie
pip install "pynest-framework[beanie]"

# Redis
pip install "pynest-framework[redis]"

# Scheduler
pip install "pynest-framework[scheduler]"
```

Install multiple integrations together:

```bash
pip install "pynest-framework[postgresql,redis,scheduler]"
```

## Development Status

PyNest is being prepared for its first stable `v1.0.0` release.

The project is actively evolving, with a focus on framework stability, developer experience, testing, documentation, and production readiness.

Contributions and feedback are welcome as the framework continues to develop.

## Contributing

Contributions, bug reports, feature suggestions, and feedback are welcome.

If you would like to contribute:

1. Fork the repository.
2. Create a feature branch.
3. Make your changes and add tests.
4. Submit a pull request.

## Author

**Raju Gupta**

- GitHub: [Rajugupta1234185](https://github.com/Rajugupta1234185)
- LinkedIn: [Raju Gupta](https://www.linkedin.com/in/raju-gupta-b6a178344/)
- Website: [rajugupta.com.np](https://rajugupta.com.np)

## License

PyNest is open-source software licensed under the **MIT License**.

You are free to use, copy, modify, merge, publish, distribute, sublicense, and sell copies of PyNest, subject to the conditions of the MIT License.

The original copyright notice and permission notice must be included in all copies or substantial portions of the software.

**Copyright © 2026 Raju Gupta**

See the [LICENSE](LICENSE) file for the complete license text.

---

**GitHub Repository:** https://github.com/Rajugupta1234185/PyNest
