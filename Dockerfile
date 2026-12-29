# 1. Build the page
FROM node:24-slim AS page
WORKDIR /page
COPY aisre/dashboard/package.json aisre/dashboard/package-lock.json ./
RUN npm ci
COPY aisre/dashboard ./
RUN npm run build

# 2. The app, with git to read the shop's old versions
FROM python:3.14-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY environment ./environment
COPY shop.bundle ./
# Git only reads a folder of another user if it's told that's fine
RUN git clone -q shop.bundle environment/shop && rm shop.bundle \
  && git config --system --add safe.directory /app/environment/shop
COPY aisre ./aisre
COPY --from=page /page/dist ./aisre/dashboard/dist
# Not as root: whoever breaks in can't change the app
RUN useradd app
USER app
# A page that watches a case keeps its connection open. After 5 seconds the server stops anyway
CMD ["sh", "-c", "exec .venv/bin/uvicorn --factory aisre.foundation.app:create_app --host 0.0.0.0 --port ${PORT:-8080} --timeout-graceful-shutdown 5"]
