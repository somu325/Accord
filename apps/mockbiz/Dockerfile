# syntax=docker/dockerfile:1
# Contract for this image (Phase 0 must satisfy it):
#   - apps/mockbiz/pyproject.toml + uv.lock exist; package `mockbiz` lives in src/mockbiz
#   - `mockbiz.main:app` is the ASGI app; GET /health returns 200
ARG PYTHON_VERSION=3.12
ARG UV_VERSION=latest

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

FROM python:${PYTHON_VERSION}-slim AS base
COPY --from=uv /uv /uvx /bin/
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:${PATH}"
WORKDIR /app

FROM base AS dev
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --all-groups --no-install-project
COPY . .
RUN uv sync --frozen --all-groups
EXPOSE 8100
CMD ["uvicorn", "mockbiz.main:app", "--host", "0.0.0.0", "--port", "8100", "--reload", "--reload-dir", "/app/src"]

FROM base AS prod
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY README.md* ./
RUN uv sync --frozen --no-dev --no-editable \
    && useradd --create-home --uid 10001 mockbiz
USER mockbiz
EXPOSE 8100
CMD ["sh", "-c", "uvicorn mockbiz.main:app --host 0.0.0.0 --port ${PORT:-8100}"]
