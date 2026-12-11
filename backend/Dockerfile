# The API image for docker-compose.prod.yml (DESIGN 11.3). Build context: backend/.
# Runtime dependencies only, from uv.lock; runs as a non-root user.
FROM python:3.12-slim

# uv pinned to the version that wrote uv.lock (copied from its official image)
COPY --from=ghcr.io/astral-sh/uv:0.12.18 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first: this layer is reused until uv.lock changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY alembic.ini ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable

RUN useradd --system --uid 10001 --no-create-home fanchive
USER fanchive

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# --proxy-headers is not set yet: per-IP rate limiting (2b-3) decides which proxy to trust.
CMD ["fanchive", "serve", "--host", "0.0.0.0", "--port", "8000"]
