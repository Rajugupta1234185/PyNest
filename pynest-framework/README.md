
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
