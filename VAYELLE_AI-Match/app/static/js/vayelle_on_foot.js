/**
 * VAYELLE — Shared Realistic On-Foot Preview Engine
 * Powers:
 *   1. Design Studio (/studio)
 *   2. Dedicated Peel-off & Paint Art Workspace (/peel-off/<shoe_id>)
 *   3. Full 3D Studio (/viewer)
 *   4. Standalone On-Foot Preview page (/on-foot)
 *
 * Captures the user's actual customized 3D shoe (model, component colors,
 * materials, sole profile, 3D decorations, Peel-off skins, Paint Art) with a
 * transparent background and composites it into calibrated Men's / Women's
 * lifestyle templates with realistic contact shadows and lighting blend.
 */
/* global THREE, VayelleState, VayellePeelPaint, Vayelle3DDecos, VayelleDecoSync, vayelleGetConfig */
(function (global) {
  'use strict';

  var _templates = Array.isArray(global.VAYELLE_ON_FOOT_TEMPLATES)
    ? global.VAYELLE_ON_FOOT_TEMPLATES.slice()
    : [];
  var _imageCache = {};
  var _renderTarget = null;

  var _state = {
    isOpen: false,
    standalone: false,
    product: null,
    context: null,          // { productGender, activeGender, allowGenderSwitch, isHeel, categoryLabel, shoeName }
    selectedTemplateId: null,
    zoom: 1.0,
    getCaptureContext: null,
    cachedCutouts: {},      // cache key: cameraPresetKey -> cropped canvas
    onClose: null,
    lastFocusedEl: null,
  };

  // Explicit toe/camera axis rules matching VAYELLE's GLB library so toes always face RIGHT (+X)
  var MODEL_ORIENTATION_OVERRIDES = {
    'vayelle-runner':        { axis: 'x', toeSign: -1, sideSign: -1 },
    'urban-runner':          { axis: 'x', toeSign: -1, sideSign: -1 },
    'retro-flex':            { axis: 'x', toeSign: -1, sideSign: -1 },
    'vayelle-heel':          { axis: 'x', toeSign: -1, sideSign: -1 },
    'cloud-street':          { axis: 'x', toeSign:  1, sideSign:  1 },
    'mono-classic':          { axis: 'x', toeSign:  1, sideSign:  1 },
    'vayelle-court':         { axis: 'x', toeSign:  1, sideSign:  1 },
    'vayelle-atelier':       { axis: 'z', toeSign: -1, sideSign: -1 },
    'imported-air_jordan_1': { axis: 'z', toeSign:  1, sideSign:  1 },
  };

  function _normalizeGender(raw) {
    var val = String(raw || '').trim().toLowerCase();
    if (val === 'women' || val === 'woman' || val === 'female' || val === 'f' || val === 'womens' || val === "women's") return 'women';
    if (val === 'men' || val === 'man' || val === 'male' || val === 'm' || val === 'mens' || val === "men's") return 'men';
    if (val === 'unisex' || val === 'all' || val === 'both') return 'unisex';
    return '';
  }

  function resolveGenderContext(product) {
    var doc = product && typeof product === 'object' ? product : {};
    var shoeName = doc.shoe_name || doc.name || doc.title || 'VAYELLE Shoe';
    var categoryRaw = doc.category_slug || doc.category || doc.type || 'Sneakers';
    var categorySlug = String(categoryRaw).trim().toLowerCase();
    var categoryLabel = doc.category || (categorySlug.charAt(0).toUpperCase() + categorySlug.slice(1));
    var isHeel = /heel|stiletto|pump|sandal|slingback/i.test(categorySlug) || /\bheels?\b/i.test(shoeName);
    var genderNorm = _normalizeGender(doc.gender || doc.audience_category);

    if (genderNorm === 'women' || isHeel) {
      return {
        shoeName: shoeName,
        categoryLabel: categoryLabel,
        categorySlug: categorySlug,
        isHeel: isHeel,
        productGender: 'women',
        activeGender: 'women',
        allowGenderSwitch: false,
      };
    }
    if (genderNorm === 'men') {
      return {
        shoeName: shoeName,
        categoryLabel: categoryLabel,
        categorySlug: categorySlug,
        isHeel: false,
        productGender: 'men',
        activeGender: 'men',
        allowGenderSwitch: false,
      };
    }
    return {
      shoeName: shoeName,
      categoryLabel: categoryLabel,
      categorySlug: categorySlug,
      isHeel: false,
      productGender: 'unisex',
      activeGender: 'men',
      allowGenderSwitch: true,
    };
  }

  function _ensureTemplatesLoaded() {
    if (_templates.length) return Promise.resolve(_templates);
    return fetch('/api/on-foot/templates')
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (data && Array.isArray(data.templates)) {
          _templates = data.templates;
        }
        return _templates;
      })
      .catch(function () { return _templates; });
  }

  function _getTemplatesForGender(gender) {
    var target = (gender === 'women') ? 'women' : 'men';
    var list = _templates.filter(function (t) { return t.gender === target; });
    return list.length ? list : _templates.slice(0, 3);
  }

  function _loadImage(url) {
    if (_imageCache[url] && _imageCache[url].complete && _imageCache[url].naturalWidth > 0) {
      return Promise.resolve(_imageCache[url]);
    }
    return new Promise(function (resolve, reject) {
      var img = new Image();
      if (/^https?:\/\//i.test(url)) {
        img.crossOrigin = 'anonymous';
      }
      img.onload = function () {
        _imageCache[url] = img;
        resolve(img);
      };
      img.onerror = function () {
        reject(new Error('Could not load on-foot template image: ' + url));
      };
      img.src = url;
    });
  }

  function _resolveOrientation(shoeRoot, cfg, modelConfigId) {
    var key = String(modelConfigId || (cfg && (cfg.id || cfg.modelConfigId)) || '').trim().toLowerCase();
    if (key && MODEL_ORIENTATION_OVERRIDES[key]) {
      return MODEL_ORIENTATION_OVERRIDES[key];
    }
    if (cfg && cfg.soleAxis === 'z') {
      var hdZ = Number(cfg.heelDirection || 1) >= 0 ? 1 : -1;
      return { axis: 'z', toeSign: -hdZ, sideSign: -hdZ };
    }
    if (cfg && (cfg.heelDirection !== undefined || cfg.heelDirectionX !== undefined)) {
      var hdX = Number(cfg.heelDirection || cfg.heelDirectionX || 1) >= 0 ? 1 : -1;
      return { axis: 'x', toeSign: -hdX, sideSign: -hdX };
    }
    if (shoeRoot && typeof THREE !== 'undefined') {
      var b = new THREE.Box3().setFromObject(shoeRoot);
      var s = b.getSize(new THREE.Vector3());
      if (s.z > s.x * 1.15) {
        return { axis: 'z', toeSign: -1, sideSign: -1 };
      }
    }
    return { axis: 'x', toeSign: -1, sideSign: -1 };
  }

  function _computeCameraVector(shoeRoot, cfg, modelConfigId, cameraPreset) {
    var orient = _resolveOrientation(shoeRoot, cfg, modelConfigId);
    var yawRad = THREE.MathUtils.degToRad(Math.abs(Number((cameraPreset && cameraPreset.yawDeg) || 15)));
    var elevRad = THREE.MathUtils.degToRad(Number((cameraPreset && cameraPreset.elevationDeg) || 12));

    var toeVec = orient.axis === 'z'
      ? new THREE.Vector3(0, 0, orient.toeSign)
      : new THREE.Vector3(orient.toeSign, 0, 0);
    var sideVec = orient.axis === 'z'
      ? new THREE.Vector3(orient.sideSign, 0, 0)
      : new THREE.Vector3(0, 0, orient.sideSign);

    var horiz = sideVec.clone().multiplyScalar(Math.cos(yawRad))
      .add(toeVec.clone().multiplyScalar(Math.sin(yawRad)))
      .normalize();

    return new THREE.Vector3(
      horiz.x * Math.cos(elevRad),
      Math.sin(elevRad),
      horiz.z * Math.cos(elevRad)
    ).normalize();
  }

  function _isAncestorOf(candidate, target) {
    var cur = target;
    while (cur) {
      if (cur === candidate) return true;
      cur = cur.parent;
    }
    return false;
  }

  function _trimTransparentCanvas(srcCanvas) {
    var w = srcCanvas.width;
    var h = srcCanvas.height;
    var ctx = srcCanvas.getContext('2d');
    var data = ctx.getImageData(0, 0, w, h).data;
    var minX = w, minY = h, maxX = -1, maxY = -1;

    for (var y = 0; y < h; y++) {
      var row = y * w * 4;
      for (var x = 0; x < w; x++) {
        if (data[row + x * 4 + 3] > 10) {
          if (x < minX) minX = x;
          if (x > maxX) maxX = x;
          if (y < minY) minY = y;
          if (y > maxY) maxY = y;
        }
      }
    }

    if (maxX < minX || maxY < minY) {
      return srcCanvas;
    }

    var pad = 4;
    minX = Math.max(0, minX - pad);
    minY = Math.max(0, minY - pad);
    maxX = Math.min(w - 1, maxX + pad);
    maxY = Math.min(h - 1, maxY + pad);

    var cw = maxX - minX + 1;
    var ch = maxY - minY + 1;
    var out = document.createElement('canvas');
    out.width = cw;
    out.height = ch;
    out.getContext('2d').drawImage(srcCanvas, minX, minY, cw, ch, 0, 0, cw, ch);
    return out;
  }

  /**
   * Capture the live Three.js shoe with a transparent background and return
   * a tightly cropped 2D canvas of the customized shoe.
   */
  function captureFromThreeScene(opts) {
    if (!opts || !opts.renderer || !opts.scene || !opts.camera || !opts.shoeRoot) {
      throw new Error('3D shoe model is not ready yet.');
    }
    var renderer = opts.renderer;
    var scene = opts.scene;
    var camera = opts.camera;
    var controls = opts.controls || null;
    var shoeRoot = opts.shoeRoot;
    var cfg = opts.cfg || null;
    var modelConfigId = opts.modelConfigId || (opts.product && opts.product.model_config_id) || '';
    var peelPaintCtrl = opts.peelPaintController || null;
    var cameraPreset = opts.cameraPreset || { yawDeg: -15, elevationDeg: 12, distanceFactor: 2.45 };

    var width = opts.width || 960;
    var height = opts.height || 640;

    if (!_renderTarget || _renderTarget.width !== width || _renderTarget.height !== height) {
      if (_renderTarget) _renderTarget.dispose();
      _renderTarget = new THREE.WebGLRenderTarget(width, height, {
        format: THREE.RGBAFormat,
        type: THREE.UnsignedByteType,
        depthBuffer: true,
        minFilter: THREE.LinearFilter,
        magFilter: THREE.LinearFilter,
      });
      if (_renderTarget.texture) {
        _renderTarget.texture.encoding = THREE.sRGBEncoding;
      }
    }

    // Save Three.js state to restore cleanly
    var savedBg = scene.background;
    var savedFog = scene.fog;
    var savedClearColor = new THREE.Color();
    renderer.getClearColor(savedClearColor);
    var savedClearAlpha = renderer.getClearAlpha();
    var savedCamPos = camera.position.clone();
    var savedCamUp = camera.up.clone();
    var savedAspect = camera.aspect;
    var savedTarget = controls ? controls.target.clone() : new THREE.Vector3();
    var savedControlsEnabled = controls ? controls.enabled : false;
    var savedHighlight = (peelPaintCtrl && peelPaintCtrl._opts) ? peelPaintCtrl._opts.highlightEnabled : null;
    var savedVisibility = [];

    try {
      if (controls) controls.enabled = false;
      if (peelPaintCtrl && peelPaintCtrl._opts) {
        peelPaintCtrl._opts.highlightEnabled = false;
        if (typeof peelPaintCtrl._refreshHighlights === 'function') {
          peelPaintCtrl._refreshHighlights();
        }
      }

      // Hide non-shoe, non-light scene elements (floors, pedestals, shadow catchers)
      scene.children.forEach(function (child) {
        if (!child || child.isLight || child === shoeRoot || _isAncestorOf(child, shoeRoot)) return;
        savedVisibility.push({ obj: child, visible: child.visible });
        child.visible = false;
      });
      if (opts.shadowCatcher) {
        savedVisibility.push({ obj: opts.shadowCatcher, visible: opts.shadowCatcher.visible });
        opts.shadowCatcher.visible = false;
      }

      scene.background = null;
      scene.fog = null;
      renderer.setClearColor(0x000000, 0);

      shoeRoot.updateMatrixWorld(true);
      var bounds = new THREE.Box3().setFromObject(shoeRoot);
      var center = bounds.getCenter(new THREE.Vector3());
      var size = bounds.getSize(new THREE.Vector3());
      var maxDim = Math.max(size.x, size.y, size.z, 0.1);
      var dist = maxDim * Number(cameraPreset.distanceFactor || 2.45);

      var dir = _computeCameraVector(shoeRoot, cfg, modelConfigId, cameraPreset);
      camera.up.set(0, 1, 0);
      camera.position.copy(center).add(dir.multiplyScalar(dist));
      camera.lookAt(center);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();

      renderer.setRenderTarget(_renderTarget);
      renderer.clear(true, true, true);
      renderer.render(scene, camera);

      var pixels = new Uint8Array(width * height * 4);
      renderer.readRenderTargetPixels(_renderTarget, 0, 0, width, height, pixels);

      var shot = document.createElement('canvas');
      shot.width = width;
      shot.height = height;
      var ctx = shot.getContext('2d');
      var imgData = ctx.createImageData(width, height);
      var rowBytes = width * 4;
      for (var y = 0; y < height; y++) {
        var srcStart = (height - 1 - y) * rowBytes;
        imgData.data.set(pixels.subarray(srcStart, srcStart + rowBytes), y * rowBytes);
      }
      ctx.putImageData(imgData, 0, 0);
      return _trimTransparentCanvas(shot);
    } finally {
      renderer.setRenderTarget(null);
      scene.background = savedBg;
      scene.fog = savedFog;
      renderer.setClearColor(savedClearColor, savedClearAlpha);

      savedVisibility.forEach(function (entry) {
        if (entry && entry.obj) entry.obj.visible = entry.visible;
      });

      if (peelPaintCtrl && peelPaintCtrl._opts && savedHighlight !== null) {
        peelPaintCtrl._opts.highlightEnabled = savedHighlight;
        if (typeof peelPaintCtrl._refreshHighlights === 'function') {
          peelPaintCtrl._refreshHighlights();
        }
      }

      camera.position.copy(savedCamPos);
      camera.up.copy(savedCamUp);
      camera.aspect = savedAspect;
      camera.lookAt(savedTarget);
      camera.updateProjectionMatrix();
      if (controls) {
        controls.target.copy(savedTarget);
        controls.enabled = savedControlsEnabled;
        controls.update();
      }
      renderer.render(scene, camera);
    }
  }

  function _drawSoftEllipseShadow(ctx, cx, cy, rx, ry, alpha) {
    if (rx <= 1 || ry <= 1 || alpha <= 0) return;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(1, ry / rx);
    var grad = ctx.createRadialGradient(0, 0, rx * 0.1, 0, 0, rx);
    grad.addColorStop(0, 'rgba(18, 16, 14, ' + alpha.toFixed(3) + ')');
    grad.addColorStop(0.55, 'rgba(18, 16, 14, ' + (alpha * 0.42).toFixed(3) + ')');
    grad.addColorStop(1, 'rgba(18, 16, 14, 0)');
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(0, 0, rx, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  function _applySubtleAmbientTint(cutoutCanvas, tintStr) {
    if (!tintStr) return cutoutCanvas;
    var tmp = document.createElement('canvas');
    tmp.width = cutoutCanvas.width;
    tmp.height = cutoutCanvas.height;
    var tctx = tmp.getContext('2d');
    tctx.drawImage(cutoutCanvas, 0, 0);
    tctx.globalCompositeOperation = 'source-atop';
    tctx.fillStyle = tintStr;
    tctx.fillRect(0, 0, tmp.width, tmp.height);
    tctx.globalCompositeOperation = 'source-over';
    return tmp;
  }

  /**
   * Composite the transparent customized shoe onto the calibrated lifestyle template.
   */
  function renderComposite(canvasEl, template, bgImg, shoeCutout, isHeel) {
    if (!canvasEl || !template || !bgImg || !shoeCutout) return;
    var W = canvasEl.width || 1280;
    var H = canvasEl.height || 800;
    var ctx = canvasEl.getContext('2d');
    ctx.clearRect(0, 0, W, H);

    // 1. Background lifestyle/foot template (cover fit)
    var imgRatio = bgImg.naturalWidth / Math.max(1, bgImg.naturalHeight);
    var canvasRatio = W / H;
    var sx = 0, sy = 0, sw = bgImg.naturalWidth, sh = bgImg.naturalHeight;
    if (imgRatio > canvasRatio) {
      sw = bgImg.naturalHeight * canvasRatio;
      sx = (bgImg.naturalWidth - sw) * 0.5;
    } else if (imgRatio < canvasRatio) {
      sh = bgImg.naturalWidth / canvasRatio;
      sy = (bgImg.naturalHeight - sh) * 0.5;
    }
    ctx.drawImage(bgImg, sx, sy, sw, sh, 0, 0, W, H);

    // 2. Calibrated shoe sizing & ankle/ground anchoring
    var p = (isHeel && template.heelPlacement)
      ? Object.assign({}, template.placement || {}, template.heelPlacement)
      : (template.placement || {});

    var maxW = Number(p.maxWidth || 0.37) * W;
    var maxH = Number(p.maxHeight || 0.27) * H;
    var scale = Math.min(maxW / Math.max(1, shoeCutout.width), maxH / Math.max(1, shoeCutout.height));
    var drawW = shoeCutout.width * scale;
    var drawH = shoeCutout.height * scale;

    // Align the shoe collar horizontally with the rendered ankle while keeping outsole flush on groundY
    var ankleX = Number(p.ankleX || 0.40) * W;
    var collarRatio = isHeel ? 0.34 : 0.25;
    var drawX = ankleX - drawW * collarRatio;
    var groundY = Number(p.anchorY || 0.860) * H;
    var drawY = groundY - drawH;

    // Anchor contact shadows tightly against the outsole bottom so the shoe sits firmly grounded
    var shadowY = groundY - 4;
    var shadowOpacity = Number(p.shadowOpacity || 0.38);

    // 3. Soft directional ambient shadow + contact occlusion shadow under sole
    if (isHeel) {
      // Heel stiletto tip shadow (left) + forefoot sole pad shadow (right)
      _drawSoftEllipseShadow(ctx, drawX + drawW * 0.14, shadowY, drawW * 0.11, drawH * 0.045, shadowOpacity * 0.90);
      _drawSoftEllipseShadow(ctx, drawX + drawW * 0.68, shadowY - 1, drawW * 0.26, drawH * 0.06, shadowOpacity * 0.92);
      _drawSoftEllipseShadow(ctx, drawX + drawW * 0.46, shadowY + 3, drawW * 0.50, drawH * 0.08, shadowOpacity * 0.40);
    } else {
      _drawSoftEllipseShadow(ctx, drawX + drawW * 0.52, shadowY + 2, drawW * 0.54 * Number(p.shadowScaleX || 0.95), drawH * 0.11, shadowOpacity * 0.52);
      _drawSoftEllipseShadow(ctx, drawX + drawW * 0.50, shadowY - 3, drawW * 0.46, drawH * 0.055, shadowOpacity * 0.94);
    }

    // 4. Draw customized shoe with subtle environmental tint & gentle shadow
    var tintedShoe = _applySubtleAmbientTint(shoeCutout, p.ambientTint);
    var rotRad = ((Number(p.rotationDeg) || 0) * Math.PI) / 180;
    ctx.save();
    ctx.translate(drawX + drawW * 0.5, drawY + drawH);
    ctx.rotate(rotRad);
    ctx.shadowColor = 'rgba(0, 0, 0, 0.16)';
    ctx.shadowBlur = 10;
    ctx.shadowOffsetX = 4;
    ctx.shadowOffsetY = 4;
    ctx.drawImage(tintedShoe, -drawW * 0.5, -drawH, drawW, drawH);
    ctx.restore();
  }

  function _els() {
    return {
      modal: document.getElementById('vyOnFootModal'),
      shoeName: document.getElementById('onFootShoeName'),
      categoryBadge: document.getElementById('onFootCategoryBadge'),
      contextBadge: document.getElementById('onFootContextBadge'),
      canvas: document.getElementById('onFootCanvas'),
      loading: document.getElementById('onFootLoading'),
      loadingText: document.getElementById('onFootLoadingText'),
      error: document.getElementById('onFootError'),
      genderBox: document.getElementById('onFootGenderBox'),
      genderSwitch: document.getElementById('onFootGenderSwitch'),
      templates: document.getElementById('onFootTemplates'),
      zoomReadout: document.getElementById('onFootZoomReadout'),
      returnBtn: document.getElementById('onFootReturnBtn'),
    };
  }

  function _setLoading(visible, text) {
    var els = _els();
    if (!els.loading) return;
    els.loading.hidden = !visible;
    if (text && els.loadingText) els.loadingText.textContent = text;
  }

  function _setError(msg) {
    var els = _els();
    if (!els.error) return;
    if (!msg) {
      els.error.hidden = true;
      els.error.textContent = '';
    } else {
      els.error.hidden = false;
      els.error.textContent = msg;
    }
  }

  function _applyZoom() {
    var els = _els();
    if (els.canvas) {
      els.canvas.style.transform = 'scale(' + _state.zoom.toFixed(2) + ')';
    }
    if (els.zoomReadout) {
      els.zoomReadout.textContent = Math.round(_state.zoom * 100) + '%';
    }
  }

  function _renderHeaderAndGenderControls() {
    var els = _els();
    var ctx = _state.context;
    if (!ctx) return;

    if (els.shoeName) els.shoeName.textContent = ctx.shoeName;
    if (els.categoryBadge) els.categoryBadge.textContent = ctx.categoryLabel;
    if (els.contextBadge) {
      els.contextBadge.textContent = ctx.activeGender === 'women'
        ? "Women's On-Foot Preview"
        : "Men's On-Foot Preview";
    }

    if (els.genderBox) {
      els.genderBox.hidden = !ctx.allowGenderSwitch;
    }
    if (els.genderSwitch) {
      els.genderSwitch.querySelectorAll('.vy-onfoot-gender-btn').forEach(function (btn) {
        btn.classList.toggle('is-active', btn.getAttribute('data-gender') === ctx.activeGender);
      });
    }
  }

  function _renderTemplateCards() {
    var els = _els();
    if (!els.templates || !_state.context) return;
    var list = _getTemplatesForGender(_state.context.activeGender);
    if (!list.length) {
      els.templates.innerHTML = '<div class="vy-onfoot-note">No templates available.</div>';
      return;
    }
    var hasSelected = list.some(function (t) { return t.id === _state.selectedTemplateId; });
    if (!hasSelected) {
      _state.selectedTemplateId = list[0].id;
    }

    els.templates.innerHTML = '';
    list.forEach(function (tpl) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'vy-onfoot-template-card' + (tpl.id === _state.selectedTemplateId ? ' is-selected' : '');
      btn.setAttribute('data-template-id', tpl.id);

      var img = document.createElement('img');
      img.className = 'vy-onfoot-template-thumb';
      img.src = tpl.image_url;
      img.alt = tpl.name;

      var meta = document.createElement('div');
      var title = document.createElement('div');
      title.className = 'vy-onfoot-template-title';
      title.textContent = tpl.name;
      var sub = document.createElement('div');
      sub.className = 'vy-onfoot-template-sub';
      sub.textContent = tpl.subtitle || '';
      meta.appendChild(title);
      meta.appendChild(sub);

      btn.appendChild(img);
      btn.appendChild(meta);
      btn.addEventListener('click', function () {
        selectTemplate(tpl.id);
      });
      els.templates.appendChild(btn);
    });
  }

  function _getActiveTemplate() {
    var list = _getTemplatesForGender(_state.context ? _state.context.activeGender : 'men');
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === _state.selectedTemplateId) return list[i];
    }
    return list[0] || _templates[0] || null;
  }

  function _renderCurrentScene() {
    var els = _els();
    var tpl = _getActiveTemplate();
    if (!tpl || !els.canvas) return Promise.resolve();

    _setError('');
    _setLoading(true, 'Capturing your customized shoe on-foot…');

    var camPreset = tpl.camera || { yawDeg: -15, elevationDeg: 12, distanceFactor: 2.45 };
    var cacheKey = [camPreset.yawDeg, camPreset.elevationDeg, camPreset.distanceFactor].join(':');

    return Promise.resolve()
      .then(function () {
        if (_state.cachedCutouts[cacheKey]) {
          return _state.cachedCutouts[cacheKey];
        }
        if (typeof _state.getCaptureContext !== 'function') {
          throw new Error('3D shoe capture source is unavailable.');
        }
        var capCtx = _state.getCaptureContext();
        if (!capCtx || !capCtx.shoeRoot) {
          throw new Error('Shoe 3D model is still loading. Please wait a moment and try again.');
        }
        var cutout = captureFromThreeScene(Object.assign({}, capCtx, {
          product: _state.product,
          cameraPreset: camPreset,
        }));
        _state.cachedCutouts[cacheKey] = cutout;
        return cutout;
      })
      .then(function (cutout) {
        return _loadImage(tpl.image_url).then(function (bgImg) {
          renderComposite(els.canvas, tpl, bgImg, cutout, !!(_state.context && _state.context.isHeel));
          _setLoading(false);
        });
      })
      .catch(function (err) {
        _setLoading(false);
        _setError((err && err.message) ? err.message : 'Unable to render On-Foot Preview.');
      });
  }

  function open(options) {
    var opts = options || {};
    var els = _els();
    if (!els.modal) return Promise.resolve();

    _state.lastFocusedEl = document.activeElement;
    _state.isOpen = true;
    _state.standalone = false;
    _state.product = opts.product || {};
    _state.context = resolveGenderContext(_state.product);
    if (opts.preferredGender === 'men' || opts.preferredGender === 'women') {
      if (_state.context.allowGenderSwitch) {
        _state.context.activeGender = opts.preferredGender;
      }
    }
    _state.selectedTemplateId = null;
    _state.zoom = 1.0;
    _state.cachedCutouts = {};
    _state.getCaptureContext = opts.getCaptureContext || null;
    _state.onClose = typeof opts.onClose === 'function' ? opts.onClose : null;

    if (els.returnBtn && opts.returnLabel) {
      els.returnBtn.textContent = opts.returnLabel;
    }

    els.modal.hidden = false;
    els.modal.classList.add('is-open');
    document.body.style.overflow = 'hidden';

    _applyZoom();
    _renderHeaderAndGenderControls();

    return _ensureTemplatesLoaded().then(function () {
      _renderTemplateCards();
      return _renderCurrentScene();
    });
  }

  function close() {
    if (_state.standalone) return;
    var els = _els();
    if (!els.modal) return;
    _state.isOpen = false;
    els.modal.classList.remove('is-open');
    els.modal.hidden = true;
    document.body.style.overflow = '';
    if (_state.onClose) {
      try { _state.onClose(); } catch (e) { /* ignore */ }
    }
    if (_state.lastFocusedEl && typeof _state.lastFocusedEl.focus === 'function') {
      try { _state.lastFocusedEl.focus(); } catch (e) { /* ignore */ }
    }
  }

  function setGender(gender) {
    if (!_state.context || !_state.context.allowGenderSwitch) return;
    var norm = (gender === 'women') ? 'women' : 'men';
    if (_state.context.activeGender === norm) return;
    _state.context.activeGender = norm;
    _state.selectedTemplateId = null;
    _renderHeaderAndGenderControls();
    _renderTemplateCards();
    _renderCurrentScene();
  }

  function selectTemplate(templateId) {
    if (!templateId || _state.selectedTemplateId === templateId) return;
    _state.selectedTemplateId = templateId;
    _renderTemplateCards();
    _renderCurrentScene();
  }

  function zoom(delta) {
    _state.zoom = Math.max(1.0, Math.min(2.2, Number((_state.zoom + delta).toFixed(2))));
    _applyZoom();
  }

  function resetView() {
    _state.zoom = 1.0;
    _applyZoom();
  }

  function _applyStandaloneCustomization(group, cfg, stateData) {
    if (!group || !cfg) return;
    var compColors = (stateData && stateData.componentColors) || {};
    var materialId = (stateData && stateData.material) || cfg.defaultMaterial || 'mesh';
    var matPreset = {
      mesh:   { roughness: 0.85, metalness: 0.04 },
      canvas: { roughness: 0.90, metalness: 0.02 },
      leather:{ roughness: 0.42, metalness: 0.06 },
      suede:  { roughness: 0.94, metalness: 0.01 },
      patent: { roughness: 0.14, metalness: 0.12 },
      knit:   { roughness: 0.88, metalness: 0.02 },
    }[materialId] || { roughness: 0.72, metalness: 0.05 };

    var hiddenSet = {};
    (cfg.hiddenNodes || []).forEach(function (n) { hiddenSet[n] = true; });

    group.traverse(function (obj) {
      if (!obj.isMesh) return;
      if (hiddenSet[obj.name]) { obj.visible = false; return; }
      if (obj.name && obj.name.indexOf('PEEL_OFF_') === 0) {
        obj.visible = false;
        return;
      }
      var mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      mats.forEach(function (m) {
        if (!m) return;
        Object.keys(cfg.components || {}).forEach(function (ck) {
          var spec = cfg.components[ck];
          var matched = false;
          if (spec.identifyBy === 'node' && obj.name === ck) matched = true;
          if (spec.identifyBy === 'material' && m.name === ck) matched = true;
          if (Array.isArray(spec.matchNames) && (spec.matchNames.indexOf(obj.name) >= 0 || spec.matchNames.indexOf(m.name) >= 0)) {
            matched = true;
          }
          if (matched && compColors[ck]) {
            m.color.set(compColors[ck]);
            if (typeof m.roughness === 'number' && !/sole/i.test(ck)) {
              m.roughness = matPreset.roughness;
              m.metalness = matPreset.metalness;
            }
            m.needsUpdate = true;
          }
        });
      });
    });
  }

  function initStandalonePage(config) {
    var cfgObj = config || {};
    var product = cfgObj.product || {};
    var stateData = cfgObj.customization || {};

    _state.standalone = true;
    _state.product = product;
    _state.context = resolveGenderContext(product);
    _state.zoom = 1.0;
    _state.cachedCutouts = {};

    _applyZoom();
    _renderHeaderAndGenderControls();

    _ensureTemplatesLoaded().then(function () {
      _renderTemplateCards();
      _setLoading(true, 'Loading 3D customized shoe…');

      if (typeof THREE === 'undefined' || (typeof global.createVayelleGLTFLoader !== 'function' && typeof THREE.GLTFLoader !== 'function')) {
        _setLoading(false);
        _setError('3D engine unavailable on this page.');
        return;
      }

      var modelConfigId = product.model_config_id || cfgObj.shoeId || 'vayelle-runner';
      var shoeCfg = (typeof vayelleGetConfig === 'function') ? vayelleGetConfig(modelConfigId) : null;
      var modelUrl = product.model_url || (product.cloudinary_model && product.cloudinary_model.secure_url) || product.model_path || (shoeCfg && shoeCfg.modelPath);
      if (!modelUrl) {
        _setLoading(false);
        _setError('No 3D shoe model configured for this product.');
        return;
      }

      var hiddenCanvas = document.createElement('canvas');
      hiddenCanvas.width = 960;
      hiddenCanvas.height = 640;
      var scene = new THREE.Scene();
      scene.add(new THREE.AmbientLight(0xffffff, 0.85));
      var key = new THREE.DirectionalLight(0xffffff, 1.05);
      key.position.set(4, 6, 5);
      scene.add(key);
      var fill = new THREE.DirectionalLight(0xdce6f5, 0.55);
      fill.position.set(-4, 3, -3);
      scene.add(fill);

      var camera = new THREE.PerspectiveCamera(40, 960 / 640, 0.01, 100);
      var renderer = new THREE.WebGLRenderer({ canvas: hiddenCanvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
      renderer.setSize(960, 640);
      renderer.outputEncoding = THREE.sRGBEncoding;
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.08;

      var loader = (typeof global.createVayelleGLTFLoader === 'function')
        ? global.createVayelleGLTFLoader()
        : new THREE.GLTFLoader();
      var readyPromise = (typeof global.whenVayelleDecodersReady === 'function')
        ? global.whenVayelleDecodersReady()
        : Promise.resolve();

      readyPromise.then(function () {
      loader.load(
        modelUrl,
        function (gltf) {
          var group = gltf.scene;
          var box = new THREE.Box3().setFromObject(group);
          var center = box.getCenter(new THREE.Vector3());
          var size = box.getSize(new THREE.Vector3());
          var maxDim = Math.max(size.x, size.y, size.z, 0.001);
          var scale = 1.8 / maxDim;
          group.scale.setScalar(scale);
          group.position.copy(center.multiplyScalar(-scale));
          scene.add(group);

          _applyStandaloneCustomization(group, shoeCfg, stateData);

          var peelCtrl = null;
          if (typeof VayellePeelPaint !== 'undefined' && typeof VayellePeelPaint.Controller === 'function') {
            peelCtrl = new VayellePeelPaint.Controller({ highlightEnabled: false });
            peelCtrl.attachModel(group, cfgObj.shoeId || modelConfigId, modelConfigId);
            if (stateData.peel_off || stateData.paint_art) {
              peelCtrl.setState({
                peel_off: stateData.peel_off || {},
                paint_art: stateData.paint_art || {},
              });
            }
          }

          if (typeof Vayelle3DDecos !== 'undefined' && Array.isArray(stateData.decos) && stateData.decos.length) {
            try {
              var decoCtrl = new Vayelle3DDecos(group, shoeCfg, product);
              if (typeof decoCtrl.hydrateRecords === 'function') {
                decoCtrl.hydrateRecords(stateData.decos);
              }
            } catch (e) { /* non-fatal */ }
          }

          _state.getCaptureContext = function () {
            return {
              renderer: renderer,
              scene: scene,
              camera: camera,
              controls: null,
              shoeRoot: group,
              cfg: shoeCfg,
              modelConfigId: modelConfigId,
              peelPaintController: peelCtrl,
            };
          };

          setTimeout(function () {
            _renderCurrentScene();
          }, 180);
        },
        undefined,
        function () {
          _setLoading(false);
          _setError('Could not load 3D shoe model for On-Foot Preview.');
        }
      );
      });
    });
  }

  // Close modal on Escape key or backdrop click
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && _state.isOpen && !_state.standalone) {
      close();
    }
  });

  document.addEventListener('click', function (e) {
    if (!_state.isOpen || _state.standalone) return;
    var modal = document.getElementById('vyOnFootModal');
    if (modal && e.target === modal) {
      close();
    }
  });

  global.VayelleOnFoot = {
    open: open,
    close: close,
    setGender: setGender,
    selectTemplate: selectTemplate,
    zoom: zoom,
    resetView: resetView,
    resolveGenderContext: resolveGenderContext,
    captureFromThreeScene: captureFromThreeScene,
    renderComposite: renderComposite,
    initStandalonePage: initStandalonePage,
  };
})(window);
