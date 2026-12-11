/**
 * VAYELLE — Gemini AI-Powered On-Foot Preview Controller
 * Captures the user's current customized shoe from the active Three.js scene
 * (without modifying saved state or designState) and calls POST /api/ai-preview/on-foot.
 */
/* global THREE */
(function (global) {
  'use strict';

  var _renderTarget = null;
  var MAX_RETRIES = 3;
  var _warnedUncalibrated = {};
  var _state = {
    isOpen: false,
    inFlight: false,
    quotaExhausted: false,
    retryCount: 0,
    product: null,
    presentation: 'men',
    allowGenderSwitch: true,
    variation: 'urban_street',
    referenceDataUrl: '',
    customizationSummary: {},
    getCaptureContext: null,
    lastFocusedEl: null,
  };

  var ORIENTATION_MAP = {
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
    var v = String(raw || '').trim().toLowerCase();
    if (v === 'women' || v === 'woman' || v === 'female' || v === 'f' || v === 'womens' || v === "women's") return 'women';
    if (v === 'men' || v === 'man' || v === 'male' || v === 'm' || v === 'mens' || v === "men's") return 'men';
    return 'unisex';
  }

  function resolvePresentation(product) {
    var doc = product && typeof product === 'object' ? product : {};
    var shoeName = doc.shoe_name || doc.name || 'VAYELLE Shoe';
    var cat = doc.category_slug || doc.category || 'Sneakers';
    var isHeel = /heel|stiletto|pump|sandal/i.test(String(cat)) || /\bheels?\b/i.test(shoeName);
    var g = _normalizeGender(doc.gender || doc.audience_category);
    if (g === 'women' || isHeel) {
      return { presentation: 'women', allowSwitch: false };
    }
    if (g === 'men') {
      return { presentation: 'men', allowSwitch: false };
    }
    return { presentation: 'men', allowSwitch: true };
  }

  function _isAncestorOf(candidate, target) {
    var cur = target;
    while (cur) {
      if (cur === candidate) return true;
      cur = cur.parent;
    }
    return false;
  }

  function getOrientationInfo(modelConfigId, cfg) {
    var key = String(modelConfigId || (cfg && (cfg.id || cfg.modelConfigId)) || '').trim().toLowerCase();
    if (key && ORIENTATION_MAP[key]) {
      return { key: key, status: 'calibrated', source: 'orientation_map', orient: ORIENTATION_MAP[key] };
    }
    if (cfg && (cfg.soleAxis || cfg.heelDirection !== undefined || cfg.heelDirectionX !== undefined)) {
      if (cfg.soleAxis === 'z') {
        var hz = Number(cfg.heelDirection !== undefined ? cfg.heelDirection : 1) >= 0 ? 1 : -1;
        return { key: key || 'unknown', status: 'metadata', source: 'shoe_config', orient: { axis: 'z', toeSign: -hz, sideSign: -hz } };
      }
      var rawDir = cfg.heelDirection !== undefined ? cfg.heelDirection : (cfg.heelDirectionX !== undefined ? cfg.heelDirectionX : 1);
      var hx = Number(rawDir) >= 0 ? 1 : -1;
      return { key: key || 'unknown', status: 'metadata', source: 'shoe_config', orient: { axis: 'x', toeSign: -hx, sideSign: -hx } };
    }
    return { key: key || 'unknown', status: 'needs_manual_calibration', source: 'bounding_box_fallback', orient: null };
  }

  function _computeRefCameraDir(shoeRoot, cfg, modelConfigId) {
    var info = getOrientationInfo(modelConfigId, cfg);
    var orient = info.orient;
    if (!orient) {
      var detectedAxis = 'x';
      if (shoeRoot && typeof THREE !== 'undefined' && THREE.Box3) {
        var bSize = new THREE.Box3().setFromObject(shoeRoot).getSize(new THREE.Vector3());
        if (bSize.z > bSize.x * 1.05) detectedAxis = 'z';
      }
      orient = { axis: detectedAxis, toeSign: -1, sideSign: -1 };
      if (typeof console !== 'undefined' && console.warn && !_warnedUncalibrated[info.key]) {
        _warnedUncalibrated[info.key] = true;
        console.warn('[VayelleAiPreview] Model "' + info.key + '" lacks orientation metadata and requires manual calibration; using Box3 fallback axis=' + detectedAxis + '.');
      }
    }
    var yaw = THREE.MathUtils.degToRad(24);
    var elev = THREE.MathUtils.degToRad(16);
    var toeVec = orient.axis === 'z' ? new THREE.Vector3(0, 0, orient.toeSign) : new THREE.Vector3(orient.toeSign, 0, 0);
    var sideVec = orient.axis === 'z' ? new THREE.Vector3(orient.sideSign, 0, 0) : new THREE.Vector3(0, 0, orient.sideSign);
    var horiz = sideVec.multiplyScalar(Math.cos(yaw)).add(toeVec.multiplyScalar(Math.sin(yaw))).normalize();
    return new THREE.Vector3(horiz.x * Math.cos(elev), Math.sin(elev), horiz.z * Math.cos(elev)).normalize();
  }

  /**
   * Capture a crisp 480x360 (< 512x512 required by FLUX.2-klein-4b) PNG of the customized shoe
   * preserving full 4:3 shoe aspect ratio without cropping toe, heel, or sole, and without mutating state.
   */
  function captureShoeReferencePNG(opts) {
    if (!opts || !opts.renderer || !opts.scene || !opts.camera || !opts.shoeRoot) {
      throw new Error('Shoe 3D preview is still loading. Please wait a moment and try again.');
    }
    var renderer = opts.renderer;
    var scene = opts.scene;
    var camera = opts.camera;
    var controls = opts.controls || null;
    var shoeRoot = opts.shoeRoot;
    var peelCtrl = opts.peelPaintController || null;

    var W = 480, H = 360;
    if (!_renderTarget || _renderTarget.width !== W || _renderTarget.height !== H) {
      if (_renderTarget) _renderTarget.dispose();
      _renderTarget = new THREE.WebGLRenderTarget(W, H, {
        format: THREE.RGBAFormat,
        type: THREE.UnsignedByteType,
        depthBuffer: true,
        minFilter: THREE.LinearFilter,
        magFilter: THREE.LinearFilter,
      });
      if (_renderTarget.texture) _renderTarget.texture.encoding = THREE.sRGBEncoding;
    }

    var savedBg = scene.background;
    var savedFog = scene.fog;
    var savedClear = new THREE.Color();
    renderer.getClearColor(savedClear);
    var savedAlpha = renderer.getClearAlpha();
    var savedPos = camera.position.clone();
    var savedUp = camera.up.clone();
    var savedAspect = camera.aspect;
    var savedTarget = controls ? controls.target.clone() : new THREE.Vector3();
    var savedCtrlEnabled = controls ? controls.enabled : false;
    var savedHighlight = (peelCtrl && peelCtrl._opts) ? peelCtrl._opts.highlightEnabled : null;
    var hidden = [];

    try {
      if (controls) controls.enabled = false;
      if (peelCtrl && peelCtrl._opts) {
        peelCtrl._opts.highlightEnabled = false;
        if (typeof peelCtrl._refreshHighlights === 'function') peelCtrl._refreshHighlights();
      }
      scene.children.forEach(function (child) {
        if (!child || child.isLight || child === shoeRoot || _isAncestorOf(child, shoeRoot)) return;
        hidden.push({ obj: child, visible: child.visible });
        child.visible = false;
      });
      if (opts.shadowCatcher) {
        hidden.push({ obj: opts.shadowCatcher, visible: opts.shadowCatcher.visible });
        opts.shadowCatcher.visible = false;
      }

      scene.background = null;
      scene.fog = null;
      renderer.setClearColor(0x000000, 0);

      shoeRoot.updateMatrixWorld(true);
      var box = new THREE.Box3().setFromObject(shoeRoot);
      var center = box.getCenter(new THREE.Vector3());
      var size = box.getSize(new THREE.Vector3());
      var dist = Math.max(size.x, size.y, size.z, 0.1) * 2.25;
      var dir = _computeRefCameraDir(shoeRoot, opts.cfg, opts.modelConfigId);

      camera.up.set(0, 1, 0);
      camera.position.copy(center).add(dir.multiplyScalar(dist));
      camera.lookAt(center);
      camera.aspect = W / H;
      camera.updateProjectionMatrix();

      renderer.setRenderTarget(_renderTarget);
      renderer.clear(true, true, true);
      renderer.render(scene, camera);

      var pixels = new Uint8Array(W * H * 4);
      renderer.readRenderTargetPixels(_renderTarget, 0, 0, W, H, pixels);

      var shot = document.createElement('canvas');
      shot.width = W;
      shot.height = H;
      var ctx = shot.getContext('2d');
      var imgData = ctx.createImageData(W, H);
      var rowBytes = W * 4;
      for (var y = 0; y < H; y++) {
        imgData.data.set(pixels.subarray((H - 1 - y) * rowBytes, (H - y) * rowBytes), y * rowBytes);
      }
      ctx.putImageData(imgData, 0, 0);

      // Composite onto clean soft light studio surface so Gemini sees edges & white shoes clearly
      var out = document.createElement('canvas');
      out.width = W;
      out.height = H;
      var octx = out.getContext('2d');
      octx.fillStyle = '#f2f1ed';
      octx.fillRect(0, 0, W, H);
      octx.drawImage(shot, 0, 0);
      return out.toDataURL('image/png');
    } finally {
      renderer.setRenderTarget(null);
      scene.background = savedBg;
      scene.fog = savedFog;
      renderer.setClearColor(savedClear, savedAlpha);
      hidden.forEach(function (h) { if (h.obj) h.obj.visible = h.visible; });
      if (peelCtrl && peelCtrl._opts && savedHighlight !== null) {
        peelCtrl._opts.highlightEnabled = savedHighlight;
        if (typeof peelCtrl._refreshHighlights === 'function') peelCtrl._refreshHighlights();
      }
      camera.position.copy(savedPos);
      camera.up.copy(savedUp);
      camera.aspect = savedAspect;
      camera.lookAt(savedTarget);
      camera.updateProjectionMatrix();
      if (controls) {
        controls.target.copy(savedTarget);
        controls.enabled = savedCtrlEnabled;
        controls.update();
      }
      renderer.render(scene, camera);
    }
  }

  function _els() {
    return {
      modal: document.getElementById('vyAiPreviewModal'),
      shoeName: document.getElementById('aiPreviewShoeName'),
      catBadge: document.getElementById('aiPreviewCategoryBadge'),
      ctxBadge: document.getElementById('aiPreviewContextBadge'),
      resultImg: document.getElementById('aiPreviewResultImg'),
      loading: document.getElementById('aiPreviewLoading'),
      loadingText: document.getElementById('aiPreviewLoadingText'),
      errorState: document.getElementById('aiPreviewErrorState'),
      errorTitle: document.getElementById('aiPreviewErrorTitle'),
      errorMsg: document.getElementById('aiPreviewErrorMsg'),
      genderBox: document.getElementById('aiPreviewGenderBox'),
      genderSwitch: document.getElementById('aiPreviewGenderSwitch'),
      varList: document.getElementById('aiPreviewVariationList'),
      varBtn: document.getElementById('aiPreviewVariationBtn'),
      retryBtn: document.getElementById('aiPreviewRetryBtn'),
      refImg: document.getElementById('aiPreviewRefImg'),
      downloadBtn: document.getElementById('aiPreviewDownloadBtn'),
      statusNote: document.getElementById('aiPreviewStatusNote'),
    };
  }

  function _syncChrome() {
    var els = _els();
    var p = _state.product || {};
    if (els.shoeName) els.shoeName.textContent = p.shoe_name || p.name || 'VAYELLE Shoe';
    if (els.catBadge) els.catBadge.textContent = p.category || 'Sneakers';
    if (els.ctxBadge) {
      els.ctxBadge.textContent = _state.presentation === 'women' ? "Women's Lifestyle" : "Men's Lifestyle";
    }
    if (els.genderBox) els.genderBox.hidden = !_state.allowGenderSwitch;
    if (els.genderSwitch) {
      els.genderSwitch.querySelectorAll('.vy-ai-gender-btn').forEach(function (b) {
        b.classList.toggle('is-active', b.getAttribute('data-presentation') === _state.presentation);
      });
    }
    if (els.varList) {
      els.varList.querySelectorAll('.vy-ai-var-btn').forEach(function (b) {
        b.classList.toggle('is-selected', b.getAttribute('data-variation') === _state.variation);
      });
    }
    if (els.refImg && _state.referenceDataUrl) {
      els.refImg.src = _state.referenceDataUrl;
    }
  }

  function _setBusy(busy, message) {
    var els = _els();
    _state.inFlight = busy;
    if (els.loading) els.loading.hidden = !busy;
    if (busy && els.loadingText && message) els.loadingText.textContent = message;
    if (els.varBtn) els.varBtn.disabled = busy || _state.quotaExhausted;
    if (els.retryBtn) els.retryBtn.disabled = busy || _state.quotaExhausted || _state.retryCount >= MAX_RETRIES;
  }

  function _showError(title, msg) {
    var els = _els();
    if (els.resultImg) els.resultImg.hidden = true;
    if (els.downloadBtn) els.downloadBtn.hidden = true;
    if (els.errorState) els.errorState.hidden = false;
    if (els.errorTitle) els.errorTitle.textContent = title || 'AI Preview Unavailable';
    if (els.errorMsg) els.errorMsg.textContent = msg || 'Unable to generate your AI On-Foot Preview.';
  }

  function _showResult(dataUrl, cached) {
    var els = _els();
    if (els.errorState) els.errorState.hidden = true;
    if (els.resultImg) {
      els.resultImg.src = dataUrl;
      els.resultImg.hidden = false;
    }
    if (els.downloadBtn) {
      els.downloadBtn.href = dataUrl;
      els.downloadBtn.hidden = false;
    }
    if (els.statusNote) {
      els.statusNote.textContent = cached
        ? 'Loaded cached AI Preview for your current design.'
        : 'Generated from your current customized design.';
    }
  }

  function _requestGeneration(forceRefresh) {
    if (_state.inFlight) return Promise.resolve();
    if (_state.quotaExhausted) {
      _setBusy(false);
      _showError(
        'Free Daily Quota Reached',
        "Today's Cloudflare Workers AI free daily quota (10,000 Neurons) has been exhausted. It resets at 00:00 UTC."
      );
      return Promise.resolve();
    }
    var els = _els();
    if (els.errorState) els.errorState.hidden = true;
    _setBusy(true, 'Creating your AI On-Foot Preview...');

    var p = _state.product || {};
    return fetch('/api/ai-preview/on-foot', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        image_data_url: _state.referenceDataUrl,
        shoe_id: p._id || '',
        shoe_name: p.shoe_name || p.name || 'VAYELLE Shoe',
        category: p.category || 'Sneakers',
        gender: p.gender || '',
        presentation: _state.presentation,
        variation: _state.variation,
        customization_summary: _state.customizationSummary || {},
        force_refresh: !!forceRefresh,
      }),
    })
      .then(function (res) {
        return res.json().then(function (body) { return { status: res.status, body: body }; });
      })
      .then(function (resp) {
        if (resp.status === 429 || (resp.body && (resp.body.quota_exhausted || resp.body.error_code === 'QUOTA_EXHAUSTED'))) {
          _state.quotaExhausted = true;
          _setBusy(false);
          _showError(
            'Free Daily Quota Reached',
            (resp.body && resp.body.message) || "Today's free daily quota (10,000 Neurons) has been exhausted. It resets at 00:00 UTC."
          );
          return;
        }
        _setBusy(false);
        if (resp.body && resp.body.success && resp.body.image_data_url) {
          _state.retryCount = 0;
          _showResult(resp.body.image_data_url, !!resp.body.cached);
        } else {
          var errMsg = (resp.body && resp.body.message) || 'Could not generate AI Preview. Please try again.';
          _showError('AI Preview Unavailable', errMsg);
        }
      })
      .catch(function () {
        _setBusy(false);
        _showError('Connection Error', 'Network error while generating your AI On-Foot Preview. Please retry.');
      });
  }

  function open(options) {
    var opts = options || {};
    var els = _els();
    if (!els.modal) return Promise.resolve();
    if (_state.inFlight) return Promise.resolve();

    _state.lastFocusedEl = document.activeElement;
    _state.isOpen = true;
    _state.retryCount = 0;
    _state.product = opts.product || {};
    var resolved = resolvePresentation(_state.product);
    _state.presentation = resolved.presentation;
    _state.allowGenderSwitch = resolved.allowSwitch;
    _state.variation = 'urban_street';
    _state.customizationSummary = opts.customizationSummary || {};
    _state.getCaptureContext = opts.getCaptureContext || null;

    els.modal.hidden = false;
    els.modal.classList.add('is-open');
    document.body.style.overflow = 'hidden';

    try {
      var capCtx = typeof _state.getCaptureContext === 'function' ? _state.getCaptureContext() : null;
      if (opts.referenceDataUrl) {
        _state.referenceDataUrl = opts.referenceDataUrl;
      } else if (capCtx && capCtx.referenceDataUrl) {
        _state.referenceDataUrl = capCtx.referenceDataUrl;
      } else {
        _state.referenceDataUrl = captureShoeReferencePNG(capCtx);
      }
    } catch (err) {
      _syncChrome();
      _setBusy(false);
      _showError('Shoe Preview Not Ready', (err && err.message) || 'Please wait for the shoe model to finish loading.');
      return Promise.resolve();
    }

    _syncChrome();
    return _requestGeneration(false);
  }

  function close() {
    var els = _els();
    if (!els.modal) return;
    _state.isOpen = false;
    els.modal.classList.remove('is-open');
    els.modal.hidden = true;
    document.body.style.overflow = '';
    if (_state.lastFocusedEl && typeof _state.lastFocusedEl.focus === 'function') {
      try { _state.lastFocusedEl.focus(); } catch (e) { /* ignore */ }
    }
  }

  function setPresentation(pres) {
    if (_state.inFlight || !_state.allowGenderSwitch) return;
    var clean = pres === 'women' ? 'women' : 'men';
    if (_state.presentation === clean) return;
    _state.presentation = clean;
    _syncChrome();
    _requestGeneration(false);
  }

  function setVariation(variation) {
    if (_state.inFlight) return;
    if (!_state.variation || _state.variation === variation) return;
    _state.variation = variation;
    _syncChrome();
    _requestGeneration(false);
  }

  function regenerateVariation() {
    if (_state.inFlight || _state.quotaExhausted) return;
    var order = ['urban_street', 'editorial_studio', 'warm_minimal'];
    var idx = order.indexOf(_state.variation);
    _state.variation = order[(idx + 1) % order.length];
    _syncChrome();
    _requestGeneration(true);
  }

  function retry() {
    if (_state.inFlight || _state.quotaExhausted) return;
    if (_state.retryCount >= MAX_RETRIES) {
      _setBusy(false);
      _showError(
        'Retry Limit Reached',
        'Maximum retry limit reached for this preview session. Return to Customization to adjust your design.'
      );
      return;
    }
    _state.retryCount += 1;
    _requestGeneration(true);
  }

  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && _state.isOpen) close();
  });

  document.addEventListener('click', function (e) {
    if (!_state.isOpen) return;
    var modal = document.getElementById('vyAiPreviewModal');
    if (modal && e.target === modal) close();
  });

  global.VayelleAiPreview = {
    open: open,
    close: close,
    retry: retry,
    setPresentation: setPresentation,
    setVariation: setVariation,
    regenerateVariation: regenerateVariation,
    resolvePresentation: resolvePresentation,
    getOrientationInfo: getOrientationInfo,
    captureShoeReferencePNG: captureShoeReferencePNG,
    getState: function () { return Object.assign({}, _state); },
  };
})(window);
