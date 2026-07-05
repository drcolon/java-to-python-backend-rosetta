from pydantic_settings import BaseSettings, SettingsConfigDict

# =====================================================================
# JAVA COMPARISON: @ConfigurationProperties vs Pydantic BaseSettings
# In Spring, properties are loaded using `@Value` or `@ConfigurationProperties`
# from application.yml or environment variables, often requiring type conversions.
# In Python, `pydantic-settings` validates and parses environment variables
# directly into a typed class.
# It supports type coercion (e.g., "60" string in env -> `60` integer).
# It enforces 12-factor application standards (configuration via environment).
# =====================================================================


class Settings(BaseSettings):
    # Field definitions with types and default values.
    # If DATABASE_URL is set in environment, it overrides the default.
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres"
    GITHUB_API_URL: str = "https://api.github.com"
    CACHE_TTL_SECONDS: int = 60
    LOG_LEVEL: str = "INFO"

    # Configuration metadata for the settings class.
    # `.env` files are supported out of the box (similar to dotenv in node/spring-local).
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # Ignore extra env variables not declared in the class
    )


# Instantiate singleton config object
settings = Settings()
