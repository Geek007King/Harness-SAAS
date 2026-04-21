-- ============================================================
-- aplu-replicator-enzo  PostgreSQL 数据库初始化
-- 多租户 SaaS Schema（shared schema + tenant_id 隔离）
-- ============================================================

-- ── 扩展 ──────────────────────────────────────────────────
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";     -- 模糊搜索

-- ── 租户表 ─────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS tenants (
    id           UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    name         VARCHAR(255) NOT NULL,
    subdomain    VARCHAR(63) UNIQUE NOT NULL,
    email        VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255),   -- bcrypt（普通用户）
    tier         VARCHAR(20)  NOT NULL DEFAULT 'free'
                         CHECK (tier IN ('free', 'pro', 'enterprise')),
    api_key      VARCHAR(255) UNIQUE,  -- Enterprise 白标 Key
    is_active    BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 租户订阅过期时间（Stripe/webhook 写入）
ALTER TABLE tenants ADD COLUMN IF NOT EXISTS subscription_expires_at TIMESTAMPTZ;

CREATE INDEX idx_tenants_subdomain ON tenants(subdomain);
CREATE INDEX idx_tenants_email      ON tenants(email);
CREATE INDEX idx_tenants_api_key    ON tenants(api_key) WHERE api_key IS NOT NULL;


-- ── 用户表（每个租户下的用户，支持团队协作）───────────────────
CREATE TABLE IF NOT EXISTS users (
    id           UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id    UUID        NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email        VARCHAR(255) NOT NULL,
    name         VARCHAR(255),
    password_hash VARCHAR(255),
    role         VARCHAR(20)  NOT NULL DEFAULT 'member'
                         CHECK (role IN ('owner', 'admin', 'member', 'viewer')),
    is_active    BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login   TIMESTAMPTZ,
    UNIQUE (tenant_id, email)
);

CREATE INDEX idx_users_tenant ON users(tenant_id);


-- ── 每日使用记录（用于配额追踪）─────────────────────────────
CREATE TABLE IF NOT EXISTS usage_records (
    id          BIGSERIAL    PRIMARY KEY,
    tenant_id   UUID         NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id     UUID         REFERENCES users(id) ON DELETE SET NULL,
    action      VARCHAR(50)  NOT NULL,   -- e.g. 'image_generate', 'api_call'
    quota_used  INTEGER      NOT NULL DEFAULT 1,
    ip_address  INET,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_usage_tenant_date ON usage_records(tenant_id, created_at DESC);


-- ── 任务表（Celery 异步任务状态追踪）───────────────────────
CREATE TABLE IF NOT EXISTS tasks (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id       UUID        NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    user_id         UUID        REFERENCES users(id) ON DELETE SET NULL,
    task_type       VARCHAR(50) NOT NULL,  -- 'image_stitch', 'image_split', 'html_build'
    status          VARCHAR(20) NOT NULL DEFAULT 'pending'
                         CHECK (status IN ('pending', 'running', 'success', 'failed')),
    input_params    JSONB,
    output_url      TEXT,
    error_message   TEXT,
    started_at      TIMESTAMPTZ,
    completed_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_tasks_tenant    ON tasks(tenant_id, created_at DESC);
CREATE INDEX idx_tasks_status    ON tasks(status) WHERE status IN ('pending', 'running');


-- ── Webhook / 外部 API Key 表 ─────────────────────────────
CREATE TABLE IF NOT EXISTS api_keys (
    id           UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    tenant_id    UUID        NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name         VARCHAR(255),
    key_hash     VARCHAR(255) NOT NULL UNIQUE,
    last_used_at TIMESTAMPTZ,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    is_active    BOOLEAN     NOT NULL DEFAULT TRUE
);

CREATE INDEX idx_api_keys_hash ON api_keys(key_hash) WHERE is_active = TRUE;


-- ── 审计日志 ──────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS audit_logs (
    id          BIGSERIAL    PRIMARY KEY,
    tenant_id   UUID        REFERENCES tenants(id) ON DELETE SET NULL,
    user_id     UUID        REFERENCES users(id) ON DELETE SET NULL,
    action      VARCHAR(100) NOT NULL,
    resource    VARCHAR(100),
    resource_id UUID,
    ip_address  INET,
    user_agent  TEXT,
    metadata    JSONB,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_tenant ON audit_logs(tenant_id, created_at DESC);
CREATE INDEX idx_audit_user   ON audit_logs(user_id, created_at DESC);


-- ── 示例租户数据（演示用，部署后删除）───────────────────────
INSERT INTO tenants (name, subdomain, email, tier)
VALUES
    ('演示租户', 'demo', 'demo@example.com', 'free'),
    ('专业版用户A', 'company-a', 'a@companya.com', 'pro'),
    ('企业版用户B', 'acme', 'admin@acme.com', 'enterprise')
ON CONFLICT (subdomain) DO NOTHING;
