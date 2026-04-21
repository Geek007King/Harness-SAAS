# ============================================================
# aplu-replicator-enzo  Docker 构建文件
# 用于 SaaS 多租户生产部署
# ============================================================

# ── 多阶段构建：构建期 ──────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /build

# 安装构建依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖（隔离 site-packages）
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt


# ── 生产镜像 ────────────────────────────────────────────────
FROM python:3.11-slim AS production

# 安全：非 root 用户
RUN groupadd -r appgroup && useradd -r -g appgroup appuser

WORKDIR /app

# 安装运行时依赖（轻量）
RUN apt-get update && apt-get install -y --no-install-recommends \
    nginx \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 复制虚拟环境
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 复制应用代码
COPY --chown=appuser:appgroup . .

# 创建上传目录（租户文件隔离）
RUN mkdir -p /app/uploads && \
    mkdir -p /app/tenant_data && \
    mkdir -p /app/logs && \
    mkdir -p /app/static/cache && \
    mkdir -p /app/templates/cache && \
    mkdir -p /app/scripts && \
    chown -R appuser:appgroup /app

# 环境变量（通过 docker-compose 或运行时注入）
ENV FLASK_ENV=production
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:5000/api/health || exit 1

USER appuser

# Gunicorn：4 workers（CPU 核数），超时 120s（AI 生图可能较长）
EXPOSE 5000

# 启动脚本
ENTRYPOINT ["/app/entrypoint.sh"]
