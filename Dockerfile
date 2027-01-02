# syntax=docker/dockerfile:1

# ---------- 阶段一：构建前端（Vue 3 + Vite，产物输出到 ../app/static）----------
FROM node:20-alpine AS frontend
WORKDIR /src/front
COPY front/package.json front/package-lock.json* ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY front/ ./
RUN npm run build

# ---------- 阶段二：运行时（FastAPI + 前端静态资源）----------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOST=0.0.0.0 \
    PORT=9988 \
    AUTO_OPEN_BROWSER=false \
    SCHEDULER_ENABLED=true

WORKDIR /app

# 非 root 运行；/data 用于 SQLite 数据库、日志等持久化数据
RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app \
    && mkdir -p /data \
    && chown -R app:app /data

# libvips：图片处理主引擎 pyvips 的系统依赖（Debian bookworm 包名 libvips42）
RUN apt-get update \
    && apt-get install -y --no-install-recommends libvips42 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY alembic.ini ./
COPY alembic ./alembic
COPY --from=frontend /src/app/static ./app/static
RUN chown -R app:app /app

USER app
EXPOSE 9988
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:9988/healthz', timeout=3).status == 200 else 1)"

CMD ["python", "-m", "app.main"]
