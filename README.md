# Context Enrichment Service (AI Feature Retrieval)

A read-heavy, asynchronous microservice designed as a Rosetta Stone for **Senior Java/JVM Engineers** transitioning into **Python AI Engineering**.

This project implements a real-world use case—fetching and merging database profiles with real-time external API signals to feed LLM prompt-construction pipelines. It covers the **20% of Python tools, patterns, and features** that deliver **80% of the value** in modern production environments (standards up to 2026).

---

## 🏗️ Architectural Overview (Ports & Adapters)

The project follows a pragmatic version of **Clean Architecture** (Hexagonal Architecture) optimized for Python. This ensures the business logic remains pure and decoupled from frameworks (FastAPI), database engines (SQLAlchemy), and network clients (HTTPX).

```text
context-enrichment-svc/
├── Dockerfile                  # Multi-stage production build (using Rust-based uv)
├── docker-compose.yml          # Local database + service orchestration
├── pyproject.toml              # Consolidates all package & tool configs (pom.xml equivalent)
├── alembic.ini                 # Alembic migrations configuration
├── alembic/                    # Database migration version control scripts
├── tests/                      # Pytest suite
│   ├── conftest.py             # Global test fixtures (JUnit before/after equivalent)
│   ├── unit/                   # Decoupled use-case tests using AsyncMock
│   └── integration/            # In-process API tests using in-memory SQLite (aiosqlite)
└── src/
    ├── main.py                 # App entrypoint, logging config, and lifespan setup
    ├── config.py               # Typed settings loaded from environment (pydantic-settings)
    ├── domain/                 # Core domain layer (Zero external dependencies)
    │   ├── models.py           # Pydantic models (DTOs / POJOs)
    │   └── ports.py            # Interfaces (typing.Protocol)
    ├── application/            # Orchestration layer (Use Cases)
    │   └── enrichment_service.py
    ├── infrastructure/         # External adapters (SQLAlchemy, Cache, HTTPX)
    │   ├── database/           # Tables mapping & SqlUserRepository adapter
    │   ├── external/           # GitHub Client signal provider adapter
    │   └── cache.py            # In-memory TTL cache with a custom decorator
    └── presentation/           # HTTP Routing and Controller layers
        ├── routes.py           # FastAPI endpoints
        ├── dependencies.py     # Functional Dependency Injection (Depends)
        ├── middleware.py       # Observability filters (MDC logs, exception handlers)
```

---

## 🛠️ The Python 2026 Developer Toolchain

Modern Python has moved away from slow, legacy tools. This project utilizes the modern, ultra-fast Rust-based Python toolchain:

| Tool | Purpose | Java Equivalent | Description |
| :--- | :--- | :--- | :--- |
| **`uv`** | Dependency & Env Manager | Maven / Gradle | Replaces `pip`, `poetry`, and `virtualenv`. Written in Rust, it installs dependencies up to 100x faster and locks environment states reliably. |
| **`ruff`** | Linter & Formatter | Checkstyle / Spotless | Single Rust binary replacing black, flake8, and isort. Formats and checks codebase instantly. |
| **`mypy`** | Static Type Checker | Java Compiler (`javac`) | Verifies that all `Type Hints` are correct before runtime. In 2026, type-checking is non-negotiable for production Python. |
| **`pytest`** | Testing Framework | JUnit 5 / Mockito | Standard testing framework. Features `fixtures` which act as dependency injectors for test arguments. |
| **`Alembic`** | Database Migrations | Flyway / Liquibase | Tracks SQLAlchemy model changes and generates/applies versioned SQL scripts. |

---

## 🧠 Python vs. Java Rosetta Stone

To help you learn the idiomatic Python style, we have extracted deep-dive conceptual mappings and foundations into dedicated sub-documents:

*   [**Python vs. Java Rosetta Stone**](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/docs/rosetta_stone.md): A detailed, diagram-backed mapping comparing the execution models, typing systems, dependency injection, and exception handling of both runtimes.
*   [**Foundational Python Concepts & Alternatives**](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/docs/python_foundations.md): An overview of core language details (GIL, Type Hints, EAFP), the libraries chosen, and alternative implementation choices (e.g., Pydantic vs. dataclasses, HTTPX vs. Requests).

*   [**Architecture, Decisions, Patterns, and Build Order**](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/docs/building_and_patterns.md): A guide on the software engineering lifecycle of this microservice, including details on decoupling design patterns, step-by-step build phases, test design, and request observability.

---

## 🚀 Running the Project

### Prerequisites
* Docker & Docker Compose
* Python 3.11+
* `uv` (Installed automatically on macOS via `brew install uv`)

### Setup and Migrations
1. **Clone & Install Dependencies:**
   `uv` will automatically discover the project and create a local `.venv`:
   ```bash
   uv sync
   ```
2. **Start the database:**
   ```bash
   docker compose up -d db
   ```
3. **Run database migrations:**
   ```bash
   uv run alembic upgrade head
   ```
4. **Start the application:**
   ```bash
   uv run uvicorn src.main:app --reload --port 8000
   ```

### Verification Endpoints
* **Swagger API UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
* **Health Check:** `curl http://localhost:8000/health`
* **Seed Profile:**
  ```bash
  curl -X POST http://localhost:8000/v1/users \
    -H "Content-Type: application/json" \
    -d '{"id": "usr_dev", "name": "danielcm", "tier": "enterprise", "preferences": {"language": "es", "tone": "technical"}}'
  ```
* **Fetch Enriched LLM Context:**
  ```bash
  curl http://localhost:8000/v1/context/usr_dev
  ```

---

## 🧪 Testing and Quality Gates

### Run Test Suite
Integration tests utilize an in-memory SQLite database (`aiosqlite`) to test endpoints directly.
```bash
uv run pytest tests/ -v
```

### Static Analysis & Lints
```bash
# Code formatting
uv run ruff format src/ tests/

# Linter checks
uv run ruff check src/ tests/

# Type checking
uv run mypy src/
```
