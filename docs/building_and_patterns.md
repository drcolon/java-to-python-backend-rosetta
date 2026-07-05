# 🏗️ Architecture, Decisions, Patterns, and Build Order

This document details the step-by-step lifecycle of building this microservice, explains key architectural decisions taken, and highlights production-grade Python design patterns and best practices.

---

## 1. Architectural Decisions Taken

### Clean Architecture (Hexagonal / Ports & Adapters)
We structured the codebase to achieve a strict separation of concerns, isolating core business logic from framework and infrastructure detail:

```text
  ┌─────────────────────────────────────────────────────────┐
  │ Presentation (FastAPI Routes / DI)                      │
  │   └── ┌─────────────────────────────────────────────┐   │
  │       │ Application (Use Cases Orchestration)       │   │
  │       │   └── ┌─────────────────────────────────┐   │   │
  │       │       │ Domain (Entities & Ports)       │   │   │
  │       │       └─────────────────────────────────┘   │   │
  │       └─────────────────────────────────────────────┘   │
  └─────────────────────────────────────────────────────────┘
        │                                             │
        ▼ (Implements Ports)                          ▼ (Implements Ports)
  ┌──────────────────────────┐                  ┌──────────────────────────┐
  │ Infrastructure (Database)│                  │ Infrastructure (Client)  │
  └──────────────────────────┘                  └──────────────────────────┘
```

*   **Rationale:** Changing databases or changing presentation frameworks (e.g., migrating from FastAPI to Litestar) should never require modifying core business logic.
*   **Separation of Models:**
    *   **Domain Models:** Defined in [models.py](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/src/domain/models.py) as pure Pydantic models. They contain validation rules and have *zero* database logic.
    *   **Database Entities:** Defined in the infrastructure layer (`src/infrastructure/database/models.py`). They are SQLAlchemy ORM classes that map PostgreSQL tables.
    *   *Why?* Mixing ORM features inside domain objects pollutes the core layer with database-specific details like lazy-loading, foreign key structures, and session states.

---

## 2. Step-by-Step Build Order

When building an enterprise-grade Python backend service, construct it from the inside out:

### Phase 1: Domain Definition (No Dependencies)
1.  **Define Entities:** Write pure data models representing domain concepts using type hints.
2.  **Define Ports:** Establish Interfaces (Protocols) that represent contracts for database repository access and external APIs.
    *   *Code Reference:* [ports.py](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/src/domain/ports.py) establishes the contracts that application use cases depend on.

### Phase 2: Core Orchestration (Use Cases)
1.  **Implement Application Logic:** Write the orchestrator class (e.g., `ContextEnrichmentUseCase`) that consumes dependencies conforming to the ports.
2.  *Code Reference:* [enrichment_service.py:L23-35](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/src/application/enrichment_service.py#L23-L35).

### Phase 3: Infrastructure Adapters (Concrete Implementations)
1.  **Implement Repositories:** Write the repository concrete classes mapping the database driver (SQLAlchemy) to the repository ports.
2.  **Implement Gateways:** Write HTTP or gRPC client adapters (HTTPX client mapping to external ports).
3.  **Implement Cache/Cross-cutting Concerns:** Add utility adapters (like cache decorators).

### Phase 4: Presentation & Dependency Injection
1.  **Initialize Application Settings:** Setup configuration management.
2.  **Write API Endpoints:** Create routing controllers defining paths, HTTP methods, and input schemas.
3.  **Construct Dependency Graph:** Map the concrete adapters to the ports inside routing dependencies using FastAPI's dependency injection container.
    *   *Code Reference:* [dependencies.py](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/src/presentation/dependencies.py).

---

## 3. Good Practices & Patterns

### A. Configuration Management (12-Factor App)
*   **Pattern:** Type-safe settings loaded from environment variables using Pydantic Settings.
*   **Best Practice:** Define defaults in code, load overrides from a `.env` file for local development, and inject overrides via environment variables in production.
*   *Code Reference:* [config.py](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/src/config.py) automatically validates environment types (e.g., converting a port string into an integer) and filters out unused settings.

### B. Observability (Structured Logging & MDC)
*   **Pattern:** Request ID correlation combined with Structured Logging.
*   **Best Practice:** Generate a unique Request ID for every incoming request. Bind this ID to a thread-local/coroutine-local context variable (MDC) so that all subsequent application logs automatically trace back to that specific request.
*   *Code Reference:* [middleware.py:L23-57](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/src/presentation/middleware.py#L23-L57) shows a FastAPI servlet-style filter that injects the trace ID and logs the processing time.

### C. Graceful Degradation (Resilience Pattern)
*   **Pattern:** Circuit-breaker-like graceful fallback for external integrations.
*   **Best Practice:** Do not let external API issues crash the entire service request. Wrap external client calls in safety blocks and degrade response elements gracefully.
*   *Code Reference:* [enrichment_service.py:L58-70](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/src/application/enrichment_service.py#L58-L70) wraps the GitHub Signal call, catches any connection errors, logs the issue, and yields a fallback empty state rather than raising an HTTP 500 error.

### D. Testing Strategy
Our testing is divided into two primary tiers:
1.  **Isolated Unit Tests:** Use `AsyncMock` to isolate the orchestrator logic from database sessions or network clients. Fast execution.
2.  **Integration (In-Process API Tests):** Run the complete FastAPI app using an async SQLite instance (`aiosqlite`). This simulates actual database sessions and endpoints in-process without requiring a live PostgreSQL instance.
    *   *Test Reference:* Look at `tests/conftest.py` to see the setup of async sqlite sessions and the test client engine.
