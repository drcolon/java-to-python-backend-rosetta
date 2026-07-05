# =====================================================================
# STAGE 1: BUILD STAGE
# In Spring Boot/Java, you'd use a Maven/Gradle builder image to build a JAR.
# In Python, we use the official `uv` image to create a virtual environment 
# and install all dependencies in a containerized build environment.
# =====================================================================
FROM astral-sh/uv:python3.11-alpine AS builder

WORKDIR /app

# Enable bytecode compilation to make module imports faster at startup
ENV UV_COMPILE_BYTECODE=1

# Copy project metadata files to cache dependency installation step
COPY pyproject.toml uv.lock ./

# Install dependencies into /app/.venv without copying code first (layer caching)
RUN uv sync --frozen --no-dev --no-install-project

# =====================================================================
# STAGE 2: RUNTIME STAGE
# We copy only the pre-compiled `.venv` and source code into a slim 
# runtime image. This results in small, secure production images (~120MB)
# containing no build/compilation tools.
# =====================================================================
FROM python:3.11-slim AS runner

WORKDIR /app

# Add virtualenv bin directory to PATH so we don't have to activate it explicitly
ENV PATH="/app/.venv/bin:$PATH"
# Prevent Python from writing .pyc files to disk (reduces container size/writes)
ENV PYTHONDONTWRITEBYTECODE=1
# Force stdout/stderr streams to be unbuffered (ensures logs appear instantly in docker logs)
ENV PYTHONUNBUFFERED=1

# Copy the virtual environment from builder stage
COPY --from=builder /app/.venv /app/.venv

# Copy migration configuration and source code
COPY alembic.ini ./
COPY alembic/ ./alembic/
COPY src/ ./src/

# Expose HTTP port
EXPOSE 8000

# Start app using Uvicorn
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
