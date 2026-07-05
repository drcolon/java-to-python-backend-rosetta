# 🧠 Python vs. Java Rosetta Stone

This document provides a deep architectural comparison between Python and Java, tailored for senior JVM engineers transitioning to modern Python. It explains *how* and *why* Python's design choices differ, utilizing code examples, execution flow diagrams, and links directly to the codebase.

---

## 1. Concurrency: `asyncio` Event Loop vs. JVM Threads

### The JVM Threading Model (Traditional)
Traditionally, Spring Boot and other JVM frameworks assign **one OS Thread per Request**. Concurrency is preemptive and managed by the OS kernel. 
*   **Drawback:** High memory footprint (~1MB per thread stack size) and expensive context switches.
*   **JVM Mitigation:** Virtual Threads (Project Loom) solve the thread-overhead issue, but block scheduling is still managed at the runtime level.

### The Python `asyncio` Model (Cooperative Multitasking)
Python uses a single-threaded **Event Loop** running on a single thread. Concurrency is cooperative: functions explicitly *yield* control (using `await`) when waiting for I/O.
*   **Why the GIL matters:** The Global Interpreter Lock (GIL) prevents multiple CPU cores from executing Python bytecode simultaneously in the same process. Thus, OS multi-threading provides no performance boost for CPU-bound tasks. For I/O-bound tasks, the event loop provides massive scalability.

### Concurrency Flow Comparison

```mermaid
sequenceDiagram
    autonumber
    actor Requestor
    participant EventLoop as Asyncio Event Loop
    participant DB as PostgreSQL
    participant GH as GitHub API

    Requestor->>EventLoop: GET /v1/context/usr_dev
    activate EventLoop
    Note over EventLoop: Starts "get_enriched_context" Task
    EventLoop->>DB: await get_by_id(usr_dev)
    Note over EventLoop: DB I/O blocks; Event Loop switches to other tasks
    DB-->>EventLoop: Return UserProfile
    EventLoop->>GH: await fetch_signals(username)
    Note over EventLoop: GitHub I/O blocks; Event Loop processes other tasks
    GH-->>EventLoop: Return ExternalSignals
    EventLoop->>Requestor: Return EnrichedContext (200 OK)
    deactivate EventLoop
```

### In-Code Comparison
Instead of Spring Boot's multi-threaded execution or `CompletableFuture.allOf()`, Python uses `async/await` and task scheduling.

*   **Java (CompletableFuture):**
    ```java
    CompletableFuture<UserProfile> userFuture = CompletableFuture.supplyAsync(() -> userRepo.findById(userId), executor);
    CompletableFuture<ExternalSignals> signalsFuture = CompletableFuture.supplyAsync(() -> signalProvider.fetch(username), executor);
    CompletableFuture.allOf(userFuture, signalsFuture).join();
    ```
*   **Python:**
    See [enrichment_service.py:L45-71](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/src/application/enrichment_service.py#L45-L71) for the actual implementation using `await` and exception handling for graceful degradation of external signals without blocking the thread pool.

---

## 2. Typing: Structural (Protocols) vs. Nominal (Interfaces)

### Nominal Typing (Java)
In Java, types are bound by their *names*. Class `SqlUserRepository` must explicitly declare that it `implements UserRepository`.
```java
public interface UserRepository { ... }
public class SqlUserRepository implements UserRepository { ... }
```

### Structural Typing / Static Duck Typing (Python)
Python embraces "Duck Typing" ("if it walks like a duck, and quacks like a duck, it's a duck"). PEP 544 introduced `typing.Protocol`, enabling *static* type checking for structural typing.
*   No `implements` keyword is used.
*   If a class implements all methods defined in a `Protocol` with matching signatures, it *implicitly* implements the interface.

### In-Code Comparison
*   **The Interface (Protocol):** 
    Defined in [ports.py:L17-29](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/src/domain/ports.py#L17-L29) using `@runtime_checkable` and `Protocol`.
*   **The Implementation (Adapter):** 
    Defined in `src/infrastructure/database/user_repository.py`. Notice how there is no reference to `UserRepository` in the class declaration:
    ```python
    class SqlUserRepository:
        def __init__(self, session: AsyncSession):
            self.session = session
        
        async def get_by_id(self, user_id: str) -> Optional[UserProfile]:
            # ... database code ...
    ```

---

## 3. Dependency Injection: FastAPI `Depends` vs. Spring IoC

### Spring IoC Container
Spring scans the classpath (`@Component`, `@Autowired`), registers singletons in the ApplicationContext, and performs constructor/field injection via reflection at startup.

### FastAPI Dependencies
FastAPI resolves dependencies **per request** using functional dependencies declared with `Depends()`. 
*   It builds a dependency graph dynamically for each endpoint call.
*   It facilitates request-scoped lifespans (e.g., automatically opening and closing database sessions).

```mermaid
graph TD
    Endpoint["GET /v1/context/{user_id}"] --> |Depends| UC["get_enrichment_use_case"]
    UC --> |Depends| Repo["get_user_repository"]
    UC --> |Depends| Prov["get_signal_provider"]
    Repo --> |Depends| Session["get_db_session"]
    Prov --> |Depends| Client["get_github_client"]
```

### In-Code Comparison
Compare Spring constructor injection to FastAPI functional wiring:
*   **DI Declaration:** Configured dynamically in [dependencies.py:L47-52](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/src/presentation/dependencies.py#L47-L52), injecting the database session and HTTP client directly into the core Use Case layer.
*   **Endpoint Usage:** Wire it up directly in the routing controller (e.g., `src/presentation/routes.py`):
    ```python
    @router.get("/context/{user_id}")
    async def get_context(
        user_id: str,
        use_case: ContextEnrichmentUseCase = Depends(get_enrichment_use_case)
    ):
        return await use_case.get_enriched_context(user_id)
    ```

---

## 4. Exceptions: Checked vs. Unchecked (Runtime)

### Java Exceptions
Java enforces Checked Exceptions (extending `Exception`) which must be declared in method signatures (`throws MyException`) and caught by calling code.

### Python Exceptions
Python has **no checked exceptions**. All exceptions are unchecked (inheriting from `Exception` or `BaseException`). Signatures are kept clean.
*   This shifts responsibility to the developer to document and catch potential exceptions.
*   **Idiom:** EAFP (Easier to Ask Forgiveness than Permission). Instead of checking if a key exists in a dictionary, we access it directly inside a `try/except` block.

### In-Code Comparison
*   **Defining Domain Exceptions:** We subclass standard `Exception` without signature pollution. See [enrichment_service.py:L17-20](file:///Users/danielcm/Documents/leraning/python-swe/context-enrichment-svc/src/application/enrichment_service.py#L17-L20).
*   **Mapping to HTTP Status Codes:** In Spring, you'd use `@ControllerAdvice` or `@ExceptionHandler`. In FastAPI, we catch the domain exception in middleware or an exception handler to translate it to HTTP 404:
    ```python
    @app.exception_handler(UserNotFoundError)
    async def user_not_found_handler(request: Request, exc: UserNotFoundError):
        return JSONResponse(status_code=404, content={"message": str(exc)})
    ```
