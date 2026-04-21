/* ── Etsy 爆款复刻工具 v2 - 前端逻辑 ── */

// ── State ──
let productFiles = [];
let referenceFiles = [];   // 多参考图（直接上传模式）
let referenceUrl = null;   // ListingID获取后的拼接图URL
let metaUrl = null;        // 拼接元数据URL（用于切割）

// ── DOM ──
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

// ── Tab 切换（支持3个tab: asin / upload / search）──
$$(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    $$(".tab").forEach((t) => t.classList.remove("active"));
    $$(".tab-panel").forEach((p) => p.classList.remove("active"));
    tab.classList.add("active");
    $(`#panel-${tab.dataset.tab}`).classList.add("active");
  });
});

// ── 折叠面板 ──
$("#optionalToggle").addEventListener("click", () => {
  $("#optionalBody").classList.toggle("hidden");
  $("#optionalToggle").classList.toggle("open");
});

$("#promptToggle").addEventListener("click", () => {
  $("#promptContent").classList.toggle("hidden");
  $("#promptToggle").classList.toggle("open");
});

// ── 拖拽上传工具函数 ──
function setupDropZone(zone, input, onFiles) {
  zone.addEventListener("click", () => input.click());
  zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("dragover"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("dragover"));
  zone.addEventListener("drop", (e) => {
    e.preventDefault();
    zone.classList.remove("dragover");
    onFiles([...e.dataTransfer.files].filter((f) => f.type.startsWith("image/")));
  });
  input.addEventListener("change", () => { onFiles([...input.files]); input.value = ""; });
}

// ══════════════════════════════════════════
// ── 商品A 图片上传（最多6张）──
// ══════════════════════════════════════════
setupDropZone($("#productDropZone"), $("#productInput"), (files) => {
  const toAdd = files.slice(0, 6 - productFiles.length);
  productFiles.push(...toAdd);
  renderProductPreviews();
  checkReady();
});

function renderProductPreviews() {
  const el = $("#productPreviews");
  el.innerHTML = "";
  productFiles.forEach((file, idx) => {
    const thumb = document.createElement("div");
    thumb.className = "preview-thumb";
    const img = document.createElement("img");
    img.src = URL.createObjectURL(file);
    const btn = document.createElement("button");
    btn.className = "remove-thumb";
    btn.textContent = "\u00d7";
    btn.onclick = (e) => { e.stopPropagation(); productFiles.splice(idx, 1); renderProductPreviews(); checkReady(); };
    thumb.append(img, btn);
    el.appendChild(thumb);
  });
}

// ══════════════════════════════════════════
// ── 参考图上传（最多10张，直接上传模式）──
// ══════════════════════════════════════════
setupDropZone($("#refDropZone"), $("#refInput"), (files) => {
  const toAdd = files.slice(0, 10 - referenceFiles.length);
  referenceFiles.push(...toAdd);
  referenceUrl = null;
  metaUrl = null;
  renderRefPreviews();
  // 隐藏ListingID预览（如果有）
  $("#refPreviewContainer").classList.add("hidden");
  checkReady();
});

function renderRefPreviews() {
  const el = $("#refPreviews");
  el.innerHTML = "";
  referenceFiles.forEach((file, idx) => {
    const thumb = document.createElement("div");
    thumb.className = "preview-thumb";
    const img = document.createElement("img");
    img.src = URL.createObjectURL(file);
    const btn = document.createElement("button");
    btn.className = "remove-thumb";
    btn.textContent = "\u00d7";
    btn.onclick = (e) => {
      e.stopPropagation();
      referenceFiles.splice(idx, 1);
      renderRefPreviews();
      checkReady();
    };
    thumb.append(img, btn);
    el.appendChild(thumb);
  });
}

// ── ListingID 模式下的参考图预览 ──
$("#removeRef").addEventListener("click", () => {
  referenceUrl = null;
  metaUrl = null;
  $("#refPreviewContainer").classList.add("hidden");
  checkReady();
});

function showRefPreview(url) {
  $("#refPreviewImg").src = url;
  $("#refPreviewContainer").classList.remove("hidden");
}

// ══════════════════════════════════════════
// ── ListingID 获取（支持多ListingID）──
// ══════════════════════════════════════════
$("#fetchBtn").addEventListener("click", async () => {
  const asin = $("#asinInput").value.trim();
  if (!asin) return;

  const btn = $("#fetchBtn");
  btn.disabled = true;
  btn.classList.add("loading");
  showStatus($("#fetchStatus"), "info", "正在获取 Listing 图片，预计 1-2 分钟...");

  try {
    const resp = await fetch("/api/fetch-aplus", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ listingID }),
    });
    const data = await resp.json();
    if (!resp.ok) { showStatus($("#fetchStatus"), "error", data.error || "获取失败"); return; }

    referenceUrl = data.image_url;
    metaUrl = data.meta_url || null;
    referenceFiles = [];  // 清空直接上传的
    $("#refPreviews").innerHTML = "";
    showRefPreview(data.image_url);
    const info = data.listingID_count > 1
      ? `成功！${data.listingID_count} 个ListingID，共 ${data.aplus_count} 张Listing图已拼接 (${data.width}x${data.height}, ${data.layout})`
      : `成功！${data.aplus_count} 张 A+ 图已拼接 (${data.width}x${data.height})`;
    showStatus($("#fetchStatus"), "success", info);
    checkReady();
  } catch (e) {
    showStatus($("#fetchStatus"), "error", "请求失败: " + e.message);
  } finally {
    btn.disabled = false;
    btn.classList.remove("loading");
  }
});

// ══════════════════════════════════════════
// ── 竞品搜索 ──
// ══════════════════════════════════════════
$("#searchBtn").addEventListener("click", async () => {
  const keyword = $("#searchKeyword").value.trim();
  if (!keyword) return;

  const btn = $("#searchBtn");
  btn.disabled = true;
  btn.classList.add("loading");
  showStatus($("#searchStatus"), "info", "正在搜索竞品，预计 1-3 分钟...");
  $("#searchResults").classList.add("hidden");

  try {
    const resp = await fetch("/api/search-competitors", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ keyword }),
    });
    const data = await resp.json();
    if (!resp.ok) { showStatus($("#searchStatus"), "error", data.error || "搜索失败"); return; }

    const container = $("#searchResults");
    container.innerHTML = "";

    if (data.products && data.products.length > 0) {
      showStatus($("#searchStatus"), "success", `找到 ${data.products.length} 个竞品`);
      data.products.forEach((p) => {
        const asin = p.listingID || p.ListingID || p.ListingID || "";
        const title = p.title || p.Title || p.productTitle || JSON.stringify(p).slice(0, 80);
        const item = document.createElement("div");
        item.className = "search-item";
        item.innerHTML = `
          <div class="search-item-info">
            <strong>${asin}</strong>
            <span class="search-item-title">${title.slice(0, 60)}</span>
          </div>
          <button class="btn btn-secondary btn-small" data-asin="${asin}">使用</button>
        `;
        item.querySelector("button").addEventListener("click", () => {
          $("#asinInput").value = asin;
          // 切换到ASIN tab并触发获取
          $$(".tab").forEach((t) => t.classList.remove("active"));
          $$(".tab-panel").forEach((p) => p.classList.remove("active"));
          document.querySelector('[data-tab="asin"]').classList.add("active");
          $("#panel-asin").classList.add("active");
          $("#fetchBtn").click();
        });
        container.appendChild(item);
      });
    } else if (data.raw_text) {
      showStatus($("#searchStatus"), "success", "搜索完成（文本结果）");
      const pre = document.createElement("pre");
      pre.className = "search-raw";
      pre.textContent = data.raw_text.slice(0, 2000);
      container.appendChild(pre);
    } else {
      showStatus($("#searchStatus"), "info", "未找到竞品，请尝试其他关键词");
    }
    container.classList.remove("hidden");
  } catch (e) {
    showStatus($("#searchStatus"), "error", "请求失败: " + e.message);
  } finally {
    btn.disabled = false;
    btn.classList.remove("loading");
  }
});

// ══════════════════════════════════════════
// ── 生成流程 ──
// ══════════════════════════════════════════
$("#generateBtn").addEventListener("click", async () => {
  const genBtn = $("#generateBtn");
  genBtn.disabled = true;

  // 切换右侧面板状态
  $("#emptyState").classList.add("hidden");
  $("#resultSection").classList.add("hidden");
  $("#promptSection").classList.add("hidden");
  $("#splitSection").classList.add("hidden");
  const logSection = $("#processLog");
  logSection.classList.remove("hidden");
  clearLog();

  const startTime = Date.now();

  // 读取参数
  const similarity = document.querySelector('input[name="similarity"]:checked').value;
  const resolution = document.querySelector('input[name="resolution"]:checked').value;

  // Step 1: 准备数据
  addLog("running", "准备图片数据...");
  await sleep(300);

  const formData = new FormData();
  productFiles.forEach((f) => formData.append("product_images", f));

  // 参考图来源
  if (referenceFiles.length > 0) {
    referenceFiles.forEach((f) => formData.append("reference_images", f));
  } else if (referenceUrl) {
    formData.append("reference_url", referenceUrl);
    if (metaUrl) formData.append("meta_url", metaUrl);
  }

  formData.append("product_name", $("#productName").value.trim());
  formData.append("selling_points", $("#sellingPoints").value.trim());
  formData.append("similarity", similarity);
  formData.append("resolution", resolution);

  const refCount = referenceFiles.length > 0 ? referenceFiles.length + " 张参考图" : "参考版式图";
  updateLastLog("done", `准备完成：${productFiles.length} 张商品图 + ${refCount} | 相似度:${similarity} 分辨率:${resolution}`);

  // Step 2: 构建提示词
  addLog("running", "构建生图提示词...");
  setProgress(10);
  await sleep(200);
  updateLastLog("done", "提示词构建完成");

  // Step 3: 调用 API
  addLog("running", "调用 AI 生图模型中（预计 30-120 秒）...");
  setProgress(20);

  const progressTimer = startProgressSimulation(20);

  try {
    const resp = await fetch("/api/generate", { method: "POST", body: formData });
    clearInterval(progressTimer);
    const data = await resp.json();

    if (!resp.ok) {
      updateLastLog("error", "生成失败: " + (data.error || "未知错误"));
      setProgress(0);
      showError(data.error || "生成失败");
      genBtn.disabled = false;
      return;
    }

    const elapsed = ((Date.now() - startTime) / 1000).toFixed(1);
    updateLastLog("done", `AI 生成完成 (${elapsed}s)`);
    setProgress(90);

    // Step 4: 显示提示词
    addLog("done", "生图提示词已输出");
    const promptSection = $("#promptSection");
    promptSection.classList.remove("hidden");
    $("#promptContent").textContent = data.prompt_used || "(提示词未返回)";

    // Step 5: 展示结果
    addLog("running", "加载对比结果...");
    setProgress(95);
    await sleep(300);

    const resultSection = $("#resultSection");
    resultSection.classList.remove("hidden");

    // 参考图预览（优先用后端返回的拼接图URL）
    if (data.reference_url) {
      $("#resultRefImg").src = data.reference_url;
    } else if (referenceUrl) {
      $("#resultRefImg").src = referenceUrl;
    } else if (referenceFiles.length > 0) {
      $("#resultRefImg").src = URL.createObjectURL(referenceFiles[0]);
    }
    $("#resultGenImg").src = data.generated_url;
    $("#downloadBtn").href = data.generated_url;

    // Meta info
    const simLabel = { low: "低", medium: "中", high: "高" }[data.similarity] || data.similarity;
    $("#resultMeta").textContent = `模型: ${data.model} | 参考图: ${data.ref_size} | 相似度: ${simLabel} | 分辨率: ${data.resolution} | 耗时: ${elapsed}s`;

    setupSyncScroll();

    // Step 6: 展示切割结果 + 存储切分数据
    const splitBtn = $("#splitDownloadBtn");
    splitBtn._genUrl = data.generated_url;
    splitBtn._metaUrl = data.meta_url || null;
    // 同步更新全局 metaUrl，确保客户端切分 fallback 可用
    if (data.meta_url) metaUrl = data.meta_url;
    if (data.split_urls && data.split_urls.length > 0) {
      addLog("done", `已切割为 ${data.split_urls.length} 张独立图片`);
      splitBtn._splitUrls = data.split_urls;
      const splitSection = $("#splitSection");
      const splitGrid = $("#splitGrid");
      splitGrid.innerHTML = "";
      data.split_urls.forEach((url, i) => {
        const card = document.createElement("div");
        card.className = "split-card";
        card.innerHTML = `
          <img src="${url}" alt="切割图 ${i + 1}">
          <div class="split-card-footer">
            <span>#${i + 1}</span>
            <a href="${url}" download class="btn btn-secondary btn-small">下载</a>
          </div>
        `;
        splitGrid.appendChild(card);
      });
      splitSection.classList.remove("hidden");
    } else {
      splitBtn._splitUrls = [];
    }

    updateLastLog("done", "对比结果加载完成");
    setProgress(100);

    resultSection.scrollIntoView({ behavior: "smooth", block: "start" });

  } catch (e) {
    clearInterval(progressTimer);
    updateLastLog("error", "请求失败: " + e.message);
    showError("请求失败: " + e.message);
  } finally {
    genBtn.disabled = false;
  }
});

// 重新生成
$("#regenerateBtn").addEventListener("click", () => {
  $("#resultSection").classList.add("hidden");
  $("#splitSection").classList.add("hidden");
  $("#generateBtn").click();
});

// ══════════════════════════════════════════
// ── 切分下载 ZIP ──
// ══════════════════════════════════════════

/**
 * 客户端按元数据切割图片（与 split_images.py 逻辑完全一致）
 * 按照拼接时的 rows×cols 网格切割，每块尺寸 = 原始输入图尺寸，丢弃补位空白格
 */
async function splitByMeta(genImg, meta) {
  const srcW = genImg.naturalWidth;
  const srcH = genImg.naturalHeight;
  const canvasW = meta.canvas_width;
  const canvasH = meta.canvas_height;
  const scaleX = srcW / canvasW;
  const scaleY = srcH / canvasH;
  const originalCount = meta.original_count || meta.cells.length;
  const layout = meta.layout || "vertical";

  const pieces = [];
  for (const cell of meta.cells) {
    if (cell.index >= originalCount) continue; // 跳过补位空白格

    let cw, ch;
    if (layout === "grid") {
      cw = cell.cell_w || cell.w;
      ch = cell.cell_h || cell.h;
    } else {
      cw = cell.w;
      ch = cell.h;
    }

    const x = Math.round(cell.x * scaleX);
    const y = Math.round(cell.y * scaleY);
    const w = Math.round(cw * scaleX);
    const h = Math.round(ch * scaleY);

    const sc = document.createElement("canvas");
    sc.width = w;
    sc.height = h;
    sc.getContext("2d").drawImage(genImg, x, y, w, h, 0, 0, w, h);

    pieces.push({
      name: `aplus_${String(cell.index + 1).padStart(2, "0")}.jpg`,
      data: await canvasToBytes(sc),
      w, h,
    });
  }
  return pieces;
}

$("#splitDownloadBtn").addEventListener("click", async () => {
  const btn = $("#splitDownloadBtn");
  const serverUrls = btn._splitUrls || [];
  const genUrl = btn._genUrl || $("#downloadBtn").href;
  if (!genUrl) return;

  btn.disabled = true;
  btn.textContent = "打包中...";

  try {
    const files = [];

    if (serverUrls.length > 0) {
      // 方式A: 有后端切割结果，直接下载
      const fullResp = await fetch(genUrl);
      files.push({ name: "aplus_full.jpg", data: new Uint8Array(await fullResp.arrayBuffer()) });
      for (let i = 0; i < serverUrls.length; i++) {
        const resp = await fetch(serverUrls[i]);
        files.push({ name: `aplus_${String(i + 1).padStart(2, "0")}.jpg`, data: new Uint8Array(await resp.arrayBuffer()) });
      }
    } else {
      // 方式B: 客户端按元数据切割（与后端 split_images.py 逻辑一致）
      const genImg = $("#resultGenImg");
      if (!genImg.complete || !genImg.naturalWidth) {
        await new Promise((r) => { genImg.onload = r; });
      }

      // 获取元数据
      const currentMetaUrl = btn._metaUrl || metaUrl;
      let meta = null;
      if (currentMetaUrl) {
        try {
          const metaResp = await fetch(currentMetaUrl);
          if (metaResp.ok) meta = await metaResp.json();
        } catch (e) { /* 获取元数据失败，后面会提示 */ }
      }

      if (!meta) {
        showError("无切割元数据，请使用多张参考图或通过ListingID获取参考图后再切分");
        btn.disabled = false;
        btn.textContent = "切分下载 ZIP";
        return;
      }

      // 完整图
      const fullCanvas = document.createElement("canvas");
      fullCanvas.width = genImg.naturalWidth;
      fullCanvas.height = genImg.naturalHeight;
      fullCanvas.getContext("2d").drawImage(genImg, 0, 0);
      files.push({ name: "aplus_full.jpg", data: await canvasToBytes(fullCanvas) });

      // 按元数据切割
      const pieces = await splitByMeta(genImg, meta);
      for (const p of pieces) files.push(p);

      // 显示切分预览
      const splitSection = $("#splitSection");
      const splitGrid = $("#splitGrid");
      splitGrid.innerHTML = "";
      pieces.forEach((p, i) => {
        const card = document.createElement("div");
        card.className = "split-card";
        const img = document.createElement("img");
        img.src = URL.createObjectURL(new Blob([p.data], { type: "image/jpeg" }));
        const footer = document.createElement("div");
        footer.className = "split-card-footer";
        footer.innerHTML = `<span>#${i + 1} (${p.w}×${p.h})</span>`;
        card.append(img, footer);
        splitGrid.appendChild(card);
      });
      splitSection.classList.remove("hidden");
    }

    // 打包 ZIP
    const zipBlob = createSimpleZip(files);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(zipBlob);
    a.download = "aplus_images.zip";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  } catch (e) {
    showError("打包下载失败: " + e.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "切分下载 ZIP";
  }
});

function canvasToBytes(canvas, quality = 0.95) {
  return new Promise((resolve) => {
    canvas.toBlob((blob) => {
      blob.arrayBuffer().then((buf) => resolve(new Uint8Array(buf)));
    }, "image/jpeg", quality);
  });
}

function createSimpleZip(files) {
  const enc = new TextEncoder();
  const parts = [];
  let offset = 0;
  const chunks = [];

  for (const file of files) {
    const nameBytes = enc.encode(file.name);
    const crc = crc32(file.data);
    const lfh = new ArrayBuffer(30 + nameBytes.length);
    const lv = new DataView(lfh);
    lv.setUint32(0, 0x04034b50, true);
    lv.setUint16(4, 20, true);
    lv.setUint16(8, 0, true);
    lv.setUint32(14, crc, true);
    lv.setUint32(18, file.data.length, true);
    lv.setUint32(22, file.data.length, true);
    lv.setUint16(26, nameBytes.length, true);
    new Uint8Array(lfh).set(nameBytes, 30);
    chunks.push(new Uint8Array(lfh));
    chunks.push(file.data);

    const cdh = new ArrayBuffer(46 + nameBytes.length);
    const cv = new DataView(cdh);
    cv.setUint32(0, 0x02014b50, true);
    cv.setUint16(4, 20, true);
    cv.setUint16(6, 20, true);
    cv.setUint32(16, crc, true);
    cv.setUint32(20, file.data.length, true);
    cv.setUint32(24, file.data.length, true);
    cv.setUint16(28, nameBytes.length, true);
    cv.setUint32(42, offset, true);
    new Uint8Array(cdh).set(nameBytes, 46);
    parts.push(new Uint8Array(cdh));

    offset += 30 + nameBytes.length + file.data.length;
  }

  const cdOffset = offset;
  let cdSize = 0;
  for (const p of parts) { chunks.push(p); cdSize += p.length; }

  const eocd = new ArrayBuffer(22);
  const ev = new DataView(eocd);
  ev.setUint32(0, 0x06054b50, true);
  ev.setUint16(8, files.length, true);
  ev.setUint16(10, files.length, true);
  ev.setUint32(12, cdSize, true);
  ev.setUint32(16, cdOffset, true);
  chunks.push(new Uint8Array(eocd));

  return new Blob(chunks, { type: "application/zip" });
}

const crcTable = (() => {
  const t = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let j = 0; j < 8; j++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1;
    t[i] = c;
  }
  return t;
})();

function crc32(data) {
  let crc = 0xFFFFFFFF;
  for (let i = 0; i < data.length; i++) crc = crcTable[(crc ^ data[i]) & 0xFF] ^ (crc >>> 8);
  return (crc ^ 0xFFFFFFFF) >>> 0;
}

// ══════════════════════════════════════════
// ── 工具函数 ──
// ══════════════════════════════════════════

// ── 日志系统 ──
function clearLog() {
  $("#logEntries").innerHTML = "";
  setProgress(0);
}

function addLog(status, text) {
  const el = $("#logEntries");
  const icons = { pending: "\u25cb", running: "\u25cf", done: "\u2713", error: "\u2717" };
  const entry = document.createElement("div");
  entry.className = "log-entry";
  entry.innerHTML = `
    <span class="log-icon ${status}">${icons[status]}</span>
    <span class="log-text">${text}</span>
    <span class="log-time">${new Date().toLocaleTimeString("zh-CN", { hour12: false })}</span>
  `;
  el.appendChild(entry);
  entry.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function updateLastLog(status, text) {
  const entries = $$("#logEntries .log-entry");
  if (entries.length === 0) return;
  const last = entries[entries.length - 1];
  const icons = { pending: "\u25cb", running: "\u25cf", done: "\u2713", error: "\u2717" };
  last.querySelector(".log-icon").className = `log-icon ${status}`;
  last.querySelector(".log-icon").textContent = icons[status];
  last.querySelector(".log-text").textContent = text;
}

// ── 同步滚动 ──
function setupSyncScroll() {
  const refBox = $("#refBox");
  const genBox = $("#genBox");
  let syncing = false;
  function sync(src, tgt) {
    if (syncing) return;
    syncing = true;
    const r = src.scrollTop / (src.scrollHeight - src.clientHeight || 1);
    tgt.scrollTop = r * (tgt.scrollHeight - tgt.clientHeight);
    syncing = false;
  }
  refBox.addEventListener("scroll", () => sync(refBox, genBox));
  genBox.addEventListener("scroll", () => sync(genBox, refBox));
}

// ── 进度模拟 ──
function startProgressSimulation(start) {
  let p = start;
  return setInterval(() => {
    if (p < 88) { p += Math.random() * 2.5; setProgress(p); }
  }, 2500);
}

// ── Helpers ──
function setProgress(pct) {
  $("#progressFill").style.width = Math.min(pct, 100) + "%";
}

function showStatus(el, type, msg) {
  el.className = `status-msg ${type}`;
  el.textContent = msg;
  el.classList.remove("hidden");
}

function showError(msg) {
  $("#errorMsg").textContent = msg;
  const toast = $("#errorToast");
  toast.classList.remove("hidden");
  setTimeout(() => toast.classList.add("hidden"), 8000);
}

function checkReady() {
  const hasProduct = productFiles.length > 0;
  const hasRef = referenceUrl || referenceFiles.length > 0;
  $("#generateBtn").disabled = !(hasProduct && hasRef);
}

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

// ── Toast ──
$("#closeToast").addEventListener("click", () => $("#errorToast").classList.add("hidden"));
