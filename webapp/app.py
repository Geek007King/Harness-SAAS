#!/usr/bin/env python3
"""Etsy 爆款复刻工具 - Flask Web App
优化版：适配 LinkFox 官方 AI 生图 API，支持腾讯云/Linux 服务器部署
"""

import json
import os
import shutil
import subprocess
import time
import urllib.request
import urllib.error
import uuid
from pathlib import Path

import requests
from flask import Flask, jsonify, render_template, request, send_from_directory
from PIL import Image

# ── 环境变量加载 ──────────────────────────────────────────────────────
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv 未安装，依赖系统环境变量

# ── 基础路径配置（兼容 macOS 本地开发 + Linux 服务器部署）─────────────
APP_DIR   = Path(__file__).parent.resolve()
PROJ_DIR  = APP_DIR.parent           # 项目根目录（即 webapp 的父目录）
UPLOAD_DIR = APP_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

# ── 脚本路径（优先相对路径，找不到再 fallback 到系统命令）──────────────
def _resolve_script(name):
    """从 PROJ_DIR/scripts 目录解析脚本，找不到则依赖 PATH。"""
    p = PROJ_DIR / "scripts" / name
    if p.exists():
        return str(p)
    # fallback：PATH 中有同名脚本也行
    found = shutil.which(name.replace("_", "-"))
    return found or str(p)

STITCH_SCRIPT  = _resolve_script("stitch_images.py")
SPLIT_SCRIPT   = _resolve_script("split_images.py")
BUILD_HTML_SCR = _resolve_script("build_single_html.py")

# ── Python 解释器（跨平台：macOS / Linux 均可用）───────────────────────
def _detect_python():
    candidates = ["python3", "python", "python3.11", "python3.10", "python3.9"]
    for c in candidates:
        found = shutil.which(c)
        if found:
            return found
    return "python3"  # 最后 fallback

PYTHON = os.environ.get("PYTHON_BIN", _detect_python())

# ── LinkFox Agent（优先 .env，再环境变量）──────────────────────────────
def _get_api_key(env_var="LINKFOXAGENT_API_KEY"):
    key = os.environ.get(env_var)
    if key:
        return key
    env_file = PROJ_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            if line.startswith(f"{env_var}="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""

LINKFOXAGENT_API_KEY = _get_api_key()

# ── AI 生图 API（LinkFox 开放平台 v1）──────────────────────────────────
IMAGE_GEN_BASE  = os.environ.get(
    "IMAGE_GEN_BASE",
    "https://agent-api.linkfox.com/linkfox-ai/image/openapi/v1/make"
)
# API 版本号（可按需升级）
IMAGE_GEN_API_VERSION = os.environ.get("IMAGE_GEN_API_VERSION", "v1")

# provider 选项：BANANA（仅1K）/ BANANA_PRO（1K/2K/4K）/ BANANA_2（1K/2K/4K）
DEFAULT_PROVIDER = os.environ.get("IMAGE_GEN_PROVIDER", "BANANA_PRO")

# ── 服务器公网根 URL（需在部署时配置，关系到图片能否被 LinkFox 访问）──
# 例如：部署在 https://app.example.com 时填 https://app.example.com
# 本地开发（127.0.0.1:5001）可留空，代码会自动拼接
SERVER_BASE_URL = os.environ.get("SERVER_BASE_URL", "").rstrip("/")

# ── 任务轮询配置 ───────────────────────────────────────────────────────
TASK_POLL_INTERVAL   = 5   # 秒
TASK_POLL_MAX_WAIT   = 300 # 最长等待 5 分钟
TASK_RESULT_ENDPOINT = "https://agent-api.linkfox.com/linkfox-ai/image/openapi/v1/make/task"

# ── Flask 应用 ─────────────────────────────────────────────────────────
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50MB 上传限制

STANDARD_RATIOS = [
    (1, 1), (2, 3), (3, 2), (3, 4), (4, 3), (4, 5), (5, 4), (9, 16), (16, 9),
]


# ═══════════════════════════════════════════════════════════════════════
# 工具函数
# ═══════════════════════════════════════════════════════════════════════

def uid():
    return uuid.uuid4().hex[:12]


def closest_aspect_ratio(w, h):
    """将图片宽高比简化为最接近的标准比例字符串。"""
    if w == 0 or h == 0:
        return "1:1"
    actual = h / w
    best, best_diff = None, float("inf")
    for rw, rh in STANDARD_RATIOS:
        diff = abs(actual - rw / rh)
        if diff < best_diff:
            best_diff = diff
            best = (rw, rh)
    return f"{best[0]}:{best[1]}"


def build_product_section(product_name="", selling_points=""):
    """构建商品信息提示词块。"""
    if product_name or selling_points:
        return f"""
【商品信息与核心卖点】
商品名称：{product_name or '（请从商品图中自动识别）'}
核心卖点：{selling_points or '（请从商品图中自动分析提取）'}
"""
    return """
【商品信息与核心卖点】
请仔细观察提供的商品白底图，自动识别：
- 商品名称与品类
- 材质、工艺、设计亮点
- 核心功能卖点（3-5个）
- 适用场景与目标人群
将这些信息以专业的英文文案形式融入生成的A+图中。
"""


def build_prompt(product_name="", selling_points="", ref_w=0, ref_h=0, similarity="high"):
    """根据相似度级别构建生图提示词。"""
    product_section = build_product_section(product_name, selling_points)

    if similarity == "low":
        return f"""生图比例为 {ref_w}*{ref_h}

【版式启发】
请观察参考图（Etsy Listing版式参考），了解其大致的分区方式和图文分布：
- 整体是上下几段式结构
- 哪些区域以图片为主，哪些以文字为主

{product_section}

【生图指令】
以上述参考图作为灵感启发，以提供的商品白底图作为产品主体素材，自由设计一张 Etsy 商品详情长图。
- 生成图片的尺寸比例必须为 {ref_w}*{ref_h}（宽*高）
- 大致遵循参考图的图文区域分布，具体设计完全自由发挥
- 产品主体使用商品图中的图片素材
- 追求独特的视觉表达，避免与参考图雷同
- 文案内容以英文呈现，专业、简洁、有吸引力
- 整体风格高端专业，符合Etsy Listing页面标准"""

    if similarity == "medium":
        return f"""生图比例为 {ref_w}*{ref_h}

【版式参考】
请观察参考图（Etsy Listing版式参考），分析其版式结构：
- 分区节奏：从上到下的分区划分和大致比例
- 视觉动线：视觉重心的流动方向
- 元素类型：每个分区包含的元素类别（大图/多图/文字块）

{product_section}

【生图指令】
参考上述版式的分区节奏和视觉动线，以提供的商品白底图作为产品主体素材，生成一张 Etsy Listing 商品详情长图。
- 生成图片的尺寸比例必须为 {ref_w}*{ref_h}（宽*高）
- 整体分区结构和阅读节奏借鉴参考版式，细节自由调整
- 产品主体使用商品图中的图片素材
- 文案内容以英文呈现，专业、简洁、有吸引力
- 整体风格高端专业，符合Etsy Listing页面标准
- 配色风格与商品本身的色调和气质匹配"""

    # high（默认）
    return f"""生图比例为 {ref_w}*{ref_h}

【版式复刻要求】
请仔细观察参考图（A+版式参考长图），深度分析其版式结构：
- 空间分区：共分几段？每段的高度占比？水平如何分割？
- 视觉层次：背景、前景、文字、产品图的图层关系
- 构成元素：图文混排方式、字体风格、配饰/场景元素
- 留白逻辑：各区域的留白节奏
严格复刻该版式骨架，但替换为新商品的内容。

{product_section}

【生图指令】
请严格按照参考版式图的空间分区和视觉层次，以提供的商品白底图作为产品主体素材，生成一张完整的 Etsy Listing 商品详情长图。
- 生成图片的尺寸比例必须为 {ref_w}*{ref_h}（宽*高）
- 版式骨架必须与参考版式一致（分区比例、图文布局、视觉动线严格对应）
- 产品主体使用商品图中的图片素材
- 文案内容以英文呈现，专业、简洁、有吸引力
- 整体风格高端专业，符合Etsy Listing页面标准
- 配色风格与商品本身的色调和气质匹配"""


def _api_headers():
    """构造 LinkFox API 请求头。"""
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {LINKFOXAGENT_API_KEY}",
    }


def _build_image_urls(session_id: str, *file_paths: str) -> list[str]:
    """
    将本地文件路径转换为可被 LinkFox API 访问的 URL。
    优先使用 SERVER_BASE_URL；本地开发模式（无 SERVER_BASE_URL）
    则通过 request.host_url 构造。
    """
    base = SERVER_BASE_URL or request.host_url.rstrip("/")
    urls = []
    for fp in file_paths:
        if not fp:
            continue
        rel = Path(fp).relative_to(UPLOAD_DIR) if UPLOAD_DIR in Path(fp).resolve().parents else Path(fp).name
        urls.append(f"{base}/uploads/{session_id}/{rel}")
    return urls


def _poll_task_result(task_id: str) -> dict:
    """
    轮询 LinkFox AI 作图任务结果。
    返回 {"status": "done", "images": [...]} 或 {"status": "pending"} 或 {"status": "error", "msg": "..."}
    """
    url = f"{TASK_RESULT_ENDPOINT}/{task_id}"
    headers = _api_headers()

    elapsed = 0
    while elapsed < TASK_POLL_MAX_WAIT:
        try:
            resp = requests.get(url, headers=headers, timeout=30)
            data = resp.json()
        except Exception as e:
            raise RuntimeError(f"查询任务结果失败: {e}")

        code = str(data.get("code", ""))
        if code != "200":
            msg = data.get("msg", "未知错误")
            raise RuntimeError(f"任务执行失败: {msg}（code={code}）")

        inner = data.get("data", {})
        status = inner.get("status")

        if status == "success" or status == "completed":
            images = inner.get("imageList", []) or inner.get("images", [])
            return {"status": "done", "images": images}

        if status in ("failed", "error"):
            raise RuntimeError(f"任务失败: {inner.get('msg', '未知原因')}")

        # pending / processing：继续轮询
        time.sleep(TASK_POLL_INTERVAL)
        elapsed += TASK_POLL_INTERVAL

    raise RuntimeError(f"任务等待超时（>{TASK_POLL_MAX_WAIT}s），请稍后重试")


# ═══════════════════════════════════════════════════════════════════════
# 路由
# ═══════════════════════════════════════════════════════════════════════

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/uploads/<path:filename>")
def serve_upload(filename):
    return send_from_directory(str(UPLOAD_DIR), filename)


@app.route("/api/health")
def health():
    """健康检查：确认 API key 已配置。"""
    return jsonify({
        "status": "ok",
        "image_gen_api": IMAGE_GEN_BASE,
        "api_key_configured": bool(LINKFOXAGENT_API_KEY),
    })


# ── 辅助：调用 linkfoxagent（跨平台 subprocess）─────────────────────────
def _run_linkfox(task_text: str, timeout: int = 660) -> dict:
    """通用 linkfoxagent 调用封装。"""
    if not LINKFOXAGENT_API_KEY:
        raise RuntimeError("LINKFOXAGENT_API_KEY 未配置，请检查 .env 文件")

    linkfox_script = os.environ.get("LINKFOXAGENT_SCRIPT", "")
    if not linkfox_script or not Path(linkfox_script).exists():
        # 尝试从本地 skill 目录找
        local = Path.home() / ".openclaw/workspace/skills/linkfoxagent/scripts/linkfox.py"
        if local.exists():
            linkfox_script = str(local)

    env = os.environ.copy()
    env["LINKFOXAGENT_API_KEY"] = LINKFOXAGENT_API_KEY

    cmd = [PYTHON, linkfox_script, "--wait", "--timeout", str(timeout), "--format", "json", "--stdin"]
    result = subprocess.run(
        cmd, input=task_text, capture_output=True, text=True, env=env, timeout=timeout + 30
    )
    if result.returncode != 0:
        raise RuntimeError(f"linkfoxagent 调用失败: {result.stderr[:300]}")

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"linkfoxagent 输出解析失败（非JSON）: {result.stdout[:200]}")


def _extract_json_result(api_result: dict) -> dict:
    """从 linkfoxagent 输出中提取 JSON 结果。"""
    for item in api_result.get("results", []):
        if item.get("type") == "json":
            content = item.get("content", "")
            try:
                return json.loads(content) if isinstance(content, str) else content
            except (json.JSONDecodeError, TypeError):
                continue
    return {}


# ── 辅助：拼接图片并解析元数据 ─────────────────────────────────────────
def stitch_and_parse(downloaded: list[str], session_dir: Path, layout: str = "auto") -> tuple:
    """
    调用 stitch_images.py 拼接图片，返回 (w, h, ratio, layout_mode, meta_path)。
    """
    stitched_path = session_dir / "stitched.jpg"
    cmd = [PYTHON, STITCH_SCRIPT, "--images"] + downloaded + ["--output", str(stitched_path), "--layout", layout]
    stitch_result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if stitch_result.returncode != 0:
        raise RuntimeError(f"拼接失败: {stitch_result.stderr[:300]}")

    parts = {}
    for line in stitch_result.stdout.strip().splitlines():
        for token in line.split():
            if "=" in token:
                k, v = token.split("=", 1)
                if k == "META":
                    v = line.split("META=", 1)[1]
                    parts[k] = v
                    break
                parts[k] = v

    return (
        int(parts.get("WIDTH", 0)),
        int(parts.get("HEIGHT", 0)),
        float(parts.get("RATIO", 0)),
        parts.get("LAYOUT", "vertical"),
        parts.get("META", str(session_dir / "stitched.meta.json")),
    )


# ═══════════════════════════════════════════════════════════════════════
# API 接口
# ═══════════════════════════════════════════════════════════════════════

@app.route("/api/fetch-aplus", methods=["POST"])
def fetch_aplus():
    """通过 ListingID 获取 Etsy 商品套图并拼接。"""
    raw = request.json.get("listingID", "").strip()
    if not raw:
        return jsonify({"error": "请输入 listingID"}), 400

    asins = [a.strip() for a in raw.replace(",", " ").replace("\n", " ").split() if a.strip()]
    if not asins:
        return jsonify({"error": "请输入有效的 ListingID"}), 400

    try:
        session_id = uid()
        session_dir = UPLOAD_DIR / session_id
        session_dir.mkdir(exist_ok=True)

        all_downloaded, titles = [], []
        for asin in asins:
            task_text = f"@Etsy前端-商品详情 美国站，ListingID为{asin}，获取该商品的完整详情信息，尤其是Listing页面的所有图片"
            api_result = _run_linkfox(task_text)
            data = _extract_json_result(api_result)
            if not data:
                raise RuntimeError(f"ListingID {asin}: 未返回结构化数据")

            products = data.get("products", [])
            if not products:
                raise RuntimeError(f"ListingID {asin}: 未找到商品数据")

            product = products[0]
            product_desc = product.get("productDescription", [])
            if isinstance(product_desc, str):
                try:
                    product_desc = json.loads(product_desc)
                except (json.JSONDecodeError, TypeError):
                    product_desc = []

            aplus_urls = [item["image"] for item in product_desc if "image" in item]
            if not aplus_urls:
                raise RuntimeError(f"ListingID {asin}: 没有商品图片")

            for i, url in enumerate(aplus_urls):
                path = session_dir / f"aplus_{asin}_{i}.jpg"
                urllib.request.urlretrieve(url, str(path))
                all_downloaded.append(str(path))

            titles.append(product.get("title", ""))

        if not all_downloaded:
            return jsonify({"error": "所有ListingID都没有获取到Listing图片"}), 404

        layout = "grid" if len(asins) > 1 else "auto"
        w, h, ratio, layout_mode, meta_path = stitch_and_parse(all_downloaded, session_dir, layout)

        return jsonify({
            "image_url":   f"/uploads/{session_id}/stitched.jpg",
            "meta_url":    f"/uploads/{session_id}/stitched.meta.json",
            "width":       w,
            "height":      h,
            "ratio":       ratio,
            "layout":      layout_mode,
            "aplus_count": len(all_downloaded),
            "asin_count":  len(asins),
            "product_title": " | ".join(t for t in titles if t),
        })

    except subprocess.TimeoutExpired:
        return jsonify({"error": "获取 A+ 图片超时，请重试"}), 504
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/generate", methods=["POST"])
def generate():
    """
    生成 Listing 图片（LinkFox 官方 AI 生图 API v1）。
    支持 resolution（2K/4K）、similarity（low/medium/high）参数。
    """
    product_files = request.files.getlist("product_images")
    if not product_files:
        return jsonify({"error": "请上传至少一张商品图"}), 400

    session_id = uid()
    session_dir = UPLOAD_DIR / session_id
    session_dir.mkdir(exist_ok=True)

    try:
        # ── 参数解析 ──────────────────────────────────────────────────
        resolution = request.form.get("resolution", "2K").strip()
        if resolution not in ("1K", "2K", "4K"):
            resolution = "2K"
        similarity = request.form.get("similarity", "high").strip()
        if similarity not in ("low", "medium", "high"):
            similarity = "high"
        provider = request.form.get("provider", DEFAULT_PROVIDER).strip()
        if provider not in ("BANANA", "BANANA_PRO", "BANANA_2"):
            provider = DEFAULT_PROVIDER

        # ── 保存商品图片 ──────────────────────────────────────────────
        product_paths = []
        for i, f in enumerate(product_files):
            ext = Path(f.filename).suffix or ".jpg"
            path = session_dir / f"product_{i}{ext}"
            f.save(str(path))
            product_paths.append(str(path))

        # ── 处理参考图（三来源：多图上传 / 单图上传 / URL 复用）───────
        ref_path, meta_path = None, None
        ref_files = request.files.getlist("reference_images")
        ref_file  = request.files.get("reference_image")
        ref_url   = request.form.get("reference_url", "").strip()
        meta_url  = request.form.get("meta_url", "").strip()

        if ref_files and ref_files[0].filename:
            ref_saved = []
            for i, rf in enumerate(ref_files):
                ext = Path(rf.filename).suffix or ".jpg"
                rp = session_dir / f"ref_{i}{ext}"
                rf.save(str(rp))
                ref_saved.append(str(rp))
            layout = "grid" if len(ref_saved) > 3 else "auto"
            _, _, _, _, meta_path = stitch_and_parse(ref_saved, session_dir, layout)
            ref_path = str(session_dir / "stitched.jpg")

        elif ref_file and ref_file.filename:
            ext = Path(ref_file.filename).suffix or ".jpg"
            ref_path = str(session_dir / f"reference{ext}")
            ref_file.save(ref_path)

        elif ref_url:
            # 复用已存在的上传文件
            rel = ref_url.lstrip("/").replace("uploads/", "", 1)
            ref_path = str(UPLOAD_DIR / rel)
            if not os.path.exists(ref_path):
                return jsonify({"error": "参考图不存在，请重新获取"}), 400
            if meta_url:
                meta_rel = meta_url.lstrip("/").replace("uploads/", "", 1)
                meta_candidate = str(UPLOAD_DIR / meta_rel)
                if os.path.exists(meta_candidate):
                    meta_path = meta_candidate

        else:
            return jsonify({"error": "请提供参考Listing版式图"}), 400

        # 自动找 meta.json
        if meta_path is None:
            auto_meta = Path(ref_path).with_suffix(".meta.json")
            if auto_meta.exists():
                meta_path = str(auto_meta)

        # ── 尺寸与比例 ────────────────────────────────────────────────
        with Image.open(ref_path) as img:
            w, h = img.size
        ratio = h / w
        aspect_ratio_str = closest_aspect_ratio(w, h)

        # ── 构建提示词 ────────────────────────────────────────────────
        product_name   = request.form.get("product_name", "")
        selling_points = request.form.get("selling_points", "")
        prompt = build_prompt(product_name, selling_points, w, h, similarity)

        # ── 构造 imageUrls（本地文件 → API 可访问的 URL）──────────────
        # 参考图在前，商品图在后
        image_urls = _build_image_urls(session_id, ref_path, *product_paths)

        # ── 提交生图任务 ──────────────────────────────────────────────
        payload = {
            "imageUrls":  image_urls,
            "prompt":     prompt[:3000],          # API 限制 3000 字符
            "outputNum":  1,
            "provider":    provider,
            "extraParams": {
                "resolution":   resolution,
                "aspectRatio":   aspect_ratio_str,
            },
        }

        headers = _api_headers()
        resp = requests.post(IMAGE_GEN_BASE, json=payload, headers=headers, timeout=60)
        result = resp.json()

        code = str(result.get("code", ""))
        if code != "200":
            msg = result.get("msg", "生图 API 返回错误")
            msg_key = result.get("msgKey", "")
            return jsonify({
                "error": f"提交任务失败: {msg}" + (f"（{msg_key}）" if msg_key else "")
            }), 500

        task_id = result.get("data", {}).get("id")
        if not task_id:
            return jsonify({"error": "API 未返回任务ID"}), 500

        # ── 轮询等待结果 ──────────────────────────────────────────────
        poll_result = _poll_task_result(str(task_id))
        if poll_result.get("status") != "done":
            return jsonify({"error": poll_result.get("msg", "任务执行异常")}), 500

        gen_urls = poll_result.get("images", [])
        if not gen_urls:
            return jsonify({"error": "任务完成但无返回图片"}), 500

        # ── 下载生成图 ────────────────────────────────────────────────
        gen_path = session_dir / "generated.jpg"
        try:
            urllib.request.urlretrieve(gen_urls[0], str(gen_path))
        except urllib.error.URLError as e:
            return jsonify({"error": f"下载生成图失败: {e}"}), 500

        # ── 自动切割（可选）───────────────────────────────────────────
        split_urls = []
        if meta_path and os.path.exists(meta_path):
            split_dir = session_dir / "split"
            split_result = subprocess.run(
                [PYTHON, SPLIT_SCRIPT, "--image", str(gen_path),
                 "--meta", meta_path, "--output-dir", str(split_dir)],
                capture_output=True, text=True, timeout=60,
            )
            if split_result.returncode == 0:
                for line in split_result.stdout.strip().split("\n"):
                    line = line.strip()
                    if line and os.path.exists(line):
                        split_urls.append(f"/uploads/{session_id}/split/{Path(line).name}")

        # ── 返回响应 ──────────────────────────────────────────────────
        meta_url_resp = None
        if meta_path and os.path.exists(meta_path):
            try:
                meta_rel = Path(meta_path).relative_to(UPLOAD_DIR)
                meta_url_resp = f"/uploads/{meta_rel}"
            except ValueError:
                meta_url_resp = f"/uploads/{session_id}/{Path(meta_path).name}"

        return jsonify({
            "generated_url":  f"/uploads/{session_id}/generated.jpg",
            "reference_url":  ref_url or f"/uploads/{session_id}/{Path(ref_path).name}",
            "meta_url":       meta_url_resp,
            "task_id":        task_id,
            "provider":       provider,
            "ref_size":       f"{w}x{h}",
            "aspect_ratio":   aspect_ratio_str,
            "ratio":          ratio,
            "resolution":     resolution,
            "similarity":     similarity,
            "prompt_used":    prompt,
            "split_urls":     split_urls,
        })

    except requests.Timeout:
        return jsonify({"error": "生图 API 超时，请重试"}), 504
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/search-competitors", methods=["POST"])
def search_competitors():
    """根据关键词搜索竞品（通过 linkfoxagent + Keepa）。"""
    keyword = request.json.get("keyword", "").strip()
    if not keyword:
        return jsonify({"error": "请输入搜索关键词"}), 400

    try:
        task_text = (
            f"@Keepa-亚马逊-商品搜索 搜索关键词：{keyword}，"
            "站点：美国站，按月销量从高到低排序，返回前10个结果，"
            "需要包含ASIN、商品标题、月销量、价格、BSR排名信息"
        )
        api_result = _run_linkfox(task_text)

        data = _extract_json_result(api_result)
        if not data:
            # 返回原始文本
            text_parts = [
                item.get("content", "")
                for item in api_result.get("results", [])
                if item.get("type") == "text"
            ]
            return jsonify({"raw_text": "\n".join(text_parts), "products": []})

        products = data if isinstance(data, list) else data.get("products", data.get("data", []))
        if not isinstance(products, list):
            products = []
        return jsonify({"products": products[:10]})

    except subprocess.TimeoutExpired:
        return jsonify({"error": "搜索超时，请重试"}), 504
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ═══════════════════════════════════════════════════════════════════════
# 启动
# ═══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 50)
    print("A+ 爆款复刻工具（优化版）启动中...")
    print(f"  上传目录  : {UPLOAD_DIR}")
    print(f"  Python    : {PYTHON}")
    print(f"  生图 API  : {IMAGE_GEN_BASE}")
    print(f"  API Key   : {'已配置 ✓' if LINKFOXAGENT_API_KEY else '未配置 ✗（请设置 .env）'}")
    print(f"  服务器 URL: {'自动检测' if not SERVER_BASE_URL else SERVER_BASE_URL}")
    print("=" * 50)
    app.run(host="0.0.0.0", port=5001, debug=bool(LINKFOXAGENT_API_KEY))
