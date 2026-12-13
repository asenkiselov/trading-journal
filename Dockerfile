FROM node:24-slim AS screens
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache
COPY backend/app ./app
COPY backend/migrations ./migrations
COPY backend/alembic.ini LICENSE ./
COPY --from=screens /src/dist ./static
RUN useradd --system --uid 10001 journal && mkdir /data && chown journal /data
USER journal
ENV PATH="/app/.venv/bin:$PATH" HOST=0.0.0.0 STATIC_DIR=/app/static DATA_DIR=/data
EXPOSE 8000
HEALTHCHECK CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
CMD ["python", "-m", "app"]
