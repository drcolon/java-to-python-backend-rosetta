import functools
import logging
from typing import Any, Callable, TypeVar, cast

from cachetools import TTLCache

logger = logging.getLogger(__name__)

# =====================================================================
# JAVA COMPARISON: @Cacheable vs Python Decorators (Higher-Order Functions)
# In Java, `@Cacheable` is implemented using Spring AOP (Aspect-Oriented Programming)
# which dynamically generates proxies using CGLIB or JDK dynamic proxies.
# In Python, a decorator is a native language feature.
# It is simply a higher-order function that accepts a function as input and
# returns a wrapped function as output.
# No XML, no proxies, no complex reflections required.
# =====================================================================

# Generic Type Var to preserve type hints of decorated functions
F = TypeVar("F", bound=Callable[..., Any])


class InMemoryCache:
    """Simple in-memory TTL Cache Manager using cachetools.

    Using an in-process cache (instead of Redis) is optimal for high-throughput,
    low-latency read-heavy workloads where multiple instances of the service aren't
    concerned with microsecond consistency.
    """

    def __init__(self, maxsize: int = 1000, ttl_seconds: int = 60):
        # TTLCache tracks item ages and evicts expired items automatically
        self._cache: TTLCache[str, Any] = TTLCache(maxsize=maxsize, ttl=ttl_seconds)

    def get(self, key: str) -> Any:
        return self._cache.get(key)

    def set(self, key: str, value: Any) -> None:
        self._cache[key] = value

    def invalidate(self, key: str) -> None:
        if key in self._cache:
            del self._cache[key]


# Instantiate a global cache instance for our application
user_cache = InMemoryCache(maxsize=1000, ttl_seconds=60)


def cached_async(cache: InMemoryCache) -> Callable[[F], F]:
    """An async-aware decorator for caching function return values.

    Demonstrates closures, variable-length arguments (*args, **kwargs),
    and async/await orchestration.
    """

    def decorator(func: F) -> F:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Generate a cache key based on the function name and argument values.
            # *args is a tuple (varargs), **kwargs is a dictionary (named varargs).
            # We construct a simple string representation for the key.
            # Java comparison: custom key generators in @Cacheable
            key = f"{func.__name__}:{args[1:]!s:}:{sorted(kwargs.items())!s}"

            # Check the cache
            cached_value = cache.get(key)
            if cached_value is not None:
                logger.debug("Cache hit for key: %s", key)
                return cached_value

            logger.debug("Cache miss for key: %s. Fetching from source.", key)
            # Call the underlying async function.
            # In Python, `func(*args, **kwargs)` unpacks lists and dicts back into arguments.
            result = await func(*args, **kwargs)

            # Store result in cache
            cache.set(key, result)
            return result

        return cast(F, wrapper)

    return decorator
