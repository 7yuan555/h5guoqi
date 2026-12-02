/* =========================================================
   迎国庆 · 换新颜
   头像合成 / 头像框切换 / 本地保存
   ========================================================= */

(() => {
  "use strict";

  const FRAMES = [
    { name: "星耀中华", desc: "五星圆徽 · 赤金相映" },
    { name: "盛世华诞", desc: "锦绣山河 · 共贺华诞" },
    { name: "红旗礼赞", desc: "迎风飘扬 · 礼赞祖国" },
    { name: "锦绣七十", desc: "七十华诞 · 金辉同庆" },
  ];

  const DESIGN_SIZE = 720;
  const EXPORT_SIZE = 1080;
  const AVATAR_INSET = 64;
  const AVATAR_RADIUS = 94;
  const MAX_FILE_SIZE = 25 * 1024 * 1024;

  const $ = (selector, scope = document) => scope.querySelector(selector);
  const $$ = (selector, scope = document) => [...scope.querySelectorAll(selector)];

  const el = {
    preview: $("#preview"),
    canvas: $("#previewCanvas"),
    placeholder: $("#placeholder"),
    frameName: $("#frameName"),
    frameDesc: $("#frameDesc"),
    frameIndex: $("#frameIndex"),
    frameCount: $(".frame-meta__count"),
    thumbs: $("#thumbs"),
    prevBtn: $("#prevBtn"),
    nextBtn: $("#nextBtn"),
    uploadBtn: $("#uploadBtn"),
    uploadLabel: $("#uploadLabel"),
    saveBtn: $("#saveBtn"),
    fileInput: $("#fileInput"),
    adjustTip: $("#adjustTip"),
    modal: $("#saveModal"),
    modalDialog: $(".modal__dialog"),
    modalClose: $(".modal__close"),
    exportImage: $("#exportImage"),
    downloadBtn: $("#downloadBtn"),
    toast: $("#toast"),
    liveRegion: $("#liveRegion"),
    sparkles: $("#sparkles"),
  };

  const ctx = el.canvas.getContext("2d");

  const state = {
    frameIndex: 0,
    avatar: null,
    offsetX: 0,
    offsetY: 0,
    frameImages: [],
    ready: false,
    dragging: false,
    dragPointerId: null,
    dragStartX: 0,
    dragStartY: 0,
    dragStartOffsetX: 0,
    dragStartOffsetY: 0,
    modalOpen: false,
    lastFocus: null,
    exportDataUrl: "",
    toastTimer: 0,
  };

  /* ---------------------------------------------------------
     工具
     --------------------------------------------------------- */

  const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

  function roundRectPath(context, x, y, width, height, radius) {
    const r = Math.min(radius, width / 2, height / 2);
    context.beginPath();
    context.moveTo(x + r, y);
    context.lineTo(x + width - r, y);
    context.quadraticCurveTo(x + width, y, x + width, y + r);
    context.lineTo(x + width, y + height - r);
    context.quadraticCurveTo(x + width, y + height, x + width - r, y + height);
    context.lineTo(x + r, y + height);
    context.quadraticCurveTo(x, y + height, x, y + height - r);
    context.lineTo(x, y + r);
    context.quadraticCurveTo(x, y, x + r, y);
    context.closePath();
  }

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.decoding = "async";
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error("图片加载失败"));
      image.src = src;
    });
  }

  function showToast(message, duration = 2400) {
    el.toast.textContent = message;
    el.toast.classList.add("is-visible");
    window.clearTimeout(state.toastTimer);
    state.toastTimer = window.setTimeout(() => {
      el.toast.classList.remove("is-visible");
    }, duration);
  }

  function announce(message) {
    el.liveRegion.textContent = "";
    window.setTimeout(() => {
      el.liveRegion.textContent = message;
    }, 40);
  }

  function isIOS() {
    return (
      /iPad|iPhone|iPod/.test(navigator.userAgent) ||
      (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1)
    );
  }

  /* ---------------------------------------------------------
     绘制头像
     --------------------------------------------------------- */

  function getAvatarLayout(size) {
    const image = state.avatar;
    if (!image) return null;

    const inset = (AVATAR_INSET / DESIGN_SIZE) * size;
    const inner = size - inset * 2;
    const scale = Math.max(inner / image.naturalWidth, inner / image.naturalHeight);
    const drawWidth = image.naturalWidth * scale;
    const drawHeight = image.naturalHeight * scale;
    const offsetScale = size / DESIGN_SIZE;
    const limitX = Math.max(0, (drawWidth - inner) / 2);
    const limitY = Math.max(0, (drawHeight - inner) / 2);
    const offsetX = clamp(state.offsetX * offsetScale, -limitX, limitX);
    const offsetY = clamp(state.offsetY * offsetScale, -limitY, limitY);

    return {
      inset,
      inner,
      radius: (AVATAR_RADIUS / DESIGN_SIZE) * size,
      drawWidth,
      drawHeight,
      limitX,
      limitY,
      offsetScale,
      x: inset + (inner - drawWidth) / 2 + offsetX,
      y: inset + (inner - drawHeight) / 2 + offsetY,
    };
  }

  function drawAvatar(context, size) {
    const layout = getAvatarLayout(size);
    if (!layout) return;

    context.save();
    roundRectPath(
      context,
      layout.inset,
      layout.inset,
      layout.inner,
      layout.inner,
      layout.radius
    );
    context.clip();
    context.drawImage(
      state.avatar,
      layout.x,
      layout.y,
      layout.drawWidth,
      layout.drawHeight
    );
    context.restore();
  }

  function renderPreview() {
    if (!ctx) return;

    ctx.clearRect(0, 0, DESIGN_SIZE, DESIGN_SIZE);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";

    if (state.avatar) {
      drawAvatar(ctx, DESIGN_SIZE);
    }

    const frame = state.frameImages[state.frameIndex];
    if (frame) {
      ctx.drawImage(frame, 0, 0, DESIGN_SIZE, DESIGN_SIZE);
    }
  }

  function updateCanvasAria() {
    const frame = FRAMES[state.frameIndex];
    el.canvas.setAttribute(
      "aria-label",
      state.avatar
        ? `头像预览，当前使用${frame.name}头像框。按住头像可拖动调整位置。`
        : `头像预览，暂无头像。当前使用${frame.name}头像框，点击上传头像。`
    );
  }

  function flashPreview() {
    el.preview.classList.remove("is-flashing");
    // 强制重排，确保连续上传时动画可以重新播放
    void el.preview.offsetWidth;
    el.preview.classList.add("is-flashing");
  }

  el.preview.addEventListener("animationend", (event) => {
    if (event.animationName === "flash") {
      el.preview.classList.remove("is-flashing");
    }
    if (event.animationName === "frameSwap") {
      el.preview.classList.remove("is-switching");
    }
  });

  /* ---------------------------------------------------------
     头像框切换
     --------------------------------------------------------- */

  function syncThumbState() {
    $$(".thumb", el.thumbs).forEach((button, index) => {
      const active = index === state.frameIndex;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }

  function updateMeta() {
    const frame = FRAMES[state.frameIndex];
    el.frameName.textContent = frame.name;
    el.frameDesc.textContent = frame.desc;
    el.frameDesc.classList.remove("is-highlight");
    el.frameIndex.textContent = String(state.frameIndex + 1).padStart(2, "0");
    el.frameCount.setAttribute(
      "aria-label",
      `第 ${state.frameIndex + 1} 款，共 ${FRAMES.length} 款`
    );
    syncThumbState();
    updateCanvasAria();
  }

  function setFrame(index, { animate = true, announceChange = true } = {}) {
    const total = FRAMES.length;
    const next = ((index % total) + total) % total;
    const changed = next !== state.frameIndex;

    state.frameIndex = next;
    updateMeta();

    if (changed && animate && state.ready) {
      el.preview.classList.remove("is-switching");
      void el.preview.offsetWidth;
      el.preview.classList.add("is-switching");
    }

    if (changed && announceChange) {
      announce(`已切换至${FRAMES[next].name}头像框`);
    }

    renderPreview();
  }

  /* ---------------------------------------------------------
     上传头像
     --------------------------------------------------------- */

  function updateActionState() {
    const hasAvatar = Boolean(state.avatar);

    el.uploadBtn.classList.toggle("btn--primary", !hasAvatar);
    el.uploadBtn.classList.toggle("btn--ghost", hasAvatar);
    el.uploadLabel.textContent = hasAvatar ? "更换头像" : "上传头像";

    el.saveBtn.classList.toggle("btn--primary", hasAvatar);
    el.saveBtn.classList.toggle("btn--ghost", !hasAvatar);
    el.saveBtn.disabled = !hasAvatar || !state.ready;
  }

  function canDragAvatar() {
    const layout = getAvatarLayout(DESIGN_SIZE);
    if (!layout) return false;
    return layout.limitX > 1 || layout.limitY > 1;
  }

  function updateAdjustTip() {
    if (!state.avatar) {
      el.adjustTip.textContent = "点击下方缩略图，可切换头像框";
      el.adjustTip.classList.remove("is-active");
    } else if (canDragAvatar()) {
      el.adjustTip.textContent = "按住头像拖动，可调整裁剪位置";
      el.adjustTip.classList.add("is-active");
    } else {
      el.adjustTip.textContent = "头像已就位，点击下方缩略图切换样式";
      el.adjustTip.classList.add("is-active");
    }
  }

  function openFilePicker() {
    el.fileInput.value = "";
    el.fileInput.click();
  }

  function readFileAsDataUrl(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error("文件读取失败"));
      reader.readAsDataURL(file);
    });
  }

  async function handleFile(file) {
    if (!file) return;

    if (!file.type.startsWith("image/")) {
      showToast("请选择 JPG / PNG 等图片文件");
      return;
    }

    if (file.size > MAX_FILE_SIZE) {
      showToast("图片较大，请选择 25MB 以内的照片");
      return;
    }

    try {
      const dataUrl = await readFileAsDataUrl(file);
      const image = await loadImage(dataUrl);

      if (!image.naturalWidth || !image.naturalHeight) {
        throw new Error("图片尺寸异常");
      }

      state.avatar = image;
      state.offsetX = 0;
      state.offsetY = 0;
      el.preview.classList.add("has-avatar");
      updateActionState();
      updateAdjustTip();
      updateCanvasAria();
      renderPreview();
      flashPreview();
      showToast("头像已添加，拖动可调整位置");
    } catch (error) {
      console.error(error);
      showToast("图片读取失败，请换一张 JPG / PNG 图片");
    }
  }

  el.uploadBtn.addEventListener("click", () => {
    openFilePicker();
  });

  el.fileInput.addEventListener("change", () => {
    const file = el.fileInput.files && el.fileInput.files[0];
    if (file) handleFile(file);
    el.fileInput.value = "";
  });

  el.preview.addEventListener("click", () => {
    if (!state.avatar) openFilePicker();
  });

  el.canvas.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      if (!state.avatar) {
        event.preventDefault();
        openFilePicker();
      }
    }
  });

  /* 拖拽 / 移动端拖动 */

  el.canvas.addEventListener("pointerdown", (event) => {
    if (!state.avatar || !state.ready) return;
    if (event.isPrimary === false) return;
    if (event.pointerType === "mouse" && event.button !== 0) return;

    state.dragging = true;
    state.dragPointerId = event.pointerId;
    state.dragStartX = event.clientX;
    state.dragStartY = event.clientY;
    state.dragStartOffsetX = state.offsetX;
    state.dragStartOffsetY = state.offsetY;

    try {
      el.canvas.setPointerCapture(event.pointerId);
    } catch (error) {
      /* 忽略不支持指针捕获的浏览器 */
    }

    event.preventDefault();
  });

  el.canvas.addEventListener("pointermove", (event) => {
    if (!state.dragging || event.pointerId !== state.dragPointerId) return;

    const rect = el.canvas.getBoundingClientRect();
    if (!rect.width) return;

    const scale = DESIGN_SIZE / rect.width;
    const deltaX = (event.clientX - state.dragStartX) * scale;
    const deltaY = (event.clientY - state.dragStartY) * scale;
    const limits = getAvatarLayout(DESIGN_SIZE);

    if (!limits) return;

    state.offsetX = clamp(
      state.dragStartOffsetX + deltaX,
      -limits.limitX,
      limits.limitX
    );
    state.offsetY = clamp(
      state.dragStartOffsetY + deltaY,
      -limits.limitY,
      limits.limitY
    );

    renderPreview();
    event.preventDefault();
  });

  function stopDragging(event) {
    if (!state.dragging) return;
    if (event && event.pointerId !== state.dragPointerId) return;

    state.dragging = false;
    state.dragPointerId = null;

    try {
      if (el.canvas.hasPointerCapture(event.pointerId)) {
        el.canvas.releasePointerCapture(event.pointerId);
      }
    } catch (error) {
      /* 忽略 */
    }
  }

  el.canvas.addEventListener("pointerup", stopDragging);
  el.canvas.addEventListener("pointercancel", stopDragging);
  el.canvas.addEventListener("lostpointercapture", stopDragging);

  el.canvas.addEventListener("dblclick", () => {
    if (!state.avatar) return;
    state.offsetX = 0;
    state.offsetY = 0;
    renderPreview();
    showToast("已重置头像位置", 1400);
  });

  /* 桌面端拖放上传 */

  ["dragenter", "dragover"].forEach((eventName) => {
    el.preview.addEventListener(eventName, (event) => {
      event.preventDefault();
      if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
      el.preview.classList.add("is-dragover");
    });
  });

  ["dragleave", "drop"].forEach((eventName) => {
    el.preview.addEventListener(eventName, (event) => {
      event.preventDefault();
      if (eventName === "dragleave" && el.preview.contains(event.relatedTarget)) {
        return;
      }
      el.preview.classList.remove("is-dragover");
    });
  });

  el.preview.addEventListener("drop", (event) => {
    const file = event.dataTransfer && event.dataTransfer.files[0];
    if (file) handleFile(file);
  });

  /* ---------------------------------------------------------
     头像框按钮
     --------------------------------------------------------- */

  el.prevBtn.addEventListener("click", () => {
    setFrame(state.frameIndex - 1);
  });

  el.nextBtn.addEventListener("click", () => {
    setFrame(state.frameIndex + 1);
  });

  el.thumbs.addEventListener("click", (event) => {
    const button = event.target.closest(".thumb");
    if (!button) return;
    const index = Number(button.dataset.index);
    if (Number.isInteger(index)) setFrame(index);
  });

  document.addEventListener("keydown", (event) => {
    if (state.modalOpen) {
      handleModalKeydown(event);
      return;
    }

    const tag = (event.target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return;

    if (event.key === "ArrowLeft") {
      event.preventDefault();
      setFrame(state.frameIndex - 1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      setFrame(state.frameIndex + 1);
    }
  });

  /* ---------------------------------------------------------
     生成图片 / 保存
     --------------------------------------------------------- */

  function generateExport() {
    const exportCanvas = document.createElement("canvas");
    exportCanvas.width = EXPORT_SIZE;
    exportCanvas.height = EXPORT_SIZE;
    const exportCtx = exportCanvas.getContext("2d");

    if (!exportCtx) throw new Error("当前浏览器不支持 Canvas");

    exportCtx.imageSmoothingEnabled = true;
    exportCtx.imageSmoothingQuality = "high";
    exportCtx.clearRect(0, 0, EXPORT_SIZE, EXPORT_SIZE);

    if (state.avatar) {
      drawAvatar(exportCtx, EXPORT_SIZE);
    }

    const frame = state.frameImages[state.frameIndex];
    if (frame) {
      exportCtx.drawImage(frame, 0, 0, EXPORT_SIZE, EXPORT_SIZE);
    }

    return exportCanvas.toDataURL("image/png");
  }

  function openModal(dataUrl) {
    state.exportDataUrl = dataUrl;
    state.lastFocus = document.activeElement;
    state.modalOpen = true;

    window.clearTimeout(state.toastTimer);
    el.toast.classList.remove("is-visible");

    el.exportImage.src = dataUrl;
    el.exportImage.alt = `使用${FRAMES[state.frameIndex].name}头像框生成的国庆头像`;
    el.modal.classList.add("is-open");
    el.modal.setAttribute("aria-hidden", "false");
    document.body.classList.add("is-locked");
    if (el.modalDialog) el.modalDialog.scrollTop = 0;

    window.setTimeout(() => {
      el.modalClose.focus({ preventScroll: true });
    }, 40);
  }

  function closeModal() {
    if (!state.modalOpen) return;

    state.modalOpen = false;
    el.modal.classList.remove("is-open");
    el.modal.setAttribute("aria-hidden", "true");
    document.body.classList.remove("is-locked");

    if (state.lastFocus && typeof state.lastFocus.focus === "function") {
      state.lastFocus.focus({ preventScroll: true });
    }
  }

  function handleModalKeydown(event) {
    if (event.key === "Escape") {
      event.preventDefault();
      closeModal();
      return;
    }

    if (event.key !== "Tab") return;

    const focusable = $$(
      'button:not([disabled]), [href], input:not([disabled]), [tabindex]:not([tabindex="-1"])',
      el.modal
    ).filter((node) => node.offsetParent !== null || node === el.modalClose);

    if (!focusable.length) return;

    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    const active = document.activeElement;

    if (event.shiftKey && (active === first || !el.modal.contains(active))) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && (active === last || !el.modal.contains(active))) {
      event.preventDefault();
      first.focus();
    }
  }

  el.saveBtn.addEventListener("click", () => {
    if (!state.avatar || !state.ready) return;

    try {
      const dataUrl = generateExport();
      openModal(dataUrl);
    } catch (error) {
      console.error(error);
      showToast("头像生成失败，请刷新页面后重试");
    }
  });

  el.modal.addEventListener("click", (event) => {
    const closer = event.target.closest("[data-close]");
    if (closer) closeModal();
  });

  el.downloadBtn.addEventListener("click", () => {
    if (!state.exportDataUrl) {
      showToast("请先生成头像");
      return;
    }

    if (isIOS()) {
      showToast("请长按上方头像图片，保存到相册", 3200);
      return;
    }

    try {
      const link = document.createElement("a");
      link.href = state.exportDataUrl;
      link.download = `国庆头像-${FRAMES[state.frameIndex].name}.png`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      showToast("已开始下载 PNG 图片");
    } catch (error) {
      console.error(error);
      showToast("下载失败，请长按图片保存");
    }
  });

  /* ---------------------------------------------------------
     背景金色微光
     --------------------------------------------------------- */

  function createSparkles() {
    if (!el.sparkles || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return;
    }

    const count = window.innerWidth < 480 ? 13 : 18;
    const fragment = document.createDocumentFragment();

    for (let i = 0; i < count; i += 1) {
      const spark = document.createElement("span");
      spark.className = "spark";
      if (Math.random() > 0.55) spark.classList.add("spark--star");
      spark.style.setProperty("--x", `${Math.random() * 100}%`);
      spark.style.setProperty("--y", `${55 + Math.random() * 45}%`);
      spark.style.setProperty("--size", `${2 + Math.random() * 3.5}px`);
      spark.style.setProperty("--dur", `${13 + Math.random() * 12}s`);
      spark.style.setProperty("--delay", `${Math.random() * -22}s`);
      spark.style.setProperty("--drift", `${-28 + Math.random() * 56}px`);
      fragment.appendChild(spark);
    }

    el.sparkles.appendChild(fragment);
  }

  /* ---------------------------------------------------------
     初始化
     --------------------------------------------------------- */

  async function initFrames() {
    if (!Array.isArray(window.FRAME_DATA) || window.FRAME_DATA.length !== FRAMES.length) {
      throw new Error("头像框数据缺失");
    }

    const images = await Promise.all(window.FRAME_DATA.map(loadImage));
    state.frameImages = images;
    state.ready = true;
    updateActionState();
    updateMeta();
    renderPreview();
  }

  function init() {
    if (!ctx) {
      showToast("当前浏览器版本过低，建议使用新版 Chrome / Edge / Safari");
      return;
    }

    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";

    createSparkles();
    updateActionState();
    updateMeta();
    updateAdjustTip();
    renderPreview();

    initFrames().catch((error) => {
      console.error(error);
      showToast("头像框加载失败，请刷新页面重试");
    });
  }

  init();
})();
