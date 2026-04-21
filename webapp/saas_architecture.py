"""
webapp/saas_architecture.py
============================
Flask 多租户 SaaS 架构核心：
  - 按 subdomain（租户子域名）路由
  - 按 X-Tenant-ID header 兜底
  - 统一认证 + 订阅层（Free/Pro/Enterprise）
  - 数据库多租户隔离（shared schema + tenant_id）
"""

from __future__ import annotations

import functools
import os
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable

# ---------------------------------------------------------------------------
# 1. Subscription Tiers（订阅层级）
# ---------------------------------------------------------------------------

class SubscriptionTier(Enum):
    FREE    = "free"     # 每日 3 次
    PRO     = "pro"      # ¥99/月，无限次
    ENTERPRISE = "enterprise"  # ¥999/月，含白标/API

# 层级权限表（每日生图次数，-1=无限）
TIER_QUOTA = {
    SubscriptionTier.FREE:       3,
    SubscriptionTier.PRO:        -1,
    SubscriptionTier.ENTERPRISE: -1,
}

# 层级功能开关
TIER_FEATURES = {
    SubscriptionTier.FREE:       {"api_access": False,  "white_label": False, "priority_queue": False},
    SubscriptionTier.PRO:         {"api_access": True,   "white_label": False, "priority_queue": False},
    SubscriptionTier.ENTERPRISE: {"api_access": True,   "white_label": True,  "priority_queue": True},
}


# ---------------------------------------------------------------------------
# 2. Tenant 数据模型（内存版，生产建议替换为 PostgreSQL）
# ---------------------------------------------------------------------------

@dataclass
class Tenant:
    id:          str           # UUID
    name:        str           # 公司/用户名
    subdomain:   str           # 子域名 part（不含 .xxx.com）
    tier:        SubscriptionTier
    api_key:     str | None   # Enterprise 白标 API Key
    daily_used:  int = 0       # 今日已用次数
    reset_at:    int = 0       # 次数重置时间戳（UTC 0点）
    is_active:   bool = True

    def remaining_quota(self) -> int:
        """返回剩余可用次数，-1 表示无限"""
        if self.tier in (SubscriptionTier.PRO, SubscriptionTier.ENTERPRISE):
            return -1
        self._reset_daily()
        return max(0, TIERS[self.id].daily_used)

    def consume_quota(self) -> bool:
        """消费一次配额，返回是否允许"""
        if self.tier in (SubscriptionTier.PRO, SubscriptionTier.ENTERPRISE):
            return True
        self._reset_daily()
        if self.daily_used >= TIERS[self.id].daily_used:
            return False
        self.daily_used += 1
        return True

    def _reset_daily(self):
        now = int(time.time())
        midnight = (now // 86400) * 86400   # 今天 UTC 0:00
        if self.reset_at < midnight:
            self.daily_used = 0
            self.reset_at = midnight


# ---------------------------------------------------------------------------
# 3. 内存 Tenant Store（生产替换为 DB）
# ---------------------------------------------------------------------------

TENANT_SUBDOMAIN_MAP: dict[str, str]  = {}   # subdomain → tenant_id
TENANT_API_KEY_MAP:   dict[str, str]  = {}   # api_key   → tenant_id
TENANTS:              dict[str, Tenant] = {}  # tenant_id → Tenant

def register_tenant(tenant: Tenant):
    TENANTS[tenant.id] = tenant
    TENANT_SUBDOMAIN_MAP[tenant.subdomain] = tenant.id
    if tenant.api_key:
        TENANT_API_KEY_MAP[tenant.api_key] = tenant.id

# 初始化示例数据（实际从数据库加载）
register_tenant(Tenant(
    id="demo",
    name="演示租户",
    subdomain="demo",
    tier=SubscriptionTier.FREE,
    api_key=None,
))

# ---------------------------------------------------------------------------
# 4. 当前请求上下文（Thread-local per Flask g）
# ---------------------------------------------------------------------------

_current_tenant: Tenant | None = None

def get_current_tenant() -> Tenant | None:
    return _current_tenant

def set_current_tenant(tenant: Tenant | None):
    global _current_tenant
    _current_tenant = tenant


# ---------------------------------------------------------------------------
# 5. 装饰器：强制租户认证
# ---------------------------------------------------------------------------

def require_tenant(f: Callable) -> Callable:
    """强制当前请求必须属于某个租户，未认证返回 401"""
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        if _current_tenant is None:
            from flask import jsonify
            return jsonify({"error": "Unauthorized", "message": "缺少租户认证信息"}), 401
        return f(*args, **kwargs)
    return wrapper


def require_tier(min_tier: SubscriptionTier) -> Callable:
    """检查租户订阅等级，不满足返回 403"""
    def decorator(f: Callable) -> Callable:
        @functools.wraps(f)
        def wrapper(*args, **kwargs):
            tenant = _current_tenant
            if tenant is None:
                from flask import jsonify
                return jsonify({"error": "Unauthorized"}), 401
            tier_order = [SubscriptionTier.FREE, SubscriptionTier.PRO, SubscriptionTier.ENTERPRISE]
            if tier_order.index(tenant.tier) < tier_order.index(min_tier):
                return jsonify({
                    "error": "Forbidden",
                    "message": f"当前订阅为 {tenant.tier.value}，请升级以使用此功能"
                }), 403
            return f(*args, **kwargs)
        return wrapper
    return decorator


def check_quota(f: Callable) -> Callable:
    """检查每日生图配额，超额返回 429"""
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        tenant = _current_tenant
        if tenant is None:
            from flask import jsonify
            return jsonify({"error": "Unauthorized"}), 401
        if not tenant.consume_quota():
            from flask import jsonify
            return jsonify({
                "error": "QuotaExceeded",
                "message": "今日生图次数已用完，请升级到 Pro/Enterprise"
            }), 429
        return f(*args, **kwargs)
    return wrapper


# ---------------------------------------------------------------------------
# 6. 租户路由解析中间件
# ---------------------------------------------------------------------------

def resolve_tenant_from_request() -> Tenant | None:
    """
    优先级：
      1. X-Tenant-ID header（API 调用）
      2. X-API-Key header（Enterprise API Key）
      3. subdomain 路由（Web 访问）
      4. 降级：使用默认 demo 租户（开发模式）
    """
    from flask import request

    # ① X-Tenant-ID
    tenant_id = request.headers.get("X-Tenant-ID")
    if tenant_id and tenant_id in TENANTS:
        return TENANTS[tenant_id]

    # ② API Key
    api_key = request.headers.get("X-API-Key") or request.headers.get("Authorization", "").replace("Bearer ", "")
    if api_key and api_key in TENANT_API_KEY_MAP:
        tid = TENANT_API_KEY_MAP[api_key]
        return TENANTS.get(tid)

    # ③ Subdomain
    host = request.host  # e