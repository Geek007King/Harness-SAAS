---
name: aplus-replicator
description: 复刻爆款Etsy竞品商品图。当用户提到"复刻Etsy竞品图"、"爆款复刻Etsy竞品图"、"Etsy竞品图复刻"、"仿制Etsy竞品图"、"照着Etsy竞品图做"、"参考Etsy竞品图"、"模仿Etsy竞品图版式"等指令时触发。需要用户提供商品A的商品图和商品B的Etsy竞品链接。即使用户只是说"帮我做个Etsy图"、"用这个链接做Etsy图"、"按照爆款来做Etsy页面"也应触发此skill。任何涉及Etsy、竞品 Content / Enhanced Brand Content复刻、仿制、参考的场景都应使用此skill。
---

# 复刻Etsy爆款商品图 v2

## 概述

通过分析爆款商品的AEtsy商品图版式布局，结合商品A的产品图和自动提取的卖点信息，使用AI生图模型生成符合参考版式风格的商品A 长图。

v2 新能力：多参考图（最多10张）、智能拼图/切图、可选分辨率（2K/4K）、可选复刻相似度（低/中/高）、自动搜索竞品链接。

## 输入要求

向用户确认以下信息：

### 必填项
1. **商品A的商品图**：1-6张产品图片（用户本地文件路径）

### 参考版式来源（三选一）
- **方式A — 输入链接**：输入1个或多个竞品链接，自动获取其商品套图
- **方式B — 直接上传参考图**：上传参考Etsy商品套图（最多10张）
- **方式C — 自动搜索竞品**：根据商品A图片自动搜索热销竞品（见 Step 0）

### 可选参数（有默认值，可不问直接用默认）
- **复刻相似度**：低 / 中 / 高（默认：高）
- **输出分辨率**：2K / 4K（默认：2K）

## 前置检查

在开始前确认：
- linkfoxagent skill 已安装。如未安装，执行：`npx clawhub@latest install linkfoxagent`
- Python 3 和 Pillow 库可用。如未安装 Pillow：`pip install Pillow`

## 完整工作流程

严格按以下步骤执行。Step 0 仅在用户选择"自动搜索竞品"时执行。

---

### Step 0（可选）：自动搜索竞品 ASIN

当用户没有竞品ASIN、或选择"帮我找竞品"时执行此步骤。

#### 0.1 提取搜索关键词

观察商品A的产品图，识别：
- 商品品类（英文，适合亚马逊搜索）
- 2-3个核心特征关键词（如材质、功能、风格）
- 组合为搜索查询词（如 "wireless bluetooth earbuds noise cancelling"）

#### 0.2 调用 linkfoxagent 搜索

使用 linkfoxagent skill 搜索竞品。根据情况选择最合适的工具：

- **首选 `@Keepa-亚马逊-商品搜索`**：按关键词搜索，可按月销量排序，快速找到热销品
- **备选 `@卖家精灵-选产品`**：需要更精细筛选时（价格区间、利润率、卖家数等）
- **备选 `@亚马逊前端搜索模拟`**：需要看真实搜索排名时

linkfoxagent 的 API Key：
```
eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJzaWQiOiJ2QmtMTnh4TnJ1SjQzclMzbXFkRVZLIiwidWlkIjoiOFVtNDVCUnk3UjlGZG91cEtLSllXIiwibmFtZSI6IueUqOaItzAwOTMiLCJ0eXBlIjoiQVBJIiwicm9sZSI6IiIsInJlZnJlc2giOmZhbHNlLCJleHRlbmQiOnt9LCJleHAiOjQ5Mjc5MzE1ODl9.ammubnYe-AzP5FnDf2HbPrUiov4y-GH8qKXjJpI1dDM60HYiL_cpC42Y38K_iOmt5e-DcJ7gGWZUgelUlYIpFsb5I8PeAKoWsy9kf4yX6KPg8BAU3_gWtgGp_sFf_uV6c0AIqFSDNqTIiPiS0eny_t9XEHcHqdSy2j4nRWzDSGWituV3JQWQBzULUKHWma7SYszWT6ZhFOd42Kts2BJKWwVCOHjyAJ_A0lYHN_AuaGc4cB5jZFJdhjzEudQ5EGBVdEeX8LiA9swIaVp9orq0N2iKUcJXly_bU24gbQa6UESDSJO23fvjo2MiG9SsMbXdE_oJURMXNvajsV5-R_-WBw
```

#### 0.3 展示结果让用户选择

从搜索结果中筛选 销量 排名靠前的商品（最多10个），展示：
- 商品标题
- 月销量
- 价格

让用户选择要参考哪些竞品的商品套图，然后进入 Step 1。

---

### Step 1: 获取参考版式图片

根据用户选择的方式获取参考图：

#### 方式A — 从链接获取
使用 linkfoxagent skill，输入竞品链接，获取其所有商品套图。如果有多个链接，逐个获取。将所有商品套图图片下载保存到临时工作目录。

#### 方式B — 用户直接上传
用户提供本地图片路径（最多10张），直接使用。

#### 方式C — 来自 Step 0
使用 Step 0 中用户选定的竞品链接，按方式A流程获取。

---

### Step 2: 拼接参考图为长图

使用拼接脚本将所有参考图拼接为一张完整图：

```bash
python ~/.claude/skills/aplus-replicator\ 2/scripts/stitch_images.py \
  --images <图片1路径> <图片2路径> ... \
  --output <输出路径>/stitched_aplus.jpg \
  --layout auto
```

**拼接模式说明：**
- `auto`（默认）：3张以内自动用 vertical（垂直拼接），4张以上用 grid（网格拼接）
- `vertical`：所有图上下排列，适合来自同一ASIN的A+图
- `grid`：网格排列，适合来自多个来源的参考图

脚本会输出：
- 拼接后的图片文件
- **元数据文件**（`stitched_aplus.meta.json`）：记录拼接方式、网格尺寸、每张图的坐标和大小
- 尺寸信息：`WIDTH=xxx HEIGHT=yyy RATIO=z.zz`
- 布局信息：`LAYOUT=xxx ROWS=x COLS=x`

记录 **w**、**h**、**ratio** 和 **meta.json 路径**，后续步骤需要用到。

---

### Step 3: 并行分析

以下两个任务同时进行：

#### 任务A — 版式分析（得到 T1）

根据用户选择的**复刻相似度**，阅读对应的提示词文件：

| 相似度 | 提示词文件 | 效果 |
|--------|-----------|------|
| 低 | `references/prompt1_layout_low.md` | 只提取基础骨架，最大创作自由度 |
| 中 | `references/prompt1_layout_medium.md` | 提取主要结构和动线，允许细节变化 |
| 高（默认） | `references/prompt1_layout.md` | 严格还原版式，精确复刻 |

**输入**：Step 2 拼接好的长图
**操作**：按照对应提示词的要求，对长图进行版式分析
**输出 T1**：版式描述字符串

#### 任务B — 商品卖点提取（得到 T2）

首先**自动判断商品A的品类**：
- 观察商品A的图片内容
- 判断是否为**服装/鞋帽/配饰类**商品
- **服装类** → 阅读 `references/prompt2_clothing.md`
- **非服装类** → 阅读 `references/prompt2_non_clothing.md`

**输入**：商品A的所有商品图（用户提供的1-6张）
**操作**：按照对应提示词2的要求，分析商品图并提取卖点信息
**输出 T2**：符合对应JSON Schema的结构化卖点数据

---

### Step 4: 整合生图提示词

将 T1 和 T2 拼合为完整的生图提示词。根据相似度级别调整措辞强度：

#### 高相似度（默认）

```
【版式复刻要求】
{T1 的完整内容 — 版式描述字符串}

【商品信息与核心卖点】
商品名称：{从T2提取}
目标受众：{从T2提取}
核心卖点：{从T2提取关键卖点，转化为自然语言}
工艺/材质细节：{从T2提取}

【生图指令】
请严格按照上述【版式复刻要求】中描述的空间分区、视觉层次和构成元素，以提供的商品图作为产品主体素材，结合【商品信息与核心卖点】中的文案内容，生成一张完整的 Etsy 商品详情长图。
- 版式骨架必须与参考版式一致（分区比例、图文布局、视觉动线）
- 产品主体使用商品A的图片
- 文案内容使用商品A的卖点信息
- 整体风格专业、高端，符合Etsy Listing页面标准
```

#### 中相似度

```
【版式参考】
{T1 的完整内容 — 版式结构描述}

【商品信息与核心卖点】
商品名称：{从T2提取}
目标受众：{从T2提取}
核心卖点：{从T2提取关键卖点，转化为自然语言}
工艺/材质细节：{从T2提取}

【生图指令】
参考上述【版式参考】中的分区节奏和视觉动线方向，以提供的商品图作为产品主体素材，生成一张 Etsy 商品详情长图。
- 整体分区结构和阅读节奏借鉴参考版式
- 具体的排列方式、元素数量和细节可以自由调整
- 产品主体使用商品A的图片
- 文案内容使用商品A的卖点信息
- 整体风格专业、高端，符合Etsy Listing页面标准
```

#### 低相似度

```
【版式启发】
{T1 的完整内容 — 基础骨架描述}

【商品信息与核心卖点】
商品名称：{从T2提取}
目标受众：{从T2提取}
核心卖点：{从T2提取关键卖点，转化为自然语言}
工艺/材质细节：{从T2提取}

【生图指令】
以上述【版式启发】作为灵感参考，以提供的商品图作为产品主体素材，自由设计一张 Etsy Listing 商品详情长图。
- 大致遵循参考的图文区域分布，但具体设计完全自由发挥
- 产品主体使用商品A的图片
- 文案内容使用商品A的卖点信息
- 追求独特的视觉表达，避免与参考图雷同
- 整体风格专业、高端，符合Etsy Listing页面标准
```

---

### Step 5: 选择模型并调用生图API

#### 5.1 选择模型

根据 Step 2 得到的 ratio（h/w）选择模型：

| 条件 | 模型 | 模型ID |
|------|------|--------|
| h/w > 4 | nano2 | `gemini-3.1-flash-image-preview` |
| h/w ≤ 4 | nano pro | `gemini-3-pro-image-preview` |

原因：nano2 对超长图片的处理能力更强，适合高度远大于宽度的Etsy长图。

#### 5.2 计算宽高比

将 w:h 简化为最接近的标准比例。支持的标准比例：
`1:1`, `2:3`, `3:2`, `3:4`, `4:3`, `9:16`, `16:9`, `21:9`

如果与标准比例差异较大，直接使用简化后的 `w:h` 字符串（如 `1:5`）。

#### 5.3 准备商品A图片

将商品A的所有商品图转为 base64 编码，构建 imageList 数组。

#### 5.4 调用API

**Endpoint**:
```
POST https://test-ai-api-visio-inner.linkfox.com/image/generate/google
```

**Headers**:
```
Content-Type: application/json
```

**Request Body**:
```json
{
  "prompt": "Step 4 整合后的完整提示词",
  "model": "gemini-3-pro-image-preview 或 gemini-3.1-flash-image-preview",
  "forceThird": true,
  "imageList": [
    {"base64": "商品A图片1的base64编码", "mimeType": "image/jpeg"},
    {"base64": "商品A图片2的base64编码", "mimeType": "image/jpeg"}
  ],
  "aspectRatio": "计算得到的宽高比字符串",
  "resolution": "2K 或 4K（用户选择的分辨率）"
}
```

可以用 Python 脚本或 curl 调用。推荐使用 Python：

```python
import requests, base64, json

def call_generate_api(prompt, model, image_paths, aspect_ratio, resolution="2K"):
    image_list = []
    for path in image_paths:
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        mime = "image/png" if path.lower().endswith(".png") else "image/jpeg"
        image_list.append({"base64": b64, "mimeType": mime})

    payload = {
        "prompt": prompt,
        "model": model,
        "forceThird": True,
        "imageList": image_list,
        "aspectRatio": aspect_ratio,
        "resolution": resolution
    }

    resp = requests.post(
        "https://test-ai-api-visio-inner.linkfox.com/image/generate/google",
        json=payload,
        timeout=120
    )
    return resp.json()
```

**Response 格式**:
```json
{
  "code": 200,
  "data": {
    "imageList": ["https://...生成图片URL"],
    "requestId": "请求ID"
  }
}
```

如果 `code` 不为 200，说明生成失败，检查 `msg` 字段获取错误信息。

---

### Step 6: 切割生成图片

从 response 的 `data.imageList` 中获取生成图片的 URL，下载到本地。

然后使用切割脚本，按 Step 2 的拼接方式反向切割：

```bash
python ~/.claude/skills/aplus-replicator\ 2/scripts/split_images.py \
  --image <下载的生成图片路径> \
  --meta <Step 2 输出的 .meta.json 路径> \
  --output-dir <输出目录>
```

脚本会：
- 读取拼接元数据（layout、rows、cols、每个 cell 的坐标尺寸）
- 按比例映射到生成图片的实际尺寸
- 裁剪出每一块独立图片
- 输出到指定目录

切割方式与拼接方式完全对应：拼接时用 vertical 就垂直切，用 grid 就按网格切。

---

### Step 7: 输出结果

1. 向用户展示**完整生成长图**
2. 展示**切割后的独立图片列表**（标注序号和对应原始参考图）
3. 提供所有文件的下载路径
4. 告知用户使用的参数：相似度级别、分辨率、拼接模式
5. 询问用户是否满意，如需调整可：
   - 更换相似度级别重新生成
   - 更换分辨率重新生成
   - 调整提示词后重新生成

---

## 故障排查

| 问题 | 解决方案 |
|------|----------|
| linkfoxagent 未安装 | `npx clawhub@latest install linkfoxagent` |
| Pillow 未安装 | `pip install Pillow` |
| API 返回非200 | 检查 response 中的 `msg` 和 `traceId`，可能是图片太大或提示词过长 |
| 生成图片版式不匹配 | 尝试提高相似度级别，或检查 T1 版式描述是否准确 |
| 图片比例不对 | 确认 aspectRatio 参数是否正确传递 |
| 切割结果错位 | 检查 meta.json 是否与拼接时一致，确认生成图尺寸是否合理 |
| 竞品搜索无结果 | 尝试更宽泛的关键词，或换用其他搜索工具 |
