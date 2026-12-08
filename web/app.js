(() => {
  const $ = (id) => document.getElementById(id);

  const FAV_KEY = "omnihan_favorites_v1";
  const HIST_KEY = "omnihan_history_v1";
  const MAX_HISTORY = 50;

  // State
  let currentMode = "general";
  let currentDrawMode = "rare";
  let currentImgEngine = "hybrid";
  let currentDrawEngine = "hybrid";
  let currentFontStyle = "sans";
  let currentCharInfo = null;
  let lastFullText = "";
  let loadedImage = null;
  let cropRect = null;
  let detectedBoxes = []; // [{x,y,w,h,text,confidence}] normalized 0..1
  let isDraggingCrop = false;
  let cropStart = null;
  let didDragMove = false;

  // Handwriting state
  let drawStrokes = [];
  let activeStroke = null;
  let strokeWidth = 11;

  // LocalStorage helpers for Favorites & History
  function readStore(key) {
    try {
      const parsed = JSON.parse(localStorage.getItem(key) || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  function writeStore(key, arr) {
    try {
      localStorage.setItem(key, JSON.stringify(arr));
    } catch {
      // Ignore storage quota errors
    }
  }

  function isFavorited(ch) {
    return readStore(FAV_KEY).some((x) => x.char === ch);
  }

  function recordHistory(info) {
    if (!info || !info.char) return;
    const list = readStore(HIST_KEY).filter((x) => x.char !== info.char);
    list.unshift({
      char: info.char,
      pinyin: info.pinyin || "",
      hex: info.hex || "",
      ts: Date.now(),
    });
    writeStore(HIST_KEY, list.slice(0, MAX_HISTORY));
    renderNotebook();
  }

  function toggleFavorite(info) {
    if (!info || !info.char) return;
    let favs = readStore(FAV_KEY);
    if (favs.some((x) => x.char === info.char)) {
      favs = favs.filter((x) => x.char !== info.char);
    } else {
      favs.unshift({
        char: info.char,
        pinyin: info.pinyin || "",
        hex: info.hex || "",
        block: info.block || "",
        ids: (info.ids || [])[0] || "",
        zh: (info.zh_explanation || "").split("\n")[0] || "",
        def: info.definition || "",
        ts: Date.now(),
      });
    }
    writeStore(FAV_KEY, favs);
    updateFavButton();
    renderNotebook();
  }

  function updateFavButton() {
    const btn = $("favToggleBtn");
    if (!currentCharInfo) return;
    const active = isFavorited(currentCharInfo.char);
    btn.textContent = active ? "★ 已收藏" : "☆ 收藏";
    btn.classList.toggle("fav-active", active);
  }

  function renderNotebook() {
    const favs = readStore(FAV_KEY);
    const hist = readStore(HIST_KEY);
    $("favCountBadge").textContent = String(favs.length);

    const favGrid = $("favGrid");
    favGrid.innerHTML = "";
    if (!favs.length) {
      favGrid.innerHTML = '<div class="nb-empty">还没有收藏生僻字，点右侧字卡上的「☆ 收藏」即可加入</div>';
    } else {
      favs.forEach((item) => {
        const card = document.createElement("div");
        card.className = "nb-item";
        card.innerHTML = `
          <button type="button" class="nb-del" title="移除">×</button>
          <div class="g">${item.char}</div>
          <div class="p">${item.pinyin || item.hex}</div>
        `;
        card.addEventListener("click", (e) => {
          if (e.target.closest(".nb-del")) {
            writeStore(
              FAV_KEY,
              readStore(FAV_KEY).filter((x) => x.char !== item.char)
            );
            updateFavButton();
            renderNotebook();
            return;
          }
          loadAndRenderChar(item.char, "", false);
        });
        favGrid.appendChild(card);
      });
    }

    const histGrid = $("histGrid");
    histGrid.innerHTML = "";
    if (!hist.length) {
      histGrid.innerHTML = '<div class="nb-empty">暂无历史记录，识字或查字后会自动记录在这里</div>';
    } else {
      hist.forEach((item) => {
        const card = document.createElement("div");
        card.className = "nb-item";
        card.innerHTML = `
          <div class="g">${item.char}</div>
          <div class="p">${item.pinyin || item.hex}</div>
        `;
        card.addEventListener("click", () => loadAndRenderChar(item.char, "", false));
        histGrid.appendChild(card);
      });
    }
  }

  // 1. Dynamically load available open-source full-CJK fonts
  async function initFontsAndHealth() {
    try {
      const [healthRes, fontsRes] = await Promise.all([
        fetch("/api/health").then((r) => r.json()),
        fetch("/api/fonts").then((r) => r.json()),
      ]);

      if (!document.getElementById("omnihan-font-faces")) {
        const styleEl = document.createElement("style");
        styleEl.id = "omnihan-font-faces";
        const rules = (fontsRes.fonts || [])
          .filter((f) => f.available)
          .map(
            (f) => `@font-face {
              font-family: "${f.family}";
              src: url("${f.url}");
              font-weight: ${f.weight};
              font-display: swap;
            }`
          );
        styleEl.textContent = rules.join("\n");
        document.head.appendChild(styleEl);
      }

      const dictEl = $("dictStatus");
      dictEl.classList.remove("ok", "warn");
      if (healthRes.auth_required && !healthRes.authenticated) {
        dictEl.textContent = "已开启口令保护";
        dictEl.classList.add("warn");
        $("authOverlay").classList.remove("hidden");
        $("authCodeInput").focus();
      } else if (healthRes.dictionary?.available) {
        const zhCnt = healthRes.dictionary.zh_total;
        dictEl.textContent = zhCnt
          ? `字库 ${healthRes.dictionary.total.toLocaleString()} 字 · 中文 ${zhCnt.toLocaleString()}`
          : `离线字库 ${healthRes.dictionary.total.toLocaleString()} 字`;
        dictEl.classList.add("ok");
        const urlParams = new URLSearchParams(window.location.search);
        const paramChar = (urlParams.get("char") || "").trim();
        const paramQ = (urlParams.get("q") || "").trim();
        if (paramChar) {
          const firstCp = Array.from(paramChar)[0];
          loadAndRenderChar(firstCp, "", true);
        } else if (paramQ) {
          const searchTab = document.querySelector('.tab[data-tab="search"]');
          if (searchTab) searchTab.click();
          $("searchInput").value = paramQ;
          runSearch();
          if (Array.from(paramQ).length === 1) {
            loadAndRenderChar(paramQ, "", true);
          }
        } else {
          loadAndRenderChar("萬", "", false);
        }
      } else {
        dictEl.textContent = "离线字典未构建";
        dictEl.classList.add("warn");
      }

      const glyphEl = $("glyphStatus");
      glyphEl.classList.remove("ok", "warn");
      if (healthRes.glyph_index?.available) {
        const u = healthRes.glyph_index.unique_chars;
        glyphEl.textContent = u ? `字形向量 ${u.toLocaleString()} 字` : "字形向量已就绪";
        glyphEl.classList.add("ok");
      } else {
        glyphEl.textContent = "字形向量未构建";
        glyphEl.classList.add("warn");
      }

      const fontEl = $("fontStatus");
      fontEl.classList.remove("ok", "warn");
      fontEl.textContent = `全字库 ${healthRes.fonts_available}/${healthRes.fonts_total} 就绪`;
      fontEl.classList.add(healthRes.fonts_available > 0 ? "ok" : "warn");

      const apiEl = $("apiStatus");
      apiEl.classList.remove("ok", "warn");
      if (healthRes.gemini_configured) {
        apiEl.textContent = `Gemini · ${healthRes.gemini_model}`;
        apiEl.classList.add("ok");
      } else {
        apiEl.textContent = "未配 Gemini Key（纯离线可用）";
        apiEl.classList.add("warn");
      }
    } catch (err) {
      showNotice(`无法连接后端服务：${err.message}`);
    }
  }

  $("authForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = $("authError");
    const btn = $("authSubmitBtn");
    errEl.classList.add("hidden");
    btn.disabled = true;
    btn.textContent = "验证中…";
    try {
      const resp = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: $("authCodeInput").value }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.detail || "口令验证失败");
      }
      $("authOverlay").classList.add("hidden");
      $("authCodeInput").value = "";
      await initFontsAndHealth();
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "解锁进入";
    }
  });

  function showNotice(msg) {
    const box = $("noticeBox");
    if (!msg) {
      box.classList.add("hidden");
      box.textContent = "";
      return;
    }
    box.textContent = msg;
    box.classList.remove("hidden");
  }

  // 2. Tabs
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      $(`pane-${btn.dataset.tab}`).classList.add("active");
      if (btn.dataset.tab === "notebook") {
        renderNotebook();
      }
    });
  });

  // Mode & Engine chips
  $("modeRow").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    $("modeRow").querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    currentMode = chip.dataset.mode;
  });

  $("imgEngineRow").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    $("imgEngineRow").querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    currentImgEngine = chip.dataset.engine;
  });

  $("drawModeRow").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    $("drawModeRow").querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    currentDrawMode = chip.dataset.mode;
  });

  $("drawEngineRow").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    $("drawEngineRow").querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    currentDrawEngine = chip.dataset.engine;
  });

  // Font style switcher (Sans / Serif / Kai)
  function applyModernHeroFont(styleKey) {
    if (typeof stopStrokeOverlay === "function") {
      stopStrokeOverlay();
    }
    currentFontStyle = styleKey;
    const hero = $("heroGlyph");
    hero.style.fontFamily = "";
    hero.classList.remove("font-sans", "font-serif", "font-kai");
    hero.classList.add(`font-${currentFontStyle}`);
    if (currentCharInfo) {
      hero.textContent = currentCharInfo.char;
    }
    $("heroScriptTag").classList.add("hidden");
    $("calligraphyGrid").querySelectorAll(".callig-card").forEach((c) => c.classList.remove("active"));
  }

  $("fontSwitcher").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    $("fontSwitcher").querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    applyModernHeroFont(chip.dataset.font);
  });

  // 3. Image upload, mobile camera, paste (Cmd+V), cropper & auto box detection
  const imgCanvas = $("imageCanvas");
  const imgCtx = imgCanvas.getContext("2d");

  function loadImageBlob(blob) {
    const url = URL.createObjectURL(blob);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      loadedImage = img;
      cropRect = null;
      detectedBoxes = [];
      const maxW = 540;
      const maxH = 380;
      const scale = Math.min(maxW / img.width, maxH / img.height, 1);
      imgCanvas.width = Math.max(1, Math.round(img.width * scale));
      imgCanvas.height = Math.max(1, Math.round(img.height * scale));
      $("dropzoneEmpty").classList.add("hidden");
      $("cropStage").classList.remove("hidden");
      drawImageStage();
      showNotice("");
    };
    img.src = url;
  }

  function drawImageStage() {
    if (!loadedImage) return;
    imgCtx.clearRect(0, 0, imgCanvas.width, imgCanvas.height);
    imgCtx.drawImage(loadedImage, 0, 0, imgCanvas.width, imgCanvas.height);

    // Draw RapidOCR detected boxes if present
    if (detectedBoxes.length) {
      for (const box of detectedBoxes) {
        const bx = box.x * imgCanvas.width;
        const by = box.y * imgCanvas.height;
        const bw = box.w * imgCanvas.width;
        const bh = box.h * imgCanvas.height;
        const lowConf = (box.confidence || 0) < 0.85;
        imgCtx.save();
        imgCtx.strokeStyle = lowConf ? "#b83b2a" : "#256f46";
        imgCtx.lineWidth = lowConf ? 2 : 1.5;
        imgCtx.setLineDash([4, 3]);
        imgCtx.strokeRect(bx, by, bw, bh);
        imgCtx.restore();
      }
    }

    if (cropRect && Math.abs(cropRect.w) > 6 && Math.abs(cropRect.h) > 6) {
      const rx = cropRect.w >= 0 ? cropRect.x : cropRect.x + cropRect.w;
      const ry = cropRect.h >= 0 ? cropRect.y : cropRect.y + cropRect.h;
      const rw = Math.abs(cropRect.w);
      const rh = Math.abs(cropRect.h);
      imgCtx.fillStyle = "rgba(0, 0, 0, 0.28)";
      imgCtx.fillRect(0, 0, imgCanvas.width, imgCanvas.height);
      imgCtx.drawImage(
        loadedImage,
        (rx / imgCanvas.width) * loadedImage.width,
        (ry / imgCanvas.height) * loadedImage.height,
        (rw / imgCanvas.width) * loadedImage.width,
        (rh / imgCanvas.height) * loadedImage.height,
        rx,
        ry,
        rw,
        rh
      );
      imgCtx.strokeStyle = "#b83b2a";
      imgCtx.lineWidth = 2.2;
      imgCtx.strokeRect(rx, ry, rw, rh);
      $("cropHint").textContent = `已选中局部 (${Math.round(rw)}×${Math.round(rh)})，点「开始识别」精准识别此区域`;
    } else if (detectedBoxes.length) {
      $("cropHint").textContent = `已检测到 ${detectedBoxes.length} 个文字框：点击任意框即可选中精识，或手动拖拽框选`;
    } else {
      $("cropHint").textContent = "拖动鼠标可框选局部，或点右侧「自动检测文字框」";
    }
  }

  function canvasPoint(canvas, evt) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((evt.clientX - rect.left) / rect.width) * canvas.width,
      y: ((evt.clientY - rect.top) / rect.height) * canvas.height,
    };
  }

  imgCanvas.addEventListener("pointerdown", (e) => {
    if (!loadedImage) return;
    isDraggingCrop = true;
    didDragMove = false;
    cropStart = canvasPoint(imgCanvas, e);
    imgCanvas.setPointerCapture(e.pointerId);
  });

  imgCanvas.addEventListener("pointermove", (e) => {
    if (!isDraggingCrop || !cropStart) return;
    const pt = canvasPoint(imgCanvas, e);
    if (Math.hypot(pt.x - cropStart.x, pt.y - cropStart.y) > 6) {
      didDragMove = true;
      cropRect = {
        x: cropStart.x,
        y: cropStart.y,
        w: pt.x - cropStart.x,
        h: pt.y - cropStart.y,
      };
      drawImageStage();
    }
  });

  imgCanvas.addEventListener("pointerup", (e) => {
    if (!isDraggingCrop) return;
    isDraggingCrop = false;
    if (!didDragMove && detectedBoxes.length) {
      // Check if user clicked inside one of the auto-detected text boxes
      const pt = canvasPoint(imgCanvas, e);
      const nx = pt.x / imgCanvas.width;
      const ny = pt.y / imgCanvas.height;
      const hit = detectedBoxes.find(
        (b) => nx >= b.x && nx <= b.x + b.w && ny >= b.y && ny <= b.y + b.h
      );
      if (hit) {
        const pad = 4;
        cropRect = {
          x: Math.max(0, hit.x * imgCanvas.width - pad),
          y: Math.max(0, hit.y * imgCanvas.height - pad),
          w: Math.min(imgCanvas.width, hit.w * imgCanvas.width + pad * 2),
          h: Math.min(imgCanvas.height, hit.h * imgCanvas.height + pad * 2),
        };
        drawImageStage();
        if (hit.text) {
          renderInteractiveFullText(hit.text);
          $("fullTextSummary").textContent = `已选中文字框（离线初识置信度 ${Math.round(hit.confidence * 100)}%），点击「开始识别」可进行双引擎精识`;
          $("fullTextCard").classList.remove("hidden");
        }
        return;
      }
    }
    if (cropRect && (Math.abs(cropRect.w) <= 6 || Math.abs(cropRect.h) <= 6)) {
      cropRect = null;
      drawImageStage();
    }
  });

  $("detectBoxesBtn").addEventListener("click", async () => {
    if (!loadedImage) return;
    const btn = $("detectBoxesBtn");
    const oldText = btn.textContent;
    btn.disabled = true;
    btn.textContent = "检测中…";
    showNotice("");
    try {
      const fullBlob = await getFullImageBlob();
      const form = new FormData();
      form.append("image", fullBlob, "page.png");
      form.append("invert", String($("optInvert").checked));
      const resp = await fetch("/api/detect", { method: "POST", body: form });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
      detectedBoxes = data.boxes || [];
      cropRect = null;
      drawImageStage();
      if (data.full_text) {
        renderInteractiveFullText(data.full_text);
        $("fullTextSummary").textContent = `RapidOCR 离线检测到 ${detectedBoxes.length} 处文字框（点击图上任意框可局部精识，点击下方任意字可直接查字卡）`;
        $("fullTextCard").classList.remove("hidden");
      } else {
        showNotice("未检测到明显印刷文字行，可手动拖拽框选单字后直接点「开始识别」。");
      }
    } catch (err) {
      showNotice(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = oldText;
    }
  });

  $("clearCropBtn").addEventListener("click", () => {
    cropRect = null;
    drawImageStage();
  });

  $("resetImgBtn").addEventListener("click", () => {
    loadedImage = null;
    cropRect = null;
    detectedBoxes = [];
    $("fileInput").value = "";
    $("cameraInput").value = "";
    $("cropStage").classList.add("hidden");
    $("dropzoneEmpty").classList.remove("hidden");
  });

  $("pickFileBtn").addEventListener("click", () => $("fileInput").click());
  $("cameraBtn").addEventListener("click", () => $("cameraInput").click());

  $("fileInput").addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (file) loadImageBlob(file);
  });

  $("cameraInput").addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (file) loadImageBlob(file);
  });

  const dropzone = $("dropzone");
  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    const file = e.dataTransfer?.files?.[0];
    if (file && file.type.startsWith("image/")) loadImageBlob(file);
  });

  window.addEventListener("paste", (e) => {
    const items = e.clipboardData?.items || [];
    for (const item of items) {
      if (item.type.startsWith("image/")) {
        const blob = item.getAsFile();
        if (blob) {
          document.querySelector('.tab[data-tab="image"]').click();
          loadImageBlob(blob);
          e.preventDefault();
          break;
        }
      }
    }
  });

  async function getFullImageBlob() {
    if (!loadedImage) return null;
    const out = document.createElement("canvas");
    out.width = loadedImage.width;
    out.height = loadedImage.height;
    out.getContext("2d").drawImage(loadedImage, 0, 0);
    return new Promise((resolve) => out.toBlob(resolve, "image/png"));
  }

  async function getSelectedImageBlob() {
    if (!loadedImage) return null;
    const out = document.createElement("canvas");
    const ctx = out.getContext("2d");
    if (cropRect && Math.abs(cropRect.w) > 6 && Math.abs(cropRect.h) > 6) {
      const rx = cropRect.w >= 0 ? cropRect.x : cropRect.x + cropRect.w;
      const ry = cropRect.h >= 0 ? cropRect.y : cropRect.y + cropRect.h;
      const rw = Math.abs(cropRect.w);
      const rh = Math.abs(cropRect.h);
      const sx = Math.max(0, Math.round((rx / imgCanvas.width) * loadedImage.width));
      const sy = Math.max(0, Math.round((ry / imgCanvas.height) * loadedImage.height));
      const sw = Math.max(1, Math.round((rw / imgCanvas.width) * loadedImage.width));
      const sh = Math.max(1, Math.round((rh / imgCanvas.height) * loadedImage.height));
      out.width = sw;
      out.height = sh;
      ctx.drawImage(loadedImage, sx, sy, sw, sh, 0, 0, sw, sh);
    } else {
      out.width = loadedImage.width;
      out.height = loadedImage.height;
      ctx.drawImage(loadedImage, 0, 0);
    }
    return new Promise((resolve) => out.toBlob(resolve, "image/png"));
  }

  // 4. Handwriting Canvas
  const drawCanvas = $("drawCanvas");
  const drawCtx = drawCanvas.getContext("2d");

  function redrawHandwriting() {
    drawCtx.clearRect(0, 0, drawCanvas.width, drawCanvas.height);
    drawCtx.lineCap = "round";
    drawCtx.lineJoin = "round";
    drawCtx.strokeStyle = "#161513";
    for (const stroke of drawStrokes) {
      if (!stroke.points.length) continue;
      drawCtx.lineWidth = stroke.width;
      drawCtx.beginPath();
      drawCtx.moveTo(stroke.points[0].x, stroke.points[0].y);
      for (let i = 1; i < stroke.points.length; i++) {
        drawCtx.lineTo(stroke.points[i].x, stroke.points[i].y);
      }
      if (stroke.points.length === 1) {
        drawCtx.lineTo(stroke.points[0].x + 0.5, stroke.points[0].y + 0.5);
      }
      drawCtx.stroke();
    }
  }

  drawCanvas.addEventListener("pointerdown", (e) => {
    const pt = canvasPoint(drawCanvas, e);
    activeStroke = { width: strokeWidth, points: [pt] };
    drawStrokes.push(activeStroke);
    drawCanvas.setPointerCapture(e.pointerId);
    redrawHandwriting();
  });

  drawCanvas.addEventListener("pointermove", (e) => {
    if (!activeStroke) return;
    activeStroke.points.push(canvasPoint(drawCanvas, e));
    redrawHandwriting();
  });

  drawCanvas.addEventListener("pointerup", () => {
    activeStroke = null;
  });

  document.querySelectorAll(".stroke-sizes .chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.querySelectorAll(".stroke-sizes .chip").forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      strokeWidth = Number(chip.dataset.size) || 11;
    });
  });

  $("undoDrawBtn").addEventListener("click", () => {
    drawStrokes.pop();
    redrawHandwriting();
  });

  $("clearDrawBtn").addEventListener("click", () => {
    drawStrokes = [];
    redrawHandwriting();
  });

  async function getHandwritingBlob() {
    if (!drawStrokes.length) return null;
    const out = document.createElement("canvas");
    out.width = drawCanvas.width;
    out.height = drawCanvas.height;
    const ctx = out.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, out.width, out.height);
    ctx.drawImage(drawCanvas, 0, 0);
    return new Promise((resolve) => out.toBlob(resolve, "image/png"));
  }

  // 5. Recognize API call (Dual-engine / Pro / Offline)
  async function runRecognition(blob, { mode, engine, hint, invert, enhance, buttonEl }) {
    if (!blob) {
      showNotice("请先上传/粘贴图片，或在手写板上写下汉字。");
      return;
    }
    showNotice("");
    const origText = buttonEl.textContent;
    buttonEl.disabled = true;
    buttonEl.textContent = engine === "offline" ? "离线检索中…" : "双引擎识别中…";

    try {
      const form = new FormData();
      form.append("image", blob, "input.png");
      form.append("mode", mode);
      form.append("engine", engine || "hybrid");
      form.append("hint", hint || "");
      form.append("invert", String(Boolean(invert)));
      form.append("enhance_contrast", String(Boolean(enhance)));

      const resp = await fetch("/api/recognize", { method: "POST", body: form });
      const data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.detail || `HTTP ${resp.status}`);
      }
      renderRecognitionResult(data);
    } catch (err) {
      showNotice(err.message);
    } finally {
      buttonEl.disabled = false;
      buttonEl.textContent = origText;
    }
  }

  $("recognizeImgBtn").addEventListener("click", async () => {
    const blob = await getSelectedImageBlob();
    await runRecognition(blob, {
      mode: currentMode,
      engine: currentImgEngine,
      hint: $("userHint").value,
      invert: $("optInvert").checked,
      enhance: $("optContrast").checked,
      buttonEl: $("recognizeImgBtn"),
    });
  });

  $("recognizeDrawBtn").addEventListener("click", async () => {
    const blob = await getHandwritingBlob();
    await runRecognition(blob, {
      mode: currentDrawMode,
      engine: currentDrawEngine,
      hint: $("drawHint").value,
      invert: false,
      enhance: false,
      buttonEl: $("recognizeDrawBtn"),
    });
  });

  let lastClassical = null;
  let classicalVerticalMode = false;

  function renderClickableChars(container, text, reasonLabel) {
    container.innerHTML = "";
    for (const ch of Array.from(text || "")) {
      const cp = ch.codePointAt(0);
      if (cp >= 0x2e80 && cp !== 0x3000 && !(cp >= 0x3001 && cp <= 0x303f) && !(cp >= 0xff00 && cp <= 0xffef)) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "ft-char";
        btn.textContent = ch;
        btn.title = `点击查看「${ch}」七体字卡`;
        btn.addEventListener("click", () => {
          container.querySelectorAll(".ft-char").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          loadAndRenderChar(ch, reasonLabel);
        });
        container.appendChild(btn);
      } else {
        const span = document.createElement("span");
        span.className = "ft-plain";
        span.textContent = ch;
        container.appendChild(span);
      }
    }
  }

  function renderInteractiveFullText(text) {
    lastFullText = text || "";
    renderClickableChars($("fullTextBody"), lastFullText, "来自完整识别文本点选");
  }

  function renderClassicalCard(classical) {
    const card = $("classicalCard");
    if (!classical || !(classical.punctuated_text || classical.vernacular_zh)) {
      lastClassical = null;
      card.classList.add("hidden");
      return;
    }
    lastClassical = classical;
    card.classList.remove("hidden");
    $("classicalOrderBadge").textContent = classical.reading_order || (classical.is_vertical ? "从右至左竖排" : "古文句读");
    classicalVerticalMode = Boolean(classical.is_vertical);
    const punctEl = $("classicalPunct");
    punctEl.classList.toggle("vertical-mode", classicalVerticalMode);
    $("toggleVerticalBtn").textContent = classicalVerticalMode ? "横排阅读" : "竖排宣纸";
    renderClickableChars(
      punctEl,
      classical.punctuated_text || classical.original_text || "",
      "来自古籍句读点选"
    );

    const vernWrap = $("classicalVernWrap");
    if (classical.vernacular_zh) {
      vernWrap.classList.remove("hidden");
      $("classicalVern").textContent = classical.vernacular_zh;
    } else {
      vernWrap.classList.add("hidden");
    }

    const notesWrap = $("classicalNotesWrap");
    const notesList = $("classicalNotes");
    notesList.innerHTML = "";
    const notes = classical.notes || [];
    if (notes.length) {
      notes.forEach((n) => {
        const li = document.createElement("li");
        li.textContent = n;
        notesList.appendChild(li);
      });
      notesWrap.classList.remove("hidden");
    } else {
      notesWrap.classList.add("hidden");
    }
  }

  function renderRecognitionResult(data) {
    if (data.full_text || data.summary) {
      renderInteractiveFullText(data.full_text || "");
      const modelTag = data.model ? ` [${data.model}]` : "";
      $("fullTextSummary").textContent = data.summary ? `识别要点：${data.summary}${modelTag}` : modelTag;
      $("fullTextCard").classList.remove("hidden");
    } else {
      $("fullTextCard").classList.add("hidden");
    }
    renderClassicalCard(data.classical || null);

    const strip = $("candidatesStrip");
    strip.innerHTML = "";
    const cands = data.candidates || [];
    if (cands.length) {
      $("candidatesWrap").classList.remove("hidden");
      cands.forEach((cand, idx) => {
        const el = document.createElement("button");
        el.type = "button";
        el.className = `cand-card${idx === 0 ? " active" : ""}`;
        el.innerHTML = `
          <div class="cand-glyph">${cand.char}</div>
          <div class="cand-conf">${Math.round((cand.confidence || 0) * 100)}%</div>
        `;
        el.addEventListener("click", () => {
          strip.querySelectorAll(".cand-card").forEach((c) => c.classList.remove("active"));
          el.classList.add("active");
          if (cand.dict) {
            renderCharCard(cand.dict, cand.reason, [], true);
          } else {
            loadAndRenderChar(cand.char, cand.reason);
          }
        });
        strip.appendChild(el);
      });
      if (cands[0].dict) {
        renderCharCard(cands[0].dict, cands[0].reason, [], true);
      } else {
        loadAndRenderChar(cands[0].char, cands[0].reason);
      }
    } else {
      $("candidatesWrap").classList.add("hidden");
    }

    // 100k visual glyph similarity strip
    const glyphMatches = data.glyph_matches || [];
    if (glyphMatches.length) {
      const row = $("glyphMatchesRow");
      row.innerHTML = "";
      glyphMatches.forEach((gm) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "mini-char";
        btn.innerHTML = `${gm.char}<span class="tag">${Math.round((gm.similarity || 0) * 100)}%</span>`;
        btn.title = `${gm.char} (${gm.hex}) 字形相似度 ${Math.round((gm.similarity || 0) * 100)}%`;
        btn.addEventListener("click", () => {
          const reason = `10 万字形视觉检索召回（相似度 ${Math.round((gm.similarity || 0) * 100)}%）`;
          if (gm.dict) {
            renderCharCard(gm.dict, reason, [], true);
          } else {
            loadAndRenderChar(gm.char, reason);
          }
        });
        row.appendChild(btn);
      });
      $("glyphMatchesWrap").classList.remove("hidden");
    } else {
      $("glyphMatchesWrap").classList.add("hidden");
    }

    // IDS cross-check strip
    const idsMatches = data.ids_matches || [];
    if (data.ids_hint && idsMatches.length) {
      $("idsHintCode").textContent = data.ids_hint;
      const row = $("idsCrossRow");
      row.innerHTML = "";
      idsMatches.forEach((item) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "mini-char";
        btn.innerHTML = `${item.char}<span class="tag">${item.pinyin || item.hex}</span>`;
        btn.addEventListener("click", () => loadAndRenderChar(item.char, `通过 IDS 拆字线索 ${data.ids_hint} 匹配`));
        row.appendChild(btn);
      });
      $("idsCrossWrap").classList.remove("hidden");
    } else {
      $("idsCrossWrap").classList.add("hidden");
    }
  }

  // 6. Offline Dictionary Search & Character Card
  async function runSearch() {
    const q = $("searchInput").value.trim();
    const strokes = $("strokeInput").value.trim();
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (strokes) params.set("strokes", strokes);
    params.set("limit", "60");

    const res = await fetch(`/api/search?${params.toString()}`).then((r) => r.json());
    const items = res.items || [];
    $("searchMeta").textContent = `模式：${res.mode} · 共匹配 ${items.length} 个候选（点击任意字查看完整字卡）`;

    const grid = $("searchGrid");
    grid.innerHTML = "";
    items.forEach((item) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "grid-char";
      btn.innerHTML = `
        <div class="g">${item.char}</div>
        <div class="p">${item.pinyin || item.hex}</div>
      `;
      btn.addEventListener("click", () => loadAndRenderChar(item.char));
      grid.appendChild(btn);
    });
    if (items.length === 1) {
      loadAndRenderChar(items[0].char);
    }
  }

  $("searchBtn").addEventListener("click", runSearch);
  $("searchInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") runSearch();
  });

  document.querySelectorAll(".sample-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.dataset.char) {
        loadAndRenderChar(btn.dataset.char);
      } else if (btn.dataset.q) {
        $("searchInput").value = btn.dataset.q;
        $("strokeInput").value = "";
        runSearch();
      }
    });
  });

  async function loadAndRenderChar(ch, reason = "", saveHist = true) {
    try {
      const res = await fetch(`/api/char/${encodeURIComponent(ch)}`).then((r) => r.json());
      if (res.item) {
        renderCharCard(res.item, reason, res.containing || [], saveHist);
      }
    } catch (err) {
      showNotice(`查字失败：${err.message}`);
    }
  }

  function renderCalligraphyPanel(info) {
    const grid = $("calligraphyGrid");
    const wrap = $("calligraphyWrap");
    grid.innerHTML = "";
    const scripts = info.calligraphy || [];
    if (!scripts.length) {
      wrap.classList.add("hidden");
      return;
    }
    wrap.classList.remove("hidden");

    scripts.forEach((sc) => {
      const card = document.createElement("button");
      card.type = "button";
      card.className = `callig-card${sc.available ? "" : " disabled"}`;
      card.title = sc.available
        ? `${sc.label} · ${sc.font_name}${sc.via ? `（以${sc.via}体「${sc.display_char}」呈现）` : ""} — 点击放大赏析`
        : `${sc.label}（${sc.font_name}）暂未收录此字`;

      if (sc.available) {
        const viaHtml = sc.via ? `<span class="callig-via">${sc.via}</span>` : "";
        card.innerHTML = `
          ${viaHtml}
          <div class="callig-glyph" style="font-family: '${sc.font_family}', serif;">${sc.display_char}</div>
          <div class="callig-label">${sc.label}</div>
          <div class="callig-era">${sc.era}</div>
        `;
        card.addEventListener("click", () => {
          stopStrokeOverlay();
          const isAlreadyActive = card.classList.contains("active");
          grid.querySelectorAll(".callig-card").forEach((c) => c.classList.remove("active"));
          if (isAlreadyActive) {
            applyModernHeroFont(currentFontStyle);
            $("fontSwitcher").querySelectorAll(".chip").forEach((c) => {
              c.classList.toggle("active", c.dataset.font === currentFontStyle);
            });
            return;
          }
          card.classList.add("active");
          $("fontSwitcher").querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
          const hero = $("heroGlyph");
          hero.textContent = sc.display_char;
          hero.style.fontFamily = `'${sc.font_family}', serif`;
          const tag = $("heroScriptTag");
          tag.textContent = sc.via ? `${sc.label}·${sc.via}` : sc.label;
          tag.classList.remove("hidden");
        });
      } else {
        card.disabled = true;
        card.innerHTML = `
          <div class="callig-glyph missing">未收录</div>
          <div class="callig-label">${sc.label}</div>
          <div class="callig-era">${sc.era}</div>
        `;
      }
      grid.appendChild(card);
    });
  }

  function renderCharCard(info, reason = "", containing = [], saveHist = true) {
    stopStrokeOverlay();
    currentCharInfo = info;
    if (saveHist) {
      recordHistory(info);
    }
    updateFavButton();

    applyModernHeroFont(currentFontStyle);
    $("fontSwitcher").querySelectorAll(".chip").forEach((c) => {
      c.classList.toggle("active", c.dataset.font === currentFontStyle);
    });
    $("heroGlyph").textContent = info.char;
    $("heroPinyin").textContent = info.pinyin || "（暂无标准普通话读音）";
    $("heroHex").textContent = info.hex;
    $("heroBlock").textContent = info.block;
    $("speakCantoneseBtn").classList.toggle("hidden", !info.cantonese);
    const hasStrokes = Boolean(info.has_strokes);
    $("strokeAnimBtn").classList.toggle("hidden", !hasStrokes);
    $("strokeTraceBtn").classList.toggle("hidden", !hasStrokes);
    renderCalligraphyPanel(info);

    const reasonEl = $("heroReason");
    if (reason) {
      reasonEl.textContent = `识别依据：${reason}`;
      reasonEl.classList.remove("hidden");
    } else {
      reasonEl.classList.add("hidden");
    }

    const radText = info.radical_char
      ? `${info.radical_char} (第 ${info.radical_num} 部)${info.additional_strokes != null ? ` + ${info.additional_strokes} 画` : ""}`
      : "—";
    const totalText = info.total_strokes != null ? `共 ${info.total_strokes} 画` : "";
    $("metaRadical").textContent = [radText, totalText].filter(Boolean).join(" · ") || "—";
    $("metaCantonese").textContent = info.cantonese || "—";
    $("metaKangxi").textContent =
      [info.kangxi ? `康熙 ${info.kangxi}` : "", info.cangjie ? `仓颉 ${info.cangjie}` : ""]
        .filter(Boolean)
        .join(" · ") || "—";

    const idsListEl = $("metaIdsList");
    idsListEl.innerHTML = "";
    const readable = info.ids_readable || [];
    if (readable.length) {
      readable.forEach((entry) => {
        const row = document.createElement("div");
        row.className = "ids-row";
        const partsStr = entry.parts?.length ? entry.parts.join(" + ") : entry.raw;
        row.innerHTML = `
          <span class="ids-struct-badge">${entry.structure}</span>
          <span class="ids-parts-text">${partsStr}</span>
          <span class="ids-raw-muted">${entry.raw}</span>
        `;
        idsListEl.appendChild(row);
      });
    } else {
      idsListEl.innerHTML = '<span style="color:var(--ink-muted);font-size:13px;">独体字或暂无拆字数据</span>';
    }

    const compWrap = $("metaCompChips");
    compWrap.innerHTML = "";
    (info.ids_components || []).forEach((comp) => {
      if (comp === info.char) return;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "mini-char";
      btn.innerHTML = `${comp}<span class="tag">部件</span>`;
      btn.addEventListener("click", () => loadAndRenderChar(comp));
      compWrap.appendChild(btn);
    });

    const varWrap = $("metaVariants");
    varWrap.innerHTML = "";
    const addVariants = (list, label) => {
      (list || []).forEach((vch) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "mini-char";
        btn.innerHTML = `${vch}<span class="tag">${label}</span>`;
        btn.addEventListener("click", () => loadAndRenderChar(vch));
        varWrap.appendChild(btn);
      });
    };
    addVariants(info.simplified, "简");
    addVariants(info.traditional, "繁");
    addVariants(info.variants, "异体");
    if (!varWrap.children.length) {
      varWrap.innerHTML = '<span style="color:var(--ink-muted);font-size:13px;">无记录简繁或异体字</span>';
    }

    const zhWrap = $("zhExplWrap");
    const zhBody = $("metaZhExpl");
    const zhBtn = $("zhExpandBtn");
    if (info.zh_explanation) {
      zhWrap.classList.remove("hidden");
      zhBody.textContent = info.zh_explanation;
      zhBody.classList.add("clamped");
      const isLong = info.zh_explanation.length > 140 || info.zh_explanation.split("\n").length > 4;
      zhBtn.classList.toggle("hidden", !isLong);
      zhBtn.textContent = "展开全部";
    } else {
      zhWrap.classList.add("hidden");
    }

    $("metaDef").textContent = info.definition || "（Unihan 暂无英文释义，生僻/古籍字可结合康熙字典或异体字参考）";

    const contWrap = $("containingWrap");
    const contRow = $("containingRow");
    contRow.innerHTML = "";
    if (containing.length) {
      containing.forEach((item) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "mini-char";
        btn.innerHTML = `${item.char}<span class="tag">${item.pinyin || item.hex}</span>`;
        btn.addEventListener("click", () => loadAndRenderChar(item.char));
        contRow.appendChild(btn);
      });
      contWrap.classList.remove("hidden");
    } else {
      contWrap.classList.add("hidden");
    }
  }

  $("zhExpandBtn").addEventListener("click", () => {
    const body = $("metaZhExpl");
    const expanded = !body.classList.toggle("clamped");
    $("zhExpandBtn").textContent = expanded ? "收起" : "展开全部";
  });

  $("favToggleBtn").addEventListener("click", () => {
    if (currentCharInfo) toggleFavorite(currentCharInfo);
  });

  $("exportFavBtn").addEventListener("click", () => {
    const favs = readStore(FAV_KEY);
    if (!favs.length) {
      showNotice("收藏本为空，先收藏几个生僻字再导出。");
      return;
    }
    const lines = ["# 我的万字识生僻字本", "", "| 汉字 | 拼音 | 码位 | 区块 | 拆字 | 释义 |", "|---|---|---|---|---|---|"];
    favs.forEach((f) => {
      const meaning = (f.zh || f.def || "").replace(/\|/g, "/").slice(0, 60);
      lines.push(`| ${f.char} | ${f.pinyin || "—"} | ${f.hex} | ${f.block || "—"} | ${f.ids || "—"} | ${meaning} |`);
    });
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `omnihan-favorites-${new Date().toISOString().slice(0, 10)}.md`;
    a.click();
    URL.revokeObjectURL(url);
  });

  $("clearFavBtn").addEventListener("click", () => {
    writeStore(FAV_KEY, []);
    updateFavButton();
    renderNotebook();
  });

  $("clearHistBtn").addEventListener("click", () => {
    writeStore(HIST_KEY, []);
    renderNotebook();
  });

  // Copy helpers
  async function copyText(text, btn) {
    if (!text) return;
    await navigator.clipboard.writeText(text);
    const old = btn.textContent;
    btn.textContent = "已复制 ✓";
    setTimeout(() => (btn.textContent = old), 1200);
  }

  $("copyCharBtn").addEventListener("click", () =>
    copyText(currentCharInfo?.char || $("heroGlyph").textContent, $("copyCharBtn"))
  );
  $("copyHexBtn").addEventListener("click", () =>
    copyText(currentCharInfo?.hex || $("heroHex").textContent, $("copyHexBtn"))
  );
  $("copyFullTextBtn").addEventListener("click", () =>
    copyText(lastFullText, $("copyFullTextBtn"))
  );

  // Stroke-order animation & tracing state
  let strokeAnimTimer = null;
  let activeStrokeMode = "none"; // "none" | "anim" | "trace"
  let cachedStrokeData = {};
  let traceDrawing = false;

  function stopStrokeOverlay() {
    if (strokeAnimTimer) {
      clearTimeout(strokeAnimTimer);
      strokeAnimTimer = null;
    }
    activeStrokeMode = "none";
    $("strokeSvg").classList.add("hidden");
    $("strokeSvg").innerHTML = "";
    $("traceCanvas").classList.add("hidden");
    $("strokeProgressTag").classList.add("hidden");
    $("heroGlyph").classList.remove("hidden");
    $("strokeAnimBtn").classList.remove("active-toggle");
    $("strokeTraceBtn").classList.remove("active-toggle");
    $("strokeAnimBtn").textContent = "▶ 笔顺";
    $("strokeTraceBtn").textContent = "✎ 描红";
  }

  async function fetchStrokeData(ch) {
    if (!ch) return null;
    if (cachedStrokeData[ch] !== undefined) return cachedStrokeData[ch];
    try {
      const resp = await fetch(`/api/strokes/${encodeURIComponent(ch)}`);
      if (!resp.ok) {
        cachedStrokeData[ch] = null;
        return null;
      }
      const data = await resp.json();
      cachedStrokeData[ch] = data;
      return data;
    } catch {
      return null;
    }
  }

  function buildStrokeSvg(data, mode) {
    const svg = $("strokeSvg");
    const ns = "http://www.w3.org/2000/svg";
    svg.innerHTML = "";
    const defs = document.createElementNS(ns, "defs");
    const g = document.createElementNS(ns, "g");
    g.setAttribute("transform", "scale(1, -1) translate(0, -900)");

    const strokes = data.strokes || [];
    const medians = data.medians || [];
    const animEls = [];

    strokes.forEach((d, idx) => {
      // Guide background outline
      const guide = document.createElementNS(ns, "path");
      guide.setAttribute("d", d);
      guide.setAttribute("fill", mode === "trace" ? "rgba(184, 59, 42, 0.18)" : "#e3dccf");
      g.appendChild(guide);

      if (mode === "anim") {
        const cp = document.createElementNS(ns, "clipPath");
        cp.setAttribute("id", `omni-sc-${idx}`);
        const cpath = document.createElementNS(ns, "path");
        cpath.setAttribute("d", d);
        cp.appendChild(cpath);
        defs.appendChild(cp);

        const pts = medians[idx] || [];
        if (pts.length >= 2) {
          const poly = document.createElementNS(ns, "path");
          const md = pts.map((p, pi) => `${pi === 0 ? "M" : "L"}${p[0]} ${p[1]}`).join(" ");
          poly.setAttribute("d", md);
          poly.setAttribute("fill", "none");
          poly.setAttribute("stroke", "#b83b2a");
          poly.setAttribute("stroke-width", "155");
          poly.setAttribute("stroke-linecap", "round");
          poly.setAttribute("stroke-linejoin", "round");
          poly.setAttribute("clip-path", `url(#omni-sc-${idx})`);
          g.appendChild(poly);
          animEls.push({ type: "poly", el: poly });
        } else {
          const solid = document.createElementNS(ns, "path");
          solid.setAttribute("d", d);
          solid.setAttribute("fill", "#b83b2a");
          solid.style.opacity = "0";
          g.appendChild(solid);
          animEls.push({ type: "solid", el: solid });
        }
      }
    });

    svg.appendChild(defs);
    svg.appendChild(g);
    return animEls;
  }

  async function playStrokeAnimation() {
    if (!currentCharInfo?.char) return;
    if (activeStrokeMode === "anim") {
      stopStrokeOverlay();
      return;
    }
    stopStrokeOverlay();
    const data = await fetchStrokeData(currentCharInfo.char);
    if (!data || !data.strokes?.length) {
      showNotice("该字暂未收录标准笔顺矢量数据");
      return;
    }

    activeStrokeMode = "anim";
    $("heroGlyph").classList.add("hidden");
    $("heroScriptTag").classList.add("hidden");
    $("strokeSvg").classList.remove("hidden");
    $("strokeAnimBtn").classList.add("active-toggle");
    $("strokeAnimBtn").textContent = "■ 停止";

    const tag = $("strokeProgressTag");
    tag.classList.remove("hidden");
    const total = data.strokes.length;
    const animEls = buildStrokeSvg(data, "anim");

    // Initialize hidden dashoffsets after layout
    animEls.forEach((item) => {
      if (item.type === "poly") {
        const len = Math.max(10, item.el.getTotalLength());
        item.len = len;
        item.el.style.strokeDasharray = `${len} ${len}`;
        item.el.style.strokeDashoffset = `${len}`;
      }
    });

    let step = 0;
    const runNext = () => {
      if (activeStrokeMode !== "anim") return;
      if (step > 0) {
        const prev = animEls[step - 1];
        if (prev.type === "poly") prev.el.setAttribute("stroke", "#1e1c1a");
        else prev.el.setAttribute("fill", "#1e1c1a");
      }
      if (step >= total) {
        tag.textContent = `${total}/${total} 画${data.via ? ` (${data.via})` : ""}`;
        $("strokeAnimBtn").textContent = "↻ 重播";
        return;
      }
      const cur = animEls[step];
      tag.textContent = `${step + 1}/${total} 画`;
      if (cur.type === "poly") {
        cur.el.getBoundingClientRect();
        cur.el.style.transition = "stroke-dashoffset 0.42s ease-out";
        cur.el.style.strokeDashoffset = "0";
      } else {
        cur.el.style.transition = "opacity 0.28s ease-out";
        cur.el.style.opacity = "1";
      }
      step += 1;
      strokeAnimTimer = setTimeout(runNext, 520);
    };
    strokeAnimTimer = setTimeout(runNext, 80);
  }

  async function toggleStrokeTrace() {
    if (!currentCharInfo?.char) return;
    if (activeStrokeMode === "trace") {
      stopStrokeOverlay();
      return;
    }
    stopStrokeOverlay();
    const data = await fetchStrokeData(currentCharInfo.char);
    if (!data || !data.strokes?.length) {
      showNotice("该字暂未收录描红矢量模板");
      return;
    }

    activeStrokeMode = "trace";
    $("heroGlyph").classList.add("hidden");
    $("heroScriptTag").classList.add("hidden");
    $("strokeSvg").classList.remove("hidden");
    buildStrokeSvg(data, "trace");

    const cvs = $("traceCanvas");
    const ctx = cvs.getContext("2d");
    ctx.clearRect(0, 0, cvs.width, cvs.height);
    cvs.classList.remove("hidden");

    const tag = $("strokeProgressTag");
    tag.textContent = `描红 · 共 ${data.strokes.length} 画`;
    tag.classList.remove("hidden");
    $("strokeTraceBtn").classList.add("active-toggle");
    $("strokeTraceBtn").textContent = "✕ 退出描红";
  }

  function bindTraceCanvas() {
    const cvs = $("traceCanvas");
    const ctx = cvs.getContext("2d");
    const getPos = (e) => {
      const rect = cvs.getBoundingClientRect();
      return {
        x: ((e.clientX - rect.left) / rect.width) * cvs.width,
        y: ((e.clientY - rect.top) / rect.height) * cvs.height,
      };
    };
    cvs.addEventListener("pointerdown", (e) => {
      if (activeStrokeMode !== "trace") return;
      e.preventDefault();
      cvs.setPointerCapture(e.pointerId);
      traceDrawing = true;
      const p = getPos(e);
      ctx.beginPath();
      ctx.moveTo(p.x, p.y);
      ctx.strokeStyle = "#1e1c1a";
      ctx.lineWidth = 10;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
    });
    cvs.addEventListener("pointermove", (e) => {
      if (!traceDrawing) return;
      const p = getPos(e);
      ctx.lineTo(p.x, p.y);
      ctx.stroke();
    });
    const endDraw = () => {
      traceDrawing = false;
    };
    cvs.addEventListener("pointerup", endDraw);
    cvs.addEventListener("pointercancel", endDraw);
  }
  bindTraceCanvas();

  function speakChar(lang) {
    if (!currentCharInfo?.char) return;
    if (!("speechSynthesis" in window)) {
      showNotice("当前浏览器不支持语音朗读");
      return;
    }
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(currentCharInfo.char);
    utter.lang = lang;
    utter.rate = 0.85;
    window.speechSynthesis.speak(utter);
  }

  $("speakMandarinBtn").addEventListener("click", () => speakChar("zh-CN"));
  $("speakCantoneseBtn").addEventListener("click", () => speakChar("zh-HK"));
  $("strokeAnimBtn").addEventListener("click", playStrokeAnimation);
  $("strokeTraceBtn").addEventListener("click", toggleStrokeTrace);

  // Classical analyze button & vertical toggle
  $("classicalAnalyzeBtn").addEventListener("click", async () => {
    if (!lastFullText.trim()) return;
    const btn = $("classicalAnalyzeBtn");
    const old = btn.textContent;
    btn.disabled = true;
    btn.textContent = "句读译文中…";
    showNotice("");
    try {
      const resp = await fetch("/api/classical-analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: lastFullText, engine: currentImgEngine }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
      renderClassicalCard(data.classical);
    } catch (err) {
      showNotice(`古文句读翻译失败：${err.message}`);
    } finally {
      btn.disabled = false;
      btn.textContent = old;
    }
  });

  $("toggleVerticalBtn").addEventListener("click", () => {
    classicalVerticalMode = !classicalVerticalMode;
    $("classicalPunct").classList.toggle("vertical-mode", classicalVerticalMode);
    $("toggleVerticalBtn").textContent = classicalVerticalMode ? "横排阅读" : "竖排宣纸";
  });

  $("copyClassicalBtn").addEventListener("click", () => {
    if (!lastClassical) return;
    const parts = [];
    if (lastClassical.punctuated_text) parts.push(`【句读原文】\n${lastClassical.punctuated_text}`);
    if (lastClassical.vernacular_zh) parts.push(`【白话译文】\n${lastClassical.vernacular_zh}`);
    if (lastClassical.notes?.length) parts.push(`【简注】\n- ${lastClassical.notes.join("\n- ")}`);
    copyText(parts.join("\n\n"), $("copyClassicalBtn"));
  });

  // PWA Service Worker & Install prompt
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    });
  }

  let deferredInstallPrompt = null;
  const installBtn = $("pwaInstallBtn");
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    deferredInstallPrompt = e;
    if (installBtn) installBtn.classList.remove("hidden");
  });
  if (installBtn) {
    installBtn.addEventListener("click", async () => {
      if (!deferredInstallPrompt) return;
      deferredInstallPrompt.prompt();
      await deferredInstallPrompt.userChoice.catch(() => {});
      deferredInstallPrompt = null;
      installBtn.classList.add("hidden");
    });
  }
  window.addEventListener("appinstalled", () => {
    deferredInstallPrompt = null;
    if (installBtn) installBtn.classList.add("hidden");
  });

  // Boot
  renderNotebook();
  initFontsAndHealth();
})();
