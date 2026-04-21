#!/bin/bash
# ============================================================
# aplu-replicator-enzo  容器启动脚本
# ============================================================

set -e

echo "[entrypoint] 启动中..."

# ── 环境变量校验 ─────────────────────────────────────────
required_vars=("FLASK_SECRET_KEY" "DATABASE_URL")
for var in "${required_vars[@]}"; do
    if [ -z "${!var}" ]; then
        echo "[ERROR] 环境变量 $var 未设置，退出"
        exit 1
    fi
done

# ── 数据库迁移（预留）─────────────────────────────────────
# python /app/scripts/migrate.py

# ── 初始化租户数据（预留）────────────────────────────────
# python /app/scripts/init_tenants.py

echo "[entrypoint] 启动 Gunicorn..."
exec gunicorn \
    --bind 0.0.0.0:5000 \
    --workers 4 \
    --timeout 300 \
    --keep-alive 65 \
    --access-logfile /app/logs/access.log \
    --error-logfile /app/logs/error.log \
    --log-level info \
    --capture-output \
    --reload \
    "app:create_app()"
