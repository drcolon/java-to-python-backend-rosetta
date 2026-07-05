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

---

## 8. Data Types, Collections & Dates

Transitioning from Java's strong typing to Python's dynamic (but optionally hinted) type system requires understanding the built-in primitives and structures.

### Data Types
*   **Integers (`int`):** Unlike Java's 32-bit `int` or 64-bit `long`, Python 3's `int` has **arbitrary precision**. It automatically scales to hold as large a number as memory permits.
*   **Floats (`float`):** Equivalent to Java's `double` (IEEE 754 double precision).
*   **Strings (`str`):** Strings are immutable (like Java). Modern Python heavily uses **f-strings** for interpolation, which are faster and more readable than `String.format()`.
    ```python
    user_id = 42
    print(f"Fetching profile for user: {user_id}")
    ```

### Collections
*   **Lists (`list`):** Equivalent to Java's `ArrayList`. Dynamically sized arrays.
    ```python
    items: list[str] = ["apple", "banana"]
    items.append("cherry")
    ```
*   **Dictionaries (`dict`):** Equivalent to Java's `HashMap` or `LinkedHashMap` (since Python 3.7, dicts preserve insertion order).
    ```python
    user_map: dict[str, int] = {"alice": 1, "bob": 2}
    ```
*   **Sets (`set`):** Equivalent to `HashSet`. Useful for O(1) membership testing and deduplication.
    ```python
    unique_ids: set[int] = {1, 2, 2, 3} # Evaluates to {1, 2, 3}
    ```
*   **Tuples (`tuple`):** Immutable sequences. Often used for returning multiple values from a function, replacing the need for simple DTO classes.
    ```python
    def get_coordinates() -> tuple[float, float]:
        return 40.7128, -74.0060
    
    lat, lng = get_coordinates() # Unpacking
    ```

### Dates and Times (`datetime`)
Python's standard `datetime` module is the equivalent of `java.time`.
*   **Timezone Awareness:** By default, `datetime.now()` is "naive" (lacks timezone info). Always use timezone-aware dates in backend systems using `datetime.now(timezone.utc)`.
*   **ISO Formatting:**
    ```python
    from datetime import datetime, timezone
    
    now = datetime.now(timezone.utc)
    iso_str = now.isoformat() # "2026-07-05T12:00:00+00:00"
    parsed = datetime.fromisoformat(iso_str)
    ```

---

## 9. Exception Handling & Error Management

### EAFP vs. LBYL
Java often favors **LBYL** (Look Before You Leap): checking if a file exists before opening it.
Python strongly favors **EAFP** (Easier to Ask for Forgiveness than Permission): just try to open the file and catch the exception if it fails. It's faster and avoids race conditions.

```python
# Pythonic EAFP
try:
    value = my_dict["key"]
except KeyError:
    value = "default_value"
```

### Try / Except / Else / Finally
Python offers an `else` block in exception handling, which runs *only* if no exception was raised.
```python
try:
    result = perform_risky_operation()
except ValueError as e:
    logger.error(f"Validation failed: {e}")
else:
    # Runs only if no exception occurred. 
    # Better than putting this inside the try block, 
    # as it limits the scope of what we are catching.
    logger.info("Operation successful")
finally:
    # Always runs (like Java)
    cleanup_resources()
```

### Exception Chaining
Like Java's `new RuntimeException("msg", cause)`, Python uses `raise ... from ...` to chain exceptions while preserving tracebacks.
```python
try:
    1 / 0
except ZeroDivisionError as e:
    raise ValueError("Invalid mathematical operation") from e
```

### Context Managers (`with`)
The `with` statement is the equivalent of Java's `try-with-resources`. It ensures `__enter__` and `__exit__` magic methods are called, guaranteeing resource cleanup even if exceptions occur.
*   *Code Reference:* [session.py](../src/infrastructure/database/session.py) utilizes `async with` for database connections.

---

## 10. I/O, Files, and Networking

### File Handling with `pathlib`
Modern Python uses `pathlib` for object-oriented path manipulations instead of the older `os.path`.
```python
from pathlib import Path

# Create path object
file_path = Path("/tmp/data.txt")

# Write to file (synchronously)
file_path.write_text("Hello, World!")

# Safely read with Context Manager
with file_path.open("r") as f:
    content = f.read()
```

### Networking (`httpx`)
While `urllib` is built-in, `httpx` is the standard third-party library for HTTP requests in 2026, offering both synchronous and asynchronous clients (equivalent to Java 11+ `HttpClient`).
*   *Code Reference:* [github_client.py](../src/infrastructure/external/github_client.py#L18-L23) uses `httpx.AsyncClient` within an `async with` block for efficient connection pooling.

---

## 11. Concurrency: Threading, Multiprocessing, and Async

Java developers are used to spinning up OS threads for concurrent tasks. In Python, you must choose the right concurrency model based on the workload constraint (CPU vs. I/O).

1.  **`asyncio` (I/O Bound, Single Thread):**
    *   **Use case:** Network calls, database queries, file reading.
    *   **How it works:** Single OS thread, event loop switches context when it hits an `await`.
    *   **Java equivalent:** WebFlux / Project Reactor.
    *   **Example:** `await asyncio.gather(fetch_user(), fetch_orders())` runs both concurrently on one thread.

2.  **`threading` (I/O Bound, Multiple Threads):**
    *   **Use case:** Blocking legacy libraries (e.g., standard `requests`) that don't support `async/await`.
    *   **Caveat:** The GIL prevents multiple threads from executing Python code simultaneously. It only yields during blocking C-level I/O. 

3.  **`multiprocessing` (CPU Bound):**
    *   **Use case:** Heavy math, image processing, machine learning inference.
    *   **How it works:** Spawns entirely new OS processes. Each process gets its own memory space and its own GIL.
    *   **Java equivalent:** Not directly analogous to Threads; closer to spawning separate JVM workers.

---

## 12. Object-Oriented Programming (OOP)

Python's object system is highly dynamic compared to Java's rigid, compiled structures.

### Magic Methods (Dunder Methods)
Instead of overriding inherited methods from `Object` like `toString()` or `equals()`, Python uses "Double Underscore" methods.
*   `__init__(self)`: Constructor.
*   `__str__(self)`: Equivalent to `toString()`. Used for readable output.
*   `__repr__(self)`: Used for debugging, ideally returning a string that could recreate the object.
*   `__eq__(self, other)`: Equivalent to `equals()`. Overrides the `==` operator.

### `classmethod` and `staticmethod`
*   **`@classmethod`:** Receives the class itself (`cls`) as the first argument instead of the instance (`self`). Excellent for alternative constructors (like `Factory.create(...)`).
*   **`@staticmethod`:** Receives neither `self` nor `cls`. Similar to Java's `public static` methods.

```python
class User:
    def __init__(self, name: str):
        self.name = name

    @classmethod
    def from_dict(cls, data: dict) -> "User":
        return cls(name=data["name"])
```

### Multiple Inheritance & MRO
Unlike Java (which only allows multiple interface implementation), Python allows multiple class inheritance. Method conflicts are resolved using the **Method Resolution Order (MRO)**, tracing the graph from left-to-right, depth-first.

---

## 13. Functional Programming

Python treats functions as first-class citizens: they can be passed as arguments, returned from other functions, and assigned to variables.

### First-Class Functions & Lambdas
```python
def add(a: int, b: int) -> int: return a + b

# Assigning to a variable
operation = add
print(operation(2, 3)) # 5

# Lambdas (Anonymous functions)
multiply = lambda x, y: x * y
```

### Map, Filter, and Comprehensions
While Python supports `map` and `filter`, **Comprehensions** are the more "Pythonic" equivalent to Java Streams.

```python
numbers = [1, 2, 3, 4, 5]

# Java Stream equivalent: numbers.stream().filter(n -> n % 2 != 0).map(n -> n * n).collect(Collectors.toList())
# Pythonic List Comprehension:
squares_of_odds = [n * n for n in numbers if n % 2 != 0]

# Dictionary Comprehension
squared_dict = {n: n * n for n in numbers}
```

---

## 14. Software Patterns in Python

Because Python has first-class functions and dynamic typing, many GoF (Gang of Four) patterns are much simpler than their Java equivalents.

### 1. Strategy Pattern
Instead of defining an interface and multiple implementing classes, you can simply pass functions.
```python
from typing import Callable

# The "Strategy" is just a Callable signature
DiscountStrategy = Callable[[float], float]

def no_discount(price: float) -> float: return price
def half_off(price: float) -> float: return price * 0.5

class ShoppingCart:
    def __init__(self, strategy: DiscountStrategy):
        self.strategy = strategy

    def checkout(self, amount: float) -> float:
        return self.strategy(amount)

cart = ShoppingCart(half_off)
```

### 2. Factory Pattern
Factories can be implemented using a simple dictionary registry mapping enums/strings to classes or functions.
```python
class PDFParser: pass
class CSVParser: pass

PARSER_REGISTRY = {
    "pdf": PDFParser,
    "csv": CSVParser
}

def get_parser(file_type: str):
    parser_class = PARSER_REGISTRY.get(file_type)
    if not parser_class:
        raise ValueError(f"Unknown type: {file_type}")
    return parser_class()
```

### 3. Observer Pattern
Can be built simply using lists of callables.
```python
class EventDispatcher:
    def __init__(self):
        self._listeners = []

    def subscribe(self, listener: Callable[[str], None]):
        self._listeners.append(listener)

    def dispatch(self, event: str):
        for listener in self._listeners:
            listener(event)
```

---

## 15. Debugging and Memory Profiling

### Debugging with `pdb`
Python's built-in debugger. You can drop into a REPL anywhere in your execution.
```python
import pdb; pdb.set_trace()
# Or in Python 3.7+:
breakpoint()
```
This pauses execution and provides an interactive terminal to inspect variables.

### Memory Management & Leaks
Even with Reference Counting, Python can leak memory if there are lingering references (like appending to a global list indefinitely).
*   **`sys.getsizeof(obj)`:** Checks the byte-size of an object.
*   **`tracemalloc`:** Built-in module to trace memory allocations, incredibly useful for finding where memory is being consumed in a long-running process.
*   **`gc`:** The `gc` module allows manual interaction with the cyclical garbage collector (e.g., `gc.collect()`).
