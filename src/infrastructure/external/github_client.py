import logging

import httpx

from src.domain.models import ExternalSignals

logger = logging.getLogger(__name__)

# =====================================================================
# JAVA COMPARISON: HttpClient / WebClient vs httpx.AsyncClient
# In Java Spring Webflux, you'd use a non-blocking `WebClient` to query APIs.
# In Python, we use `httpx.AsyncClient`.
# A major difference: Python's `httpx` requires using `async with` context manager
# to ensure connections (sockets) are closed properly, or reusing a client instance.
# We will inject the `AsyncClient` instance to share connection pools,
# similar to sharing a WebClient Bean in Spring.
# =====================================================================


class GitHubSignalProvider:
    """Fetches real-time signals from GitHub's public API.

    This acts as our External Service client.
    """

    def __init__(
        self, client: httpx.AsyncClient, base_url: str = "https://api.github.com"
    ):
        self.client = client
        self.base_url = base_url

    async def fetch_signals(self, username: str) -> ExternalSignals:
        """Fetches a user's recent repositories and extracts the dominant languages as 'trending_topics'."""
        url = f"{self.base_url}/users/{username}/repos"
        params: dict[str, str | int] = {"sort": "updated", "per_page": 5}

        # In a real microservice, we MUST configure timeouts to prevent blocking.
        # This is equivalent to setting connection/read timeouts on HttpClient.
        # Under the hood, this suspends execution of this coroutine (`await`),
        # allowing Python's Event Loop to handle other requests while waiting for network I/O.
        try:
            logger.info("Calling GitHub API for user: %s", username)
            response = await self.client.get(
                url,
                params=params,
                timeout=httpx.Timeout(5.0),  # 5 seconds connection/read timeout
                headers={
                    "User-Agent": "context-enrichment-svc/1.0"
                },  # GitHub requires a User-Agent header
            )

            # Raise an exception for 4xx/5xx status codes (Java's response.retrieve().onStatus(...) equivalent)
            response.raise_for_status()

            repos_data = response.json()

            # =====================================================================
            # PYTHON PARADIGM: EAFP (Easier to Ask Forgiveness than Permission)
            # In Java, we'd check if `repos_data` is null, if it's an instance of List,
            # and verify every object map contains keys before accessing (LBYL - Look Before You Leap).
            # In Python, we try to run the code assuming the structure is correct,
            # and catch errors if it fails (EAFP). This is cleaner and faster in Python.
            # =====================================================================
            try:
                # Extract distinct languages using a set comprehension (FP concept + native Set collections)
                # Collections check: `repo.get("language")` returns None if missing or is null.
                # Truthiness check: `if lang` checks that the language is not None or empty string.
                languages = {
                    repo["language"] for repo in repos_data if repo.get("language")
                }

                # Convert set back to list for JSON serialization
                return ExternalSignals(source="github", trending_topics=list(languages))
            except (KeyError, TypeError) as parse_err:
                # Catch specific parsing errors if the API structure changed unexpectedly
                logger.error(
                    "Failed to parse GitHub response for user %s: %s",
                    username,
                    str(parse_err),
                )
                # Fall back to empty signals instead of breaking the entire app (graceful degradation)
                return ExternalSignals(source="github", trending_topics=[])

        except httpx.HTTPStatusError as http_err:
            # Handle status errors (e.g. 404 Not Found, 403 Rate Limited)
            logger.warning(
                "GitHub API returned status error %s for user %s",
                http_err.response.status_code,
                username,
            )
            return ExternalSignals(source="github", trending_topics=[])
        except httpx.RequestError as req_err:
            # Handle connection errors / timeouts
            logger.warning(
                "GitHub API request failed for user %s: %s", username, str(req_err)
            )
            return ExternalSignals(source="github", trending_topics=[])
