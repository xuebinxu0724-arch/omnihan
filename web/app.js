(() => {
  const $ = (id) => document.getElementById(id);

  const FAV_KEY = "omnihan_favorites_v1";
  const HIST_KEY = "omnihan_history_v1";
  const MAX_HISTORY = 50;

  // State
  let currentMode = "general";
  let currentDrawMode = "rare";
  let currentFontStyle = "sans";
  let currentCharInfo = null;
  let lastFullText = "";
  let loadedImage = null;
  let cropRect = null;
  let isDraggingCrop = false;
  let cropStart = null;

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
          ? `字库 ${healthRes.dictionary.total.toLocaleString()} 字 · 中文释义 ${zhCnt.toLocaleString()}`
          : `离线字库 ${healthRes.dictionary.total.toLocaleString()} 字`;
        dictEl.classList.add("ok");
        loadAndRenderChar("萬", "", false);
      } else {
        dictEl.textContent = "离线字典未构建";
        dictEl.classList.add("warn");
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
        apiEl.textContent = "未配置 GEMINI_API_KEY（离线查字可用）";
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

  // Mode chips
  $("modeRow").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    $("modeRow").querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    currentMode = chip.dataset.mode;
  });

  $("drawModeRow").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    $("drawModeRow").querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    currentDrawMode = chip.dataset.mode;
  });

  // Font style switcher (Sans / Serif / Kai)
  $("fontSwitcher").addEventListener("click", (e) => {
    const chip = e.target.closest(".chip");
    if (!chip) return;
    $("fontSwitcher").querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
    chip.classList.add("active");
    currentFontStyle = chip.dataset.font;
    const hero = $("heroGlyph");
    hero.classList.remove("font-sans", "font-serif", "font-kai");
    hero.classList.add(`font-${currentFontStyle}`);
  });

  // 3. Image upload, mobile camera, paste (Cmd+V), drag-drop, and cropping
  const imgCanvas = $("imageCanvas");
  const imgCtx = imgCanvas.getContext("2d");

  function loadImageBlob(blob) {
    const url = URL.createObjectURL(blob);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      loadedImage = img;
      cropRect = null;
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
    if (cropRect && Math.abs(cropRect.w) > 6 && Math.abs(cropRect.h) > 6) {
      const rx = cropRect.w >= 0 ? cropRect.x : cropRect.x + cropRect.w;
      const ry = cropRect.h >= 0 ? cropRect.y : cropRect.y + cropRect.h;
      const rw = Math.abs(cropRect.w);
      const rh = Math.abs(cropRect.h);
      imgCtx.fillStyle = "rgba(0, 0, 0, 0.32)";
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
      imgCtx.lineWidth = 2;
      imgCtx.strokeRect(rx, ry, rw, rh);
      $("cropHint").textContent = `已框选局部 (${Math.round(rw)}×${Math.round(rh)})，将精准识别选区`;
    } else {
      $("cropHint").textContent = "在图上拖动鼠标可框选局部（未框选则识别整图）";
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
    cropStart = canvasPoint(imgCanvas, e);
    cropRect = { x: cropStart.x, y: cropStart.y, w: 0, h: 0 };
    imgCanvas.setPointerCapture(e.pointerId);
  });

  imgCanvas.addEventListener("pointermove", (e) => {
    if (!isDraggingCrop || !cropStart) return;
    const pt = canvasPoint(imgCanvas, e);
    cropRect = {
      x: cropStart.x,
      y: cropStart.y,
      w: pt.x - cropStart.x,
      h: pt.y - cropStart.y,
    };
    drawImageStage();
  });

  imgCanvas.addEventListener("pointerup", () => {
    isDraggingCrop = false;
    if (cropRect && (Math.abs(cropRect.w) <= 6 || Math.abs(cropRect.h) <= 6)) {
      cropRect = null;
      drawImageStage();
    }
  });

  $("clearCropBtn").addEventListener("click", () => {
    cropRect = null;
    drawImageStage();
  });

  $("resetImgBtn").addEventListener("click", () => {
    loadedImage = null;
    cropRect = null;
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

  // 5. Recognize API call
  async function runRecognition(blob, { mode, hint, invert, enhance, buttonEl }) {
    if (!blob) {
      showNotice("请先上传/粘贴图片，或在手写板上写下汉字。");
      return;
    }
    showNotice("");
    const origText = buttonEl.textContent;
    buttonEl.disabled = true;
    buttonEl.textContent = "识别中…";

    try {
      const form = new FormData();
      form.append("image", blob, "input.png");
      form.append("mode", mode);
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
      hint: $("drawHint").value,
      invert: false,
      enhance: false,
      buttonEl: $("recognizeDrawBtn"),
    });
  });

  function renderInteractiveFullText(text) {
    lastFullText = text || "";
    const container = $("fullTextBody");
    container.innerHTML = "";
    for (const ch of Array.from(lastFullText)) {
      const cp = ch.codePointAt(0);
      if (cp >= 0x2e80 && cp !== 0x3000 && !(cp >= 0x3001 && cp <= 0x303f) && !(cp >= 0xff00 && cp <= 0xffef)) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "ft-char";
        btn.textContent = ch;
        btn.title = `点击查看「${ch}」字卡`;
        btn.addEventListener("click", () => {
          container.querySelectorAll(".ft-char").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          loadAndRenderChar(ch, "来自完整识别文本点选");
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

  function renderRecognitionResult(data) {
    if (data.full_text || data.summary) {
      renderInteractiveFullText(data.full_text || "");
      $("fullTextSummary").textContent = data.summary ? `识别要点：${data.summary}` : "";
      $("fullTextCard").classList.remove("hidden");
    } else {
      $("fullTextCard").classList.add("hidden");
    }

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

  function renderCharCard(info, reason = "", containing = [], saveHist = true) {
    currentCharInfo = info;
    if (saveHist) {
      recordHistory(info);
    }
    updateFavButton();

    $("heroGlyph").textContent = info.char;
    $("heroPinyin").textContent = info.pinyin || "（暂无标准普通话读音）";
    $("heroHex").textContent = info.hex;
    $("heroBlock").textContent = info.block;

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

    // Human-readable Chinese IDS structure list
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

    // Clickable real components (no IDC symbols)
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

    // Variants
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

    // Chinese detailed explanation (Xinhua / Shuowen) with expand toggle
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

    // Containing characters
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

  // Boot
  renderNotebook();
  initFontsAndHealth();
})();
