# 🐍 Python Backend Engineering Handbook

This handbook serves as a detailed engineering guide on the foundational runtime mechanics, typing systems, frameworks, and patterns used in this microservice. It is written specifically for senior JVM/Java developers transitioning to high-throughput Python backend services.

---

## 1. The CPython Runtime & Memory Model

For JVM developers, understanding Python requires shifting from a tracing garbage collector (GC) and multi-threaded JVM threads to CPython's reference counting and single-threaded event loop.

### Reference Counting & Cycle Detection
Unlike the JVM, which periodically runs mark-and-sweep garbage collection cycles on the heap, Python manages memory primarily through **Reference Counting**:
*   Every Python object contains a header field (`ob_refcnt`) tracking how many references point to it.
*   When a reference to an object is created (e.g., assigning it to a variable, adding it to a list), `ob_refcnt` is incremented. When a reference goes out of scope, it is decremented.
*   **Immediate Deallocation:** As soon as an object's reference count drops to `0`, its memory is freed immediately. This makes memory management highly deterministic.
*   **Cyclic Garbage Collector:** To handle reference cycles (Object A references Object B, which references Object A, preventing their counts from ever reaching `0`), Python runs a background cyclical garbage collector that searches for isolated islands of cyclical references and cleans them up.

### The Global Interpreter Lock (GIL)
The GIL is a database-style mutex that prevents multiple native OS threads from executing Python bytecodes at once within a single process.
*   **Why it exists:** CPython's memory management (especially reference counting) is not thread-safe. Without the GIL, concurrent modifications to `ob_refcnt` would lead to race conditions, memory leaks, or double-free bugs.
*   **Impact on Concurrency:** Even if you spawn native threads using Python's `threading` library, only one thread can execute Python code at any millisecond. Consequently, multi-threading is ineffective for speeding up CPU-bound operations in Python.
*   **The Future (PEP 703 & Python JIT):** Recent releases (Python 3.12/3.13) introduced experimental support for **Free-Threading** (removing the GIL entirely) and a basic **JIT compiler**. However, for standard web I/O workloads, single-threaded async programming remains the optimal, standard architecture.

### Async Concurrency for Web I/O
Because web applications are generally bound by network and database latency (I/O-bound) rather than CPU speed, Python utilizes cooperative multitasking via `asyncio`.
*   Instead of allocating a heavy 1MB stack thread for each request, Python schedules thousands of lightweight coroutines on a single thread's **Event Loop**.
*   *Code Reference:* In [enrichment_service.py](../src/application/enrichment_service.py#L36-L80), when `await` is called, the coroutine yields control back to the event loop, allowing Python to handle other incoming API requests or process db results concurrently.

---

## 2. Advanced Typing & Metaprogramming

Modern Python relies on static type checkers like `mypy` to enforce correctness before code goes to production.

### Structural Typing (`typing.Protocol`)
In Java, typing is nominal: a class must explicitly implement an interface. Python supports structural typing (Static Duck Typing) via `typing.Protocol` (PEP 544).
*   Instead of declaring inheritance, you define the methods a type should have. Any class that implements those methods automatically satisfies the protocol type checks.
*   *Code Reference:* Check [ports.py](../src/domain/ports.py#L17-L35). The Use Case depends on `UserRepository` and `SignalProvider`. Any adapter (like `SqlUserRepository`) matches this protocol implicitly simply by defining the identical async methods.

### Generics & Type Variables (`TypeVar`)
Just as Java uses Generics (e.g., `<T>`), Python uses `TypeVar` to represent generic types, ensuring type safety in utility functions and decorators.
*   *Code Reference:* In [cache.py](../src/infrastructure/cache.py#L19-L21), we define a TypeVar `F = TypeVar("F", bound=Callable[..., Any])`. This tells the static type checker that our cache decorator returns a callable with the exact same argument types and return type as the function it wraps, preventing type-information loss.

### Annotated Types
Python supports type metadata via `typing.Annotated`. This allows library authors to attach behavior or validation to a type declaration.
*   In **FastAPI**, it is used to declare dependency injections or path parameters directly inside signatures: `def route(user_id: Annotated[str, Depends(get_user_repo)])`.
*   In **Pydantic**, it is used to declare limits: `Annotated[str, Field(max_length=10)]`.

---

## 3. Pydantic Engine Internal Mechanics

Pydantic handles serialization, deserialization, and runtime schema validation. Its core parsing engine is written in Rust, making it extremely fast.

### Type Coercion vs. Type Cast
Unlike traditional Java libraries that throw class-cast exceptions if input JSON formats do not perfectly match type declarations, Pydantic performs **Type Coercion**:
*   If a field is declared as `datetime` and the input is `"2026-07-05T12:00:00Z"`, Pydantic parses the string and instantiates a native Python `datetime` object.
*   If a field is declared as `int` and the input is `"42"`, Pydantic coerces it to `42`.
*   If type coercion is impossible (e.g., parsing `"hello"` to an integer), Pydantic raises a detailed `ValidationError`.

### Settings Validation
We use `pydantic-settings` to manage configuration. It loads variables from the environment or a `.env` file, enforces validation, and coerces types.
*   *Code Reference:* [config.py](../src/config.py#L14-L28). If you define `DATABASE_URL` in your environment, it overrides the default, validating it at startup. If you try to run the app with an invalid type (e.g., a string instead of an integer for `CACHE_TTL_SECONDS`), the application fails fast at startup.

---

## 4. Async ORM & Database Lifecycles (SQLAlchemy vs. Hibernate)

JVM developers are accustomed to JPA/Hibernate, where transaction boundaries are managed using `@Transactional` and Hibernate handles dirty checking and lazy loading. Python's async database pattern is vastly different.

### Thread-Local vs. Request-Scoped Session
*   **Java (Spring/Hibernate):** Typically binds the database connection session to the current thread using `ThreadLocal`.
*   **Python (SQLAlchemy Async):** Binds the database session (`AsyncSession`) to the async context task. Since multiple requests share the same physical OS thread under `asyncio`, thread-local storage is unsafe. FastAPI resolves sessions per request using dependencies.
*   *Code Reference:* [session.py](../src/infrastructure/database/session.py). We yield an `AsyncSession` that is automatically closed after the request completes.

### Why Lazy Loading is Disabled in Async Python
In Hibernate, accessing an un-fetched relationship (e.g., `user.getPosts()`) triggers a database query automatically behind the scenes (Lazy Loading).
*   **The Async Constraint:** In async Python, database calls *must* be awaited: `await session.execute(...)`.
*   Property access in Python (like `user.posts`) is synchronous; you cannot write `await user.posts` because properties do not support async hooks.
*   If lazy loading were enabled, accessing `user.posts` would attempt to perform blocking synchronous database I/O, which freezes the entire single-threaded event loop, stalling all active request threads.
*   **The MissingGreenlet Error:** To prevent event loop freezes, SQLAlchemy explicitly blocks synchronous lazy loading in async mode, raising a `sqlalchemy.exc.MissingGreenlet` error.
*   **Best Practice:** You must explicitly load relationships up front using joined load strategies (e.g., `selectinload` or `joinedload`) or fetch them manually through explicit database queries.

---

## 5. Decorators and Metaprogramming (The Cache Decorator)

Decorators are Python's implementation of Aspect-Oriented Programming (AOP), matching Spring's `@Cacheable`. However, instead of dynamic proxy generation (CGLIB) at runtime, Python decorators are simple Higher-Order Functions.

### How Decorators Work under the Hood
A decorator takes a function as an argument, defines a wrapper closure, and returns the wrapper.
When you write:
```python
@cached_async(user_cache)
async def get_by_id(self, user_id: str): ...
```
Python compiles it as:
```python
get_by_id = cached_async(user_cache)(get_by_id)
```

### Detailed Breakdown of the caching decorator
*Code Reference:* Let's trace [cache.py](../src/infrastructure/cache.py#L50-L83) step-by-step:

```python
def cached_async(cache: InMemoryCache) -> Callable[[F], F]:
    def decorator(func: F) -> F:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
```
1.  `cached_async` is a factory function. It accepts the cache configuration and returns a `decorator`.
2.  `decorator` accepts the target function `func` (e.g., `get_by_id`).
3.  `@functools.wraps(func)` is a helper that copies metadata (docstrings, function names, type annotations) from `func` to the wrapper function. Without it, the function name would report as `"wrapper"` instead of `"get_by_id"`, breaking logger contexts.
4.  `*args` gathers positional arguments into a tuple. `**kwargs` gathers keyword arguments into a dictionary.
5.  **Key Generation:** We build a cache key using the function's name and arguments:
    ```python
    key = f"{func.__name__}:{args[1:]!s:}:{sorted(kwargs.items())!s}"
    ```
    *(Note: `args[1:]` skips the first argument, which represents the instance pointer `self` in classes).*
6.  **Interception:** We check the cache. If found, we return the cached value. If not, we run `await func(*args, **kwargs)`, storing the result before returning it.

---

## 6. FastAPI Functional Dependency Injection

Spring uses reflection-based classpath scanning to build a global container of singletons. FastAPI uses request-scoped dependency injection resolved at runtime.

### Directed Acyclic Graph (DAG) Resolution
When a route is called, FastAPI inspects the endpoint's path parameters and signature arguments annotated with `Depends(dependency_callable)`.
*   FastAPI builds a dependency graph, resolves shared dependencies, and injects them.
*   If multiple classes in the signature depend on the database session (`get_db_session`), FastAPI resolves `get_db_session` exactly *once* and injects the same database transaction instance into all dependencies for that request.

### Setup and Cleanup with `yield`
FastAPI handles resource lifespans using Python generators (`yield`).
```python
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
```
1.  **Before Request:** FastAPI executes the code up to the `yield` statement (opening the session).
2.  **Request Execution:** The resolved session is injected, and the route controller runs.
3.  **After Request:** Once the HTTP response is formulated, FastAPI resumes execution of the generator *after* the `yield`, triggering the context manager block which closes the connection pool session safely.

---

## 7. Alternative Architectures

When constructing backend systems, you must make trade-offs on dependencies and libraries:

### DTOs: Pydantic vs. Standard Dataclasses
*   **Dataclasses (`dataclasses.dataclass`):** Built into the standard library. Lightweight and fast. However, they lack runtime type validation and serialization methods out-of-the-box. Use them for internal data-structures (like configuration parameters) where inputs are trusted.
*   **Pydantic:** Performs runtime data coercion, validation, and JSON serialization. Ideal for entry-points (API Request/Response schemas) where inputs are untrusted and must be verified.

### Frameworks: FastAPI vs. Django Monolith
*   **Django:** Great for monolithic databases. Includes built-in admin panels, forms, and ORM. However, its ORM is historically synchronous and thread-bound, which struggles with concurrent async I/O-bound integrations (like calling external APIs).
*   **FastAPI:** Built for cloud-native microservices. It is thin, fast, and async-first, making it ideal for high-throughput gateway routing.

### HTTP Clients: HTTPX vs. Requests
*   **Requests:** Simple but synchronous. If you call `requests.get()` inside an async coroutine, it blocks the entire OS thread executing the event loop. The server will freeze and handle requests one-at-a-time.
*   **HTTPX:** Standard async HTTP client library. Supports identical syntax to `requests` but runs asynchronously (`await httpx.get()`), yielding control back to the event loop during network waits.
