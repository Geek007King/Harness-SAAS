# aplu-replicator-enzo SaaS 多租户部署指南

> 本项目已构建完整的 SaaS 多租户 CI/CD 流水线。
> 适用于：GitHub Actions → 腾讯云 Docker 部署

---

## 📁 目录结构

```
aplu-replicator/
├── .env.example              ✅ 已有 - 环境变量模板
├── .env.production           ✅ 新增 - 生产环境配置（不要提交！）
├── .github/workflows/
│   └── deploy.yml            ✅ 新增 - GitHub Actions CI/CD 流水线
├── webapp/
│   ├── Dockerfile            ✅ 新增 - 容器构建文件
│   ├── docker-compose.yml    ✅ 新增 - 本地/生产容器编排
│   ├── entrypoint.sh         ✅ 新增 - 容器启动脚本
│   ├── requirements.txt       ✅ 新增 - Python 依赖（生产版）
│   ├── nginx/
│   │   └── nginx.conf        ✅ 新增 - Nginx 多租户路由配置
│   ├── saas_architecture.py  ✅ 新增 - 多租户核心架构（Flask 改造）
│   ├── app.py                ⚠️ 待改造 - 接入 saas_architecture.py
│   ├── stitch_images.py      ✅ 已有 - 图片拼接脚本
│   ├── split_images.py       ✅ 已有 - 图片分割脚本
│   └── build_single_html.py  ✅ 已有 - HTML 生成脚本
└── db/
    └── init.sql              ✅ 新增 - PostgreSQL Schema 初始化
```

---

## 🚀 Phase 1：腾讯云服务器初始化（约 15 分钟）

SSH 登录到腾讯云（手动执行）：
```bash
ssh root@111.229.197.53
```

在服务器上执行以下初始化脚本：
```bash
# ── 1. 安装 Docker ─────────────────────────────────────────
curl -fsSL https://get.docker.com | sh
systemctl enable docker
systemctl start docker
usermod -aG docker root

# ── 2. 安装 Docker Compose ─────────────────────────────────
curl -L "https://github.com/docker/compose/releases/latest/download/docker-compose-$(uname -s)-$(uname -m)" \
  -o /usr/local/bin/docker-compose
chmod +x /usr/local/bin/docker-compose
docker-compose --version

# ── 3. 创建项目目录 ───────────────────────────────────────
mkdir -p /opt/enzo-saas
cd /opt/enzo-saas

# ── 4. 克隆代码（或通过 rsync 同步本地项目）────────────────
git clone https://github.com/YOUR_GITHUB_REPO.git .

# ── 5. 配置生产环境变量 ────────────────────────────────────
# 在本地准备好 .env.production，然后上传：
scp .env.production root@111.229.197.53:/opt/enzo-saas/.env

# ── 6. 拉取镜像并启动（首次）───────────────────────────────
docker-compose up -d

# ── 7. 验证服务 ────────────────────────────────────────────
curl http://localhost/health
docker-compose ps
```

---

## ⚙️ Phase 2：GitHub Secrets 配置（5 分钟）

在 GitHub 仓库 → Settings → Secrets and variables → Actions 中添加：

| Secret 名称 | 说明 | 示例 |
|------------|------|------|
| `DOCKER_USERNAME` | Docker Hub 用户名 | `yourname` |
| `DOCKER_PASSWORD` | Docker Hub Access Token | `dckr_xxx` |
| `TENANT_SERVER_HOST` | 腾讯云 IP | `111.229.197.53` |
| `TENANT_SERVER_SSH_KEY` | 腾讯云 SSH 私钥 | `-----BEGIN RSA...` |

> 💡 **推荐使用腾讯云容器镜像 TCR**，替代 Docker Hub：
> 将 `docker.io/yourname/` 替换为 `swr.cn-south-1.myqcloud.com/your-org/`

---

## 🔄 Phase 3：本地开发工作流

```bash
# 1. 本地开发（不改生产目录）
cd webapp
docker-compose up --build   # 本地预览

# 2. 推送到 GitHub
git add .
git commit -m "feat: multi-tenant SaaS architecture"
git push origin main

# 3. GitHub Actions 自动触发：
#    CI 测试 → 构建镜像 → 推送到 Docker Hub → SSH 到腾讯云 → 滚动重启
#    全程无需人工干预 ✨
```

---

## 🌐 Phase 4：域名 + HTTPS 配置

### 4.1 域名解析（腾讯云 DNSPod）
```
demo.yoursaas.com     A    111.229.197.53
api.yoursaas.com      A    111.229.197.53
www.yoursaas.com      A    111.229.197.53
```

### 4.2 SSL 证书（Let's Encrypt 免费）
```bash
# 在腾讯云服务器上执行
apt install certbot
certbot --nginx -d demo.yoursaas.com -d api.yoursaas.com -d www.yoursaas.com

# 自动续期（写入 crontab）
crontab -e
# 添加：0 3 * * * certbot renew --quiet
```

### 4.3 更新 Nginx SSL 配置
在 `nginx.conf` 中取消 HTTPS server 块的注释。

---

## 🧪 Phase 5：多租户功能接入（Flask 改造）

### 5.1 在 app.py 中接入多租户中间件
```python
from saas_architecture import resolve_tenant_from_request, set_current_tenant, require_tenant

@app.before_request
def before_request():
    tenant = resolve_tenant_from_request()
    set_current_tenant(tenant)

@app.route('/api/generate', methods=['POST'])
@require_tenant
@check_quota   # 自动检查 Free 用户每日 3 次限制
def generate():
    tenant = get_current_tenant()
    # 业务逻辑：tenant.id, tenant.tier, tenant.subdomain 均可用
    ...
```

### 5.2 订阅层级装饰器
```python
@app.route('/api/advanced-feature')
@require_tier(SubscriptionTier.PRO)  # 仅 Pro/Enterprise 可用
def advanced_feature():
    ...
```

---

## 💰 Phase 6：商业化接入（Stripe / 微信支付）

### 6.1 Stripe（国际版）
```python
# 创建订阅
stripe.Customer.create(email="user@company.com", metadata={"tenant_id": tenant_id})
stripe.Subscription.create(customer=customer.id, items=[{"price": "price_pro_monthly"}])

# Webhook 处理（/api/webhooks/stripe）
# 订阅激活 → 升级 tenant.tier
# 订阅过期 → 降级为 free
```

### 6.2 微信支付（国内版）
- 接入 Tencent 微信支付服务商模式
- 配合腾讯云账号体系

---

## 🗂️ 部署检查清单

```
□  腾讯云服务器 Docker 已安装
□  Docker Compose 已安装
□  PostgreSQL 服务启动正常
□  Redis 服务启动正常
□  Flask 应用健康检查通过（/health）
□  Nginx 路由正常（demo子域名 → Flask）
□  GitHub Actions Secrets 配置完成
□  CI/CD 流水线 green 构建通过
□  域名解析生效
□  SSL 证书生效（HTTPS）
□  多租户中间件接入 app.py
□  Free 用户每日 3 次限制生效
□  支付渠道接入完成
□  监控告警配置（可选：Prometheus + Grafana）
```

---

## 🔧 常见问题

### Q: Docker 镜像构建失败
```bash
docker build -t enzo-test ./webapp
docker run --rm enzo-test python -c "import flask; print(flask.__version__)"
```

### Q: 数据库连接失败
检查 `DATABASE_URL` 是否正确，PostgreSQL 容器是否健康：
```bash
docker-compose ps db
docker exec enzo-db psql -U enzo_saas -d enzo_saas -c "\dt"
```

### Q: 租户路由 404
检查 Nginx `X-Tenant-ID` header 是否正确传递：
```bash
curl -H "X-Tenant-ID: demo" http://localhost/health
```

---

*Last updated: 2026-04-21 | Version: 1.0*
