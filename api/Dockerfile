# Veylith API and scan worker. Owner: Dev A.
# Used for local runs (when Python can't run on the host) and for deployment on Render.
#   docker build -t veylith-api api
#   docker run --env-file api/.env -p 8000:8000 veylith-api
FROM python:3.12-slim

RUN pip install --no-cache-dir "uv>=0.11,<0.12"

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

# Dependencies first, so code changes don't reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app

# Run as an unprivileged user: the worker handles untrusted repository archives.
RUN useradd --create-home --uid 10001 veylith
USER veylith

EXPOSE 8000
# Apply migrations, then serve. Render provides $PORT.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
