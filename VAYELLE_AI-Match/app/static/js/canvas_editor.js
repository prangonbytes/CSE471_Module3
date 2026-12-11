/**
 * VAYELLE Independent 5-Angle Fabric.js Canvas Editor
 *
 * Uses the same 2D Product View layout and the five rendered shoe projections
 * (side, toe, heel, top, outsole) from studioAngleImages.
 *
 * - Decorations and text are dragged/added from the same left sidebar as 3D,
 *   but operated purely in Fabric.js (independent per angle, never modifying 3D).
 * - Shoe colours changed in the sidebar regenerate studioAngleImages and
 *   refresh the canvas background automatically.
 */
(function (root) {
  'use strict';

  const ANGLES = [
    { key: 'side', label: 'Side' },
    { key: 'toe', label: 'Front / Toe' },
    { key: 'heel', label: 'Rear / Heel' },
    { key: 'top', label: 'Top' },
    { key: 'outsole', label: 'Outsole' }
  ];

  const CANVAS_WIDTH = 760;
  const CANVAS_HEIGHT = 520;
  const CUSTOM_PROPS = ['assetId', 'assetName', 'canvasDecoId', 'category'];

  let angleCanvas = null;
  let currentAngle = 'side';
  let initialized = false;
  let isApplyingAngleState = false;
  let keyHandlerBound = false;

  const angleStates = {
    side: null,
    toe: null,
    heel: null,
    top: null,
    outsole: null
  };

  let aiConceptUrl = null;
  let aiOriginalUrl = null;
  let aiTintHex = null;
  let aiTintStrength = 0;
  let aiLoadedImg = null;
  let aiBgRenderToken = 0;

  function isAiConceptMode() {
    return Boolean(aiConceptUrl);
  }

  function _parseHexRgb(hex) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || '').trim());
    if (!m) return null;
    const n = parseInt(m[1], 16);
    return { r: (n >> 16) & 255, g: (n >> 8) & 255, b: n & 255 };
  }

  function _rgbToHsl(r, g, b) {
    const rn = r / 255, gn = g / 255, bn = b / 255;
    const max = rn > gn ? (rn > bn ? rn : bn) : (gn > bn ? gn : bn);
    const min = rn < gn ? (rn < bn ? rn : bn) : (gn < bn ? gn : bn);
    const l = (max + min) * 0.5;
    if (max === min) return { h: 0, s: 0, l: l };
    const d = max - min;
    const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
    let h;
    if (max === rn) h = (gn - bn) / d + (gn < bn ? 6 : 0);
    else if (max === gn) h = (bn - rn) / d + 2;
    else h = (rn - gn) / d + 4;
    return { h: h * 60, s: s, l: l };
  }

  function _hue2rgb(p, q, t) {
    if (t < 0) t += 1;
    if (t > 1) t -= 1;
    if (t < 1 / 6) return p + (q - p) * 6 * t;
    if (t < 0.5) return q;
    if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6;
    return p;
  }

  function _hslToRgb(h, s, l) {
    if (s <= 0.0001) {
      const v = Math.round(Math.max(0, Math.min(255, l * 255)));
      return { r: v, g: v, b: v };
    }
    const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
    const p = 2 * l - q;
    const hn = (((h % 360) + 360) % 360) / 360;
    return {
      r: Math.round(_hue2rgb(p, q, hn + 1 / 3) * 255),
      g: Math.round(_hue2rgb(p, q, hn) * 255),
      b: Math.round(_hue2rgb(p, q, hn - 1 / 3) * 255)
    };
  }

  function _hueDist(h1, h2) {
    const diff = Math.abs(h1 - h2) % 360;
    return diff > 180 ? 360 - diff : diff;
  }

  function _clamp01(v) {
    return v < 0 ? 0 : (v > 1 ? 1 : v);
  }

  function _smoothStep(edge0, edge1, x) {
    const t = _clamp01((x - edge0) / (edge1 - edge0));
    return t * t * (3 - 2 * t);
  }

  function _renderRecoloredAiShoeDataUrl(img, tintHex, strength) {
    if (!img) return null;
    const w = Math.min(768, Math.max(1, img.naturalWidth || img.width || 512));
    const h = Math.min(768, Math.max(1, img.naturalHeight || img.height || 512));
    const off = document.createElement('canvas');
    off.width = w;
    off.height = h;
    const ctx = off.getContext('2d');
    if (!ctx) return img.src;
    ctx.drawImage(img, 0, 0, w, h);

    const rgb = _parseHexRgb(tintHex);
    const alpha = _clamp01(Number(strength) || 0);
    if (!rgb || alpha <= 0.01) {
      return off.toDataURL('image/png');
    }

    try {
      const imgData = ctx.getImageData(0, 0, w, h);
      const d = imgData.data;
      const total = w * h;
      const tHsl = _rgbToHsl(rgb.r, rgb.g, rgb.b);
      const th = tHsl.h, ts = tHsl.s, tl = tHsl.l;

      // Pass 1: Border-connected BFS to mask out white backdrop (1) + 3D ground contact shadow (2)
      const mask = new Uint8Array(total);
      const queue = new Int32Array(total);
      const lumBuf = new Float32Array(total);
      const chromaBuf = new Uint8Array(total);
      let head = 0, tail = 0;

      for (let i = 0; i < total; i++) {
        const off4 = i * 4;
        const r = d[off4], g = d[off4 + 1], b = d[off4 + 2];
        const maxC = r > g ? (r > b ? r : b) : (g > b ? g : b);
        const minC = r < g ? (r < b ? r : b) : (g < b ? g : b);
        lumBuf[i] = 0.299 * r + 0.587 * g + 0.114 * b;
        chromaBuf[i] = maxC - minC;
      }

      const enqueueWhiteIfEligible = function (idx) {
        if (mask[idx] !== 0) return;
        const off4 = idx * 4;
        if (d[off4 + 3] < 20) {
          mask[idx] = 1;
          queue[tail++] = idx;
          return;
        }
        const r = d[off4], g = d[off4 + 1], b = d[off4 + 2];
        const minC = r < g ? (r < b ? r : b) : (g < b ? g : b);
        if (minC >= 236 && chromaBuf[idx] <= 18) {
          mask[idx] = 1;
          queue[tail++] = idx;
        }
      };

      for (let x = 0; x < w; x++) {
        enqueueWhiteIfEligible(x);
        enqueueWhiteIfEligible((h - 1) * w + x);
      }
      for (let y = 1; y < h - 1; y++) {
        enqueueWhiteIfEligible(y * w);
        enqueueWhiteIfEligible(y * w + (w - 1));
      }

      while (head < tail) {
        const idx = queue[head++];
        const x = idx % w;
        const y = (idx - x) / w;
        if (x > 0) enqueueWhiteIfEligible(idx - 1);
        if (x + 1 < w) enqueueWhiteIfEligible(idx + 1);
        if (y > 0) enqueueWhiteIfEligible(idx - w);
        if (y + 1 < h) enqueueWhiteIfEligible(idx + w);
      }

      // Stage 1b: Expand from masked white backdrop into smooth neutral/achromatic 3D ground contact shadow
      const whiteEnd = tail;
      head = 0;
      for (let q = 0; q < whiteEnd; q++) {
        const idx = queue[q];
        const x = idx % w;
        const y = (idx - x) / w;
        const parentLum = lumBuf[idx];
        const checkShadowNeighbor = function (nIdx) {
          if (mask[nIdx] !== 0) return;
          const nLum = lumBuf[nIdx];
          const nChr = chromaBuf[nIdx];
          const isSoftBrightShadow = nLum >= 155 && nChr <= 28;
          const isNeutralMidShadow = nLum >= 82 && nChr <= 20 && (nLum >= 120 || Math.abs(nLum - parentLum) <= 40);
          if (isSoftBrightShadow || isNeutralMidShadow) {
            mask[nIdx] = 2;
            queue[tail++] = nIdx;
          }
        };
        if (x > 0) checkShadowNeighbor(idx - 1);
        if (x + 1 < w) checkShadowNeighbor(idx + 1);
        if (y > 0) checkShadowNeighbor(idx - w);
        if (y + 1 < h) checkShadowNeighbor(idx + w);
      }

      while (head < tail) {
        if (head < whiteEnd) { head = whiteEnd; if (head >= tail) break; }
        const idx = queue[head++];
        const x = idx % w;
        const y = (idx - x) / w;
        const parentLum = lumBuf[idx];
        const tryShadow = function (nIdx) {
          if (mask[nIdx] !== 0) return;
          const nLum = lumBuf[nIdx];
          const nChr = chromaBuf[nIdx];
          const isSoftBrightShadow = nLum >= 155 && nChr <= 28;
          const isNeutralMidShadow = nLum >= 82 && nChr <= 20 && (nLum >= 120 || Math.abs(nLum - parentLum) <= 40);
          if (isSoftBrightShadow || isNeutralMidShadow) {
            mask[nIdx] = 2;
            queue[tail++] = nIdx;
          }
        };
        if (x > 0) tryShadow(idx - 1);
        if (x + 1 < w) tryShadow(idx + 1);
        if (y > 0) tryShadow(idx - w);
        if (y + 1 < h) tryShadow(idx + w);
      }

      // Pass 2: Dominant shoe-upper hue histogram on remaining foreground pixels
      const hueBins = new Float64Array(36);
      let fgCount = 0;
      let chrCount = 0;
      let fgLumSum = 0;

      for (let i = 0; i < total; i++) {
        if (mask[i] !== 0) continue;
        const off4 = i * 4;
        if (d[off4 + 3] < 20) continue;
        fgCount++;
        const hsl = _rgbToHsl(d[off4], d[off4 + 1], d[off4 + 2]);
        fgLumSum += hsl.l;
        if (hsl.s >= 0.14 && hsl.l >= 0.10 && hsl.l <= 0.88) {
          chrCount++;
          const bin = Math.min(35, Math.floor(hsl.h / 10));
          hueBins[bin] += hsl.s;
        }
      }

      const isChromaticShoe = fgCount > 0 && (chrCount / fgCount) >= 0.08;
      const fgAvgLum = fgCount > 0 ? fgLumSum / fgCount : 0.45;

      if (isChromaticShoe) {
        let bestBin = 0;
        let bestScore = -1;
        for (let b = 0; b < 36; b++) {
          const score = hueBins[(b + 35) % 36] * 0.5 + hueBins[b] + hueBins[(b + 1) % 36] * 0.5;
          if (score > bestScore) {
            bestScore = score;
            bestBin = b;
          }
        }
        const domHueApprox = (bestBin + 0.5) * 10;
        let sinSum = 0, cosSum = 0, satSum = 0, domLumSum = 0, domWeightSum = 0;

        for (let i = 0; i < total; i++) {
          if (mask[i] !== 0) continue;
          const off4 = i * 4;
          if (d[off4 + 3] < 20) continue;
          const hsl = _rgbToHsl(d[off4], d[off4 + 1], d[off4 + 2]);
          if (hsl.s >= 0.14 && hsl.l >= 0.10 && hsl.l <= 0.88 && _hueDist(hsl.h, domHueApprox) <= 45) {
            const rad = (hsl.h * Math.PI) / 180;
            const wt = hsl.s;
            sinSum += Math.sin(rad) * wt;
            cosSum += Math.cos(rad) * wt;
            satSum += hsl.s * wt;
            domLumSum += hsl.l * wt;
            domWeightSum += wt;
          }
        }

        const domHue = domWeightSum > 0 ? (((Math.atan2(sinSum, cosSum) * 180) / Math.PI) + 360) % 360 : domHueApprox;
        const domSat = domWeightSum > 0 ? satSum / domWeightSum : 0.4;
        const domLum = domWeightSum > 0 ? domLumSum / domWeightSum : 0.45;
        const isDarkTarget = tl < 0.18;
        const isLightTarget = tl > 0.88;
        const isNeutralTarget = ts < 0.16 || isDarkTarget || isLightTarget;

        for (let i = 0; i < total; i++) {
          if (mask[i] !== 0) continue;
          const off4 = i * 4;
          if (d[off4 + 3] < 20) continue;

          const hsl = _rgbToHsl(d[off4], d[off4 + 1], d[off4 + 2]);
          const satWeight = _smoothStep(0.08, 0.18, hsl.s);
          if (satWeight <= 0.005) continue;

          const lumLow = _smoothStep(0.07, 0.14, hsl.l);
          const lumHigh = 1 - _smoothStep(0.84, 0.93, hsl.l);
          const lumWeight = lumLow * lumHigh;
          if (lumWeight <= 0.005) continue;

          const hd = _hueDist(hsl.h, domHue);
          const hueWeight = 1 - _smoothStep(40, 72, hd);
          const wgt = alpha * satWeight * lumWeight * hueWeight;
          if (wgt <= 0.005) continue;

          const hOut = isNeutralTarget ? hsl.h : th;
          const relSat = Math.min(1.5, hsl.s / Math.max(0.22, domSat));
          let targetSat;
          if (isDarkTarget) {
            targetSat = Math.min(ts, 0.12);
          } else if (isLightTarget) {
            targetSat = Math.min(ts, 0.16);
          } else if (isNeutralTarget) {
            targetSat = ts;
          } else {
            targetSat = Math.min(1, ts * (0.65 + 0.40 * relSat));
          }
          const sOut = hsl.s * (1 - wgt) + targetSat * wgt;

          let lOut;
          if (isDarkTarget) {
            const targetL = Math.max(0.03, Math.min(0.30, tl + (hsl.l - 0.12) * 0.34));
            lOut = hsl.l * (1 - wgt) + targetL * wgt;
          } else if (isLightTarget) {
            const targetL = Math.min(0.95, 0.78 + (hsl.l - 0.2) * 0.22);
            lOut = hsl.l * (1 - wgt) + targetL * wgt;
          } else {
            const lShiftScale = isNeutralTarget ? 0.72 : 0.45;
            lOut = Math.max(0.04, Math.min(0.96, hsl.l + (tl - domLum) * lShiftScale * wgt));
          }

          const outRgb = _hslToRgb(hOut, sOut, lOut);
          d[off4] = outRgb.r;
          d[off4 + 1] = outRgb.g;
          d[off4 + 2] = outRgb.b;
        }
      } else {
        // Achromatic shoe (e.g. black oxford / white sneaker): background + cast shadow already masked out
        const isNeutralTarget = ts < 0.12;
        for (let i = 0; i < total; i++) {
          if (mask[i] !== 0) continue;
          const off4 = i * 4;
          if (d[off4 + 3] < 20) continue;

          const hsl = _rgbToHsl(d[off4], d[off4 + 1], d[off4 + 2]);
          const lumWeight = 1 - _smoothStep(0.86, 0.95, hsl.l);
          const wgt = alpha * lumWeight;
          if (wgt <= 0.005) continue;

          const hOut = isNeutralTarget ? hsl.h : th;
          const sOut = hsl.s * (1 - wgt) + ts * wgt;
          const lOut = Math.max(0.05, Math.min(0.95, hsl.l + (tl - fgAvgLum) * 0.40 * wgt));
          const outRgb = _hslToRgb(hOut, sOut, lOut);
          d[off4] = outRgb.r;
          d[off4 + 1] = outRgb.g;
          d[off4 + 2] = outRgb.b;
        }
      }

      ctx.putImageData(imgData, 0, 0);
      return off.toDataURL('image/png');
    } catch (_) {
      return img.src;
    }
  }

  function _syncAiConceptToProductStage() {
    if (!aiConceptUrl) return;
    const mainEl = document.getElementById('studioAngleMain');
    const phEl = document.getElementById('studioAnglePlaceholder');
    if (phEl) phEl.style.display = 'none';
    if (!mainEl) return;
    if (angleCanvas) {
      try {
        mainEl.src = angleCanvas.toDataURL({ format: 'png', multiplier: 1 });
        mainEl.style.display = 'block';
        return;
      } catch (_) {}
    }
    if (aiLoadedImg) {
      mainEl.src = _renderRecoloredAiShoeDataUrl(aiLoadedImg, aiTintHex, aiTintStrength) || aiConceptUrl;
    } else {
      mainEl.src = aiConceptUrl;
    }
    mainEl.style.display = 'block';
  }

  function isOpen() {
    const view = document.getElementById('canvasEditorView');
    return !!(view && view.style.display !== 'none');
  }

  function setStatus(msg, isError) {
    const el = document.getElementById('canvasEditorStatus');
    if (!el) return;
    el.textContent = msg || '';
    el.style.display = msg ? 'block' : 'none';
    el.style.background = isError ? '#fef2f2' : '#d1fae5';
    el.style.color = isError ? '#991b1b' : '#065f46';
  }

  function ensureCanvas() {
    if (angleCanvas || typeof fabric === 'undefined') return angleCanvas;
    const canvasEl = document.getElementById('angleEditorCanvas');
    if (!canvasEl) return null;

    angleCanvas = new fabric.Canvas(canvasEl, {
      width: CANVAS_WIDTH,
      height: CANVAS_HEIGHT,
      preserveObjectStacking: true,
      selection: true
    });

    angleCanvas.on('object:modified', function () {
      if (!isApplyingAngleState) {
        saveCurrentAngleState();
        _syncAiConceptToProductStage();
      }
      updateToolbarState();
    });
    angleCanvas.on('object:added', function () {
      if (!isApplyingAngleState) {
        saveCurrentAngleState();
        _syncAiConceptToProductStage();
      }
      updateToolbarState();
    });
    angleCanvas.on('object:removed', function () {
      if (!isApplyingAngleState) {
        saveCurrentAngleState();
        _syncAiConceptToProductStage();
      }
      updateToolbarState();
    });
    angleCanvas.on('selection:created', updateToolbarState);
    angleCanvas.on('selection:updated', updateToolbarState);
    angleCanvas.on('selection:cleared', updateToolbarState);

    if (!keyHandlerBound) {
      keyHandlerBound = true;
      document.addEventListener('keydown', function (e) {
        if (!isOpen() || !angleCanvas) return;
        const tag = e.target && e.target.tagName ? e.target.tagName.toLowerCase() : '';
        if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
        if (e.key === 'Delete' || e.key === 'Backspace') {
          if (angleCanvas.getActiveObject()) {
            e.preventDefault();
            deleteSelected();
          }
        }
      });
    }

    setupCanvasDrop();
    return angleCanvas;
  }

  function setupCanvasDrop() {
    const stage = document.getElementById('canvasEditorStage');
    if (!stage || stage._canvasDropBound) return;
    stage._canvasDropBound = true;

    stage.addEventListener('dragover', function (e) {
      e.preventDefault();
      stage.classList.add('design-drop-target');
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
    });

    stage.addEventListener('dragleave', function () {
      stage.classList.remove('design-drop-target');
    });

    stage.addEventListener('drop', function (e) {
      e.preventDefault();
      stage.classList.remove('design-drop-target');
      if (!angleCanvas) return;

      const assetId = e.dataTransfer ? e.dataTransfer.getData('text/plain') : '';
      const assets = typeof VAYELLE_DESIGN_ASSETS !== 'undefined' ? VAYELLE_DESIGN_ASSETS : [];
      const fallbackAsset = typeof selectedDesignAsset !== 'undefined' ? selectedDesignAsset : null;
      const asset = assets.find(function (a) { return a.asset_id === assetId; }) || fallbackAsset;
      if (!asset) return;

      const ptr = angleCanvas.getPointer(e);
      addDecorationAsset(asset, ptr);
    });
  }

  function saveCurrentAngleState() {
    if (!angleCanvas) return;
    const serialized = angleCanvas.toObject(CUSTOM_PROPS);
    delete serialized.backgroundImage;
    angleStates[currentAngle] = serialized;
  }

  function _applyAiConceptToCanvas() {
    if (!angleCanvas || !aiLoadedImg) return;
    const token = ++aiBgRenderToken;
    const waitingEl = document.getElementById('canvasEditorWaiting');
    if (waitingEl) waitingEl.style.display = 'none';

    const bgSrc = _renderRecoloredAiShoeDataUrl(aiLoadedImg, aiTintHex, aiTintStrength) || aiConceptUrl;
    fabric.Image.fromURL(bgSrc, function (img) {
      if (token !== aiBgRenderToken || !img || !angleCanvas) return;
      const sx = (CANVAS_WIDTH * 0.9) / Math.max(1, img.width || CANVAS_WIDTH);
      const sy = (CANVAS_HEIGHT * 0.9) / Math.max(1, img.height || CANVAS_HEIGHT);
      const scale = Math.min(sx, sy);

      angleCanvas.setBackgroundColor('#ffffff', function () {
        angleCanvas.setBackgroundImage(img, function () {
          angleCanvas.renderAll();
          _syncAiConceptToProductStage();
        }, {
          originX: 'center',
          originY: 'center',
          left: CANVAS_WIDTH / 2,
          top: CANVAS_HEIGHT / 2,
          scaleX: scale,
          scaleY: scale
        });
      });
    }, { crossOrigin: 'anonymous' });
  }

  function _loadAiConceptImage(url) {
    const waitingEl = document.getElementById('canvasEditorWaiting');
    if (!url) return;
    if (aiLoadedImg && aiLoadedImg._sourceUrl === url && aiLoadedImg.complete) {
      _applyAiConceptToCanvas();
      return;
    }
    const loaderImg = new Image();
    loaderImg.crossOrigin = 'anonymous';
    loaderImg._sourceUrl = url;
    loaderImg.onload = function () {
      if (aiConceptUrl !== url) return;
      aiLoadedImg = loaderImg;
      if (waitingEl) waitingEl.style.display = 'none';
      _applyAiConceptToCanvas();
    };
    loaderImg.onerror = function () {
      if (waitingEl) waitingEl.style.display = 'none';
    };
    loaderImg.src = url;
  }

  function applyAngleBackground(angleKey) {
    if (!angleCanvas) return;
    if (aiConceptUrl) {
      _loadAiConceptImage(aiConceptUrl);
      return;
    }
    const images = typeof studioAngleImages !== 'undefined' ? studioAngleImages : {};
    const src = images[angleKey];
    const waitingEl = document.getElementById('canvasEditorWaiting');

    if (!src) {
      angleCanvas.setBackgroundImage(null, angleCanvas.renderAll.bind(angleCanvas));
      angleCanvas.setBackgroundColor('#f5f4f1', angleCanvas.renderAll.bind(angleCanvas));
      if (waitingEl) waitingEl.style.display = 'grid';
      return;
    }

    if (waitingEl) waitingEl.style.display = 'none';
    fabric.Image.fromURL(src, function (img) {
      if (!img || !angleCanvas) return;
      const sx = CANVAS_WIDTH / Math.max(1, img.width || CANVAS_WIDTH);
      const sy = CANVAS_HEIGHT / Math.max(1, img.height || CANVAS_HEIGHT);
      const scale = Math.min(sx, sy);

      angleCanvas.setBackgroundColor('#f5f4f1', function () {
        angleCanvas.setBackgroundImage(img, angleCanvas.renderAll.bind(angleCanvas), {
          originX: 'center',
          originY: 'center',
          left: CANVAS_WIDTH / 2,
          top: CANVAS_HEIGHT / 2,
          scaleX: scale,
          scaleY: scale
        });
      });
    }, { crossOrigin: 'anonymous' });
  }

  function selectAngle(angleKey) {
    if (!ANGLES.some(function (a) { return a.key === angleKey; })) return;
    ensureCanvas();
    if (!angleCanvas) return;

    if (angleKey !== currentAngle) {
      saveCurrentAngleState();
    }

    currentAngle = angleKey;
    isApplyingAngleState = true;
    angleCanvas.discardActiveObject();
    angleCanvas.getObjects().slice().forEach(function (obj) {
      angleCanvas.remove(obj);
    });

    const saved = angleStates[angleKey];
    const doneRestoring = function () {
      isApplyingAngleState = false;
      applyAngleBackground(angleKey);
      updateAngleSelectorUI();
      updateToolbarState();
    };

    if (saved && Array.isArray(saved.objects) && saved.objects.length) {
      fabric.util.enlivenObjects(saved.objects, function (enlivened) {
        (enlivened || []).forEach(function (obj) {
          angleCanvas.add(obj);
        });
        doneRestoring();
      });
    } else {
      doneRestoring();
    }
  }

  function updateAngleSelectorUI() {
    const images = typeof studioAngleImages !== 'undefined' ? studioAngleImages : {};
    document.querySelectorAll('#canvasEditorThumbs [data-angle]').forEach(function (btn) {
      const key = btn.dataset.angle;
      const active = key === currentAngle;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      const img = btn.querySelector('img');
      if (img && images[key]) img.src = images[key];
    });
  }

  function refreshImages() {
    updateAngleSelectorUI();
    if (angleCanvas) applyAngleBackground(currentAngle);
  }

  function addDecorationAsset(asset, point) {
    ensureCanvas();
    if (!angleCanvas || !asset || !asset.image_path) return;

    fabric.Image.fromURL(asset.image_path, function (img) {
      if (!img) return;
      const targetWidth = Number(asset.default_canvas_width) || 96;
      const scale = Math.max(0.12, Math.min(1.4, targetWidth / Math.max(1, img.width || 1)));
      const cx = point && typeof point.x === 'number' ? point.x : CANVAS_WIDTH / 2;
      const cy = point && typeof point.y === 'number' ? point.y : CANVAS_HEIGHT / 2;

      img.set({
        left: cx,
        top: cy,
        originX: 'center',
        originY: 'center',
        scaleX: scale,
        scaleY: scale,
        cornerColor: '#8d7448',
        cornerStrokeColor: '#ffffff',
        borderColor: '#8d7448',
        transparentCorners: false,
        cornerSize: 10,
        selectable: true,
        evented: true,
        hasControls: true,
        hasRotatingPoint: true,
        assetId: asset.asset_id,
        assetName: asset.asset_name,
        category: asset.category || '',
        canvasDecoId: 'ce-' + Date.now() + '-' + Math.random().toString(36).slice(2, 6)
      });
      img.setCoords();
      angleCanvas.add(img);
      angleCanvas.setActiveObject(img);
      angleCanvas.renderAll();
      saveCurrentAngleState();
      updateToolbarState();
      setStatus('Added "' + asset.asset_name + '" to ' + currentAngle + ' canvas.');
    }, { crossOrigin: 'anonymous' });
  }

  function addSelectedFromSidebar() {
    const asset = typeof selectedDesignAsset !== 'undefined' ? selectedDesignAsset : null;
    if (!asset) {
      setStatus('Select a decoration or text from the left sidebar first, or drag it onto the shoe.', true);
      return;
    }
    addDecorationAsset(asset);
  }

  function duplicateSelected() {
    if (!angleCanvas) return;
    const obj = angleCanvas.getActiveObject();
    if (!obj) return;
    obj.clone(function (cloned) {
      cloned.set({
        left: (obj.left || 0) + 22,
        top: (obj.top || 0) + 22,
        canvasDecoId: 'ce-' + Date.now() + '-' + Math.random().toString(36).slice(2, 6)
      });
      angleCanvas.add(cloned);
      angleCanvas.setActiveObject(cloned);
      angleCanvas.renderAll();
      saveCurrentAngleState();
      updateToolbarState();
    }, CUSTOM_PROPS);
  }

  function deleteSelected() {
    if (!angleCanvas) return;
    const active = angleCanvas.getActiveObjects();
    if (!active || !active.length) return;
    active.forEach(function (obj) { angleCanvas.remove(obj); });
    angleCanvas.discardActiveObject();
    angleCanvas.renderAll();
    saveCurrentAngleState();
    updateToolbarState();
  }

  function bringForward() {
    if (!angleCanvas) return;
    const obj = angleCanvas.getActiveObject();
    if (!obj) return;
    angleCanvas.bringForward(obj);
    angleCanvas.renderAll();
    saveCurrentAngleState();
  }

  function sendBackward() {
    if (!angleCanvas) return;
    const obj = angleCanvas.getActiveObject();
    if (!obj) return;
    angleCanvas.sendBackward(obj);
    angleCanvas.renderAll();
    saveCurrentAngleState();
  }

  function resetCurrentAngle() {
    if (!angleCanvas) return;
    isApplyingAngleState = true;
    angleCanvas.discardActiveObject();
    angleCanvas.getObjects().slice().forEach(function (obj) {
      angleCanvas.remove(obj);
    });
    angleStates[currentAngle] = null;
    isApplyingAngleState = false;
    angleCanvas.renderAll();
    updateToolbarState();
    setStatus('Reset ' + currentAngle + ' angle canvas.');
  }

  function updateToolbarState() {
    if (!angleCanvas) return;
    const hasSelection = !!angleCanvas.getActiveObject();
    const hasObjects = angleCanvas.getObjects().length > 0;
    ['canvasEditorBtnDuplicate', 'canvasEditorBtnDelete', 'canvasEditorBtnForward', 'canvasEditorBtnBackward'].forEach(function (id) {
      const btn = document.getElementById(id);
      if (btn) btn.disabled = !hasSelection;
    });
    const resetBtn = document.getElementById('canvasEditorBtnReset');
    if (resetBtn) resetBtn.disabled = !hasObjects;
  }

  async function saveDesign() {
    saveCurrentAngleState();
    const state = typeof designState !== 'undefined' ? designState : {};
    const nameInput = document.getElementById('designName');
    const designName = (nameInput && nameInput.value.trim()) || ('2D Canvas · ' + (state.shoe_name || 'Custom Shoe'));

    const snapshotAngles = {};
    ANGLES.forEach(function (a) {
      snapshotAngles[a.key] = angleStates[a.key] || { version: '5.3.0', objects: [] };
    });
    state.canvas_editor_angles = snapshotAngles;

    try {
      sessionStorage.setItem('vayelle_canvas_editor_' + (state.shoe_id || 'default'), JSON.stringify(snapshotAngles));
    } catch (_) {}

    try {
      const resp = await fetch('/api/designs/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          design_id: state.design_id || null,
          design_name: designName,
          shoe_id: state.shoe_id || '',
          shoe_name: state.shoe_name || '',
          component_colors: state.component_colors || {},
          estimated_price: state.estimated_price || state.base_price || 2500,
          design_state: {
            colors: state.colors || {},
            component_colors: state.component_colors || {},
            material: state.material || 'mesh',
            sole: state.sole || 'classic',
            canvas_editor_angles: snapshotAngles
          }
        })
      });
      if (resp.ok) {
        setStatus('Saved 2D Canvas design (' + designName + ').');
        return;
      }
      if (resp.status === 401) {
        setStatus('2D Canvas edits saved for this session. Sign in to save to your account.');
        return;
      }
      setStatus('2D Canvas edits saved for this session.');
    } catch (_) {
      setStatus('2D Canvas edits saved for this session.');
    }
  }

  function exportCurrentAnglePng() {
    if (!angleCanvas) return;
    angleCanvas.discardActiveObject();
    angleCanvas.renderAll();
    try {
      const url = angleCanvas.toDataURL({ format: 'png', multiplier: 1 });
      const link = document.createElement('a');
      link.download = 'vayelle-' + currentAngle + '-canvas.png';
      link.href = url;
      link.click();
      setStatus('Downloaded ' + currentAngle + ' angle PNG.');
    } catch (err) {
      setStatus('Could not export PNG: ' + (err && err.message ? err.message : 'error'), true);
    }
  }

  function open() {
    ensureCanvas();
    if (!initialized) {
      initialized = true;
      document.querySelectorAll('#canvasEditorThumbs [data-angle]').forEach(function (btn) {
        btn.addEventListener('click', function () {
          selectAngle(btn.dataset.angle);
        });
      });
    }
    selectAngle(currentAngle);
  }

  function setAiConceptImage(url, opts) {
    const clean = String(url || '').trim();
    if (!clean) return;
    const options = opts || {};
    ensureCanvas();
    if (!aiOriginalUrl || options.replaceOriginal) {
      aiOriginalUrl = clean;
    }
    aiConceptUrl = clean;
    if (options.tintHex !== undefined) aiTintHex = options.tintHex;
    if (options.tintStrength !== undefined) aiTintStrength = Number(options.tintStrength) || 0;
    if (angleCanvas) {
      _loadAiConceptImage(aiConceptUrl);
    }
  }

  function clearAiConceptImage() {
    aiConceptUrl = null;
    aiLoadedImg = null;
    aiTintHex = null;
    aiTintStrength = 0;
    if (angleCanvas) {
      applyAngleBackground(currentAngle);
    }
  }

  function setAiTintColor(hex, strength) {
    if (!aiConceptUrl) return;
    aiTintHex = hex || null;
    aiTintStrength = (strength !== undefined && strength !== null) ? Number(strength) : 0.6;
    if (angleCanvas) {
      _applyAiConceptToCanvas();
    }
  }

  function resetAiTint() {
    aiTintHex = null;
    aiTintStrength = 0;
    if (aiOriginalUrl) {
      aiConceptUrl = aiOriginalUrl;
      aiLoadedImg = null;
    }
    if (angleCanvas && aiConceptUrl) {
      _loadAiConceptImage(aiConceptUrl);
    }
  }

  function exportReferenceDataUrl(maxW, maxH) {
    if (!angleCanvas) return null;
    const prevActive = angleCanvas.getActiveObject();
    angleCanvas.discardActiveObject();
    angleCanvas.renderAll();
    const limitW = Number(maxW) || 480;
    const limitH = Number(maxH) || 360;
    const scale = Math.min(limitW / CANVAS_WIDTH, limitH / CANVAS_HEIGHT, 1);
    const outW = Math.max(1, Math.round(CANVAS_WIDTH * scale));
    const outH = Math.max(1, Math.round(CANVAS_HEIGHT * scale));
    let outUrl = null;
    try {
      const fullUrl = angleCanvas.toDataURL({ format: 'png', multiplier: 1 });
      const tmp = document.createElement('canvas');
      tmp.width = outW;
      tmp.height = outH;
      const ctx = tmp.getContext('2d');
      const srcEl = angleCanvas.lowerCanvasEl || angleCanvas.getElement();
      if (ctx && srcEl) {
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, outW, outH);
        ctx.drawImage(srcEl, 0, 0, outW, outH);
        outUrl = tmp.toDataURL('image/png');
      } else {
        outUrl = fullUrl;
      }
    } catch (_) {
      outUrl = null;
    }
    if (prevActive) {
      angleCanvas.setActiveObject(prevActive);
      angleCanvas.renderAll();
    }
    return outUrl;
  }

  root.VayelleCanvasEditor = {
    open: open,
    isOpen: isOpen,
    selectAngle: selectAngle,
    refreshImages: refreshImages,
    addDecorationAsset: addDecorationAsset,
    addSelectedFromSidebar: addSelectedFromSidebar,
    duplicateSelected: duplicateSelected,
    deleteSelected: deleteSelected,
    bringForward: bringForward,
    sendBackward: sendBackward,
    resetCurrentAngle: resetCurrentAngle,
    saveDesign: saveDesign,
    exportCurrentAnglePng: exportCurrentAnglePng,
    setAiConceptImage: setAiConceptImage,
    clearAiConceptImage: clearAiConceptImage,
    isAiConceptMode: isAiConceptMode,
    setAiTintColor: setAiTintColor,
    resetAiTint: resetAiTint,
    syncProductView: _syncAiConceptToProductStage,
    exportReferenceDataUrl: exportReferenceDataUrl,
    getAiConceptUrl: function () { return aiConceptUrl; },
    getAiOriginalUrl: function () { return aiOriginalUrl; },
    getCanvas: function () { return angleCanvas; },
    getCurrentAngle: function () { return currentAngle; },
    getAngleStates: function () { return angleStates; }
  };

  root.studioRefreshCanvasEditorImages = refreshImages;
})(typeof window !== 'undefined' ? window : globalThis);
