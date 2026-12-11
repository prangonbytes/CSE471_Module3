/**
 * VAYELLE — Phase 1 Photographic 2D On-Foot Preview PoC (VAYELLE Runner Only)
 *
 * Uses real lifestyle photographs + seam-aligned transparent PNG component masks
 * (`upper.png`, `sole.png`, `laces.png`, `side_panel_outer.png`, `toe_cap.png`,
 * `heel_counter.png`) with luminance-preserving shading and specular highlight
 * preservation so light, dark, and saturated colors + Paint Art + Peel-off
 * material textures look naturally worn on the photographed sneaker.
 */
/* global VayellePeelPaint */
(function (global) {
  'use strict';

  var POC_TEMPLATES = {
    men: {
      id: 'mens_urban_street',
      gender: 'men',
      title: 'Urban Street',
      subtitle: 'Concrete outdoor · White low-top',
      baseUrl: '/static/images/on_foot_poc/mens_urban_street/base.jpg',
      masks: {
        upper: '/static/images/on_foot_poc/mens_urban_street/upper.png',
        sole: '/static/images/on_foot_poc/mens_urban_street/sole.png',
        laces: '/static/images/on_foot_poc/mens_urban_street/laces.png',
        side_panel_outer: '/static/images/on_foot_poc/mens_urban_street/side_panel_outer.png',
        toe_cap: '/static/images/on_foot_poc/mens_urban_street/toe_cap.png',
        heel_counter: '/static/images/on_foot_poc/mens_urban_street/heel_counter.png',
      },
      // Perspective quad corners (TL, TR, BR, BL) matching the photographed shoe angle
      panelQuads: {
        side_panel_outer: [[786, 540], [1004, 526], [1010, 712], [782, 720]],
        toe_cap:          [[584, 634], [826, 626], [826, 722], [584, 716]],
        heel_counter:     [[988, 524], [1152, 520], [1152, 706], [988, 712]],
      },
      whitePoint: 0.87,
    },
    women: {
      id: 'womens_editorial_studio',
      gender: 'women',
      title: 'City Walkway',
      subtitle: 'Cuffed denim · White court sneaker',
      baseUrl: '/static/images/on_foot_poc/womens_editorial_studio/base.jpg',
      masks: {
        upper: '/static/images/on_foot_poc/womens_editorial_studio/upper.png',
        sole: '/static/images/on_foot_poc/womens_editorial_studio/sole.png',
        laces: '/static/images/on_foot_poc/womens_editorial_studio/laces.png',
        side_panel_outer: '/static/images/on_foot_poc/womens_editorial_studio/side_panel_outer.png',
        toe_cap: '/static/images/on_foot_poc/womens_editorial_studio/toe_cap.png',
        heel_counter: '/static/images/on_foot_poc/womens_editorial_studio/heel_counter.png',
      },
      panelQuads: {
        side_panel_outer: [[922, 434], [1144, 464], [1150, 582], [924, 544]],
        toe_cap:          [[1124, 432], [1282, 444], [1280, 580], [1124, 578]],
        heel_counter:     [[820, 412], [938, 436], [938, 526], [820, 472]],
      },
      whitePoint: 0.86,
    },
  };

  var _imgCache = {};
  var _state = {
    gender: 'men',
    zoom: 1.0,
    upperColor: '#F5F5F5',
    soleColor: '#F7F7F5',
    lacesColor: '#F8F8F8',
    paintArtPanel: 'toe_cap',
    paintArtId: '',
    peelOffPanel: 'side_panel_outer',
    peelOffId: '',
  };

  function _loadImage(url) {
    if (!url) return Promise.resolve(null);
    if (_imgCache[url] && _imgCache[url].complete && _imgCache[url].naturalWidth > 0) {
      return Promise.resolve(_imgCache[url]);
    }
    return new Promise(function (resolve, reject) {
      var img = new Image();
      img.onload = function () {
        _imgCache[url] = img;
        resolve(img);
      };
      img.onerror = function () {
        reject(new Error('Failed to load asset: ' + url));
      };
      img.src = url;
    });
  }

  function _hexToRgb(hex) {
    var clean = String(hex || '#FFFFFF').replace('#', '').trim();
    if (clean.length === 3) {
      clean = clean[0] + clean[0] + clean[1] + clean[1] + clean[2] + clean[2];
    }
    var n = parseInt(clean, 16);
    if (isNaN(n)) return [255, 255, 255];
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  function _clampByte(v) {
    return v < 0 ? 0 : (v > 255 ? 255 : Math.round(v));
  }

  function _isNeutralWhite(rgb) {
    return rgb[0] > 238 && rgb[1] > 238 && rgb[2] > 238;
  }

  /**
   * Luminance-preserving solid color recolor onto white shoe leather/rubber:
   * - Preserves folds, creases, stitching, and ambient lighting via normalized luminance.
   * - Preserves specular surface sheen on highlights so dark colors (e.g. black/navy)
   *   retain natural material depth instead of looking flat.
   * - Retains subtle ambient scene tint so the shoe sits organically in daylight.
   */
  function _applyLuminanceColorLayer(outData, baseData, maskData, targetRgb, whitePoint) {
    var wp = whitePoint || 0.87;
    var tr = targetRgb[0], tg = targetRgb[1], tb = targetRgb[2];
    var targetLum = (0.2126 * tr + 0.7152 * tg + 0.0722 * tb) / 255;
    // Darker colors get stronger specular highlight recovery so creases stay visible
    var specStrength = 22 + (1 - targetLum) * 44;

    for (var i = 0; i < outData.length; i += 4) {
      var ma = maskData[i + 3];
      if (ma < 3) continue;
      var a = ma / 255;

      var r0 = baseData[i], g0 = baseData[i + 1], b0 = baseData[i + 2];
      var lum = (0.2126 * r0 + 0.7152 * g0 + 0.0722 * b0) / 255;
      var shade = lum / wp;
      if (shade < 0.14) shade = 0.14;
      if (shade > 1.12) shade = 1.12;

      // Specular leather/mesh highlight recovery above highlight threshold
      var specT = Math.max(0, (lum - 0.78) / 0.22);
      var specBoost = specT * specT * specStrength;

      // Preserve ~10% of the photograph's warm/cool ambient color cast
      var neutral = lum * 255;
      var envR = (r0 - neutral) * 0.12;
      var envG = (g0 - neutral) * 0.12;
      var envB = (b0 - neutral) * 0.12;

      var nr = _clampByte(tr * shade + specBoost + envR);
      var ng = _clampByte(tg * shade + specBoost + envG);
      var nb = _clampByte(tb * shade + specBoost + envB);

      outData[i]     = _clampByte(outData[i]     * (1 - a) + nr * a);
      outData[i + 1] = _clampByte(outData[i + 1] * (1 - a) + ng * a);
      outData[i + 2] = _clampByte(outData[i + 2] * (1 - a) + nb * a);
    }
  }

  /**
   * Bilinear quad-subdivision texture warp so Paint Art & Peel-off artwork
   * conforms to the photographed panel's 3/4 perspective angle.
   */
  function _drawWarpedTextureToQuad(ctx, texImg, quad, repeatCount) {
    var rows = 8, cols = 8;
    var tl = quad[0], tr = quad[1], br = quad[2], bl = quad[3];
    var tileCanvas = document.createElement('canvas');
    tileCanvas.width = texImg.naturalWidth || texImg.width || 512;
    tileCanvas.height = texImg.naturalHeight || texImg.height || 512;
    var tctx = tileCanvas.getContext('2d');
    var rep = repeatCount || 1.4;
    if (rep <= 1.05) {
      tctx.drawImage(texImg, 0, 0, tileCanvas.width, tileCanvas.height);
    } else {
      var pat = tctx.createPattern(texImg, 'repeat');
      tctx.save();
      tctx.scale(1 / rep, 1 / rep);
      tctx.fillStyle = pat;
      tctx.fillRect(0, 0, tileCanvas.width * rep, tileCanvas.height * rep);
      tctx.restore();
    }

    var tw = tileCanvas.width;
    var th = tileCanvas.height;

    function bilerp(u, v) {
      var topX = tl[0] + (tr[0] - tl[0]) * u;
      var topY = tl[1] + (tr[1] - tl[1]) * u;
      var botX = bl[0] + (br[0] - bl[0]) * u;
      var botY = bl[1] + (br[1] - bl[1]) * u;
      return [topX + (botX - topX) * v, topY + (botY - topY) * v];
    }

    function drawTri(p0, p1, p2, s0, s1, s2) {
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(p0[0], p0[1]);
      ctx.lineTo(p1[0], p1[1]);
      ctx.lineTo(p2[0], p2[1]);
      ctx.closePath();
      ctx.clip();

      var denom = s0[0] * (s1[1] - s2[1]) - s0[1] * (s1[0] - s2[0]) + (s1[0] * s2[1] - s2[0] * s1[1]);
      if (Math.abs(denom) > 1e-4) {
        var a = (p0[0] * (s1[1] - s2[1]) - s0[1] * (p1[0] - p2[0]) + (p1[0] * s2[1] - p2[0] * s1[1])) / denom;
        var b = (p0[1] * (s1[1] - s2[1]) - s0[1] * (p1[1] - p2[1]) + (p1[1] * s2[1] - p2[1] * s1[1])) / denom;
        var c = (s0[0] * (p1[0] - p2[0]) - p0[0] * (s1[0] - s2[0]) + (s1[0] * p2[0] - s2[0] * p1[0])) / denom;
        var d = (s0[0] * (p1[1] - p2[1]) - p0[1] * (s1[0] - s2[0]) + (s1[0] * p2[1] - s2[0] * p1[1])) / denom;
        var e = (s0[0] * (s1[1] * p2[0] - s2[1] * p1[0]) - s0[1] * (s1[0] * p2[0] - s2[0] * p1[0]) + p0[0] * (s1[0] * s2[1] - s2[0] * s1[1])) / denom;
        var f = (s0[0] * (s1[1] * p2[1] - s2[1] * p1[1]) - s0[1] * (s1[0] * p2[1] - s2[0] * p1[1]) + p0[1] * (s1[0] * s2[1] - s2[0] * s1[1])) / denom;
        ctx.transform(a, b, c, d, e, f);
        ctx.drawImage(tileCanvas, 0, 0);
      }
      ctx.restore();
    }

    for (var r = 0; r < rows; r++) {
      for (var c = 0; c < cols; c++) {
        var u0 = c / cols, u1 = (c + 1) / cols;
        var v0 = r / rows, v1 = (r + 1) / rows;
        var p00 = bilerp(u0, v0), p10 = bilerp(u1, v0), p11 = bilerp(u1, v1), p01 = bilerp(u0, v1);
        var s00 = [u0 * tw, v0 * th], s10 = [u1 * tw, v0 * th], s11 = [u1 * tw, v1 * th], s01 = [u0 * tw, v1 * th];
        drawTri(p00, p10, p11, s00, s10, s11);
        drawTri(p00, p11, p01, s00, s11, s01);
      }
    }
  }

  /**
   * Composite a warped Paint Art or Peel-off texture into a specific shoe panel
   * mask while preserving original leather creases, stitches, and lighting.
   */
  function _applyLuminanceTextureLayer(outData, baseData, maskData, texImg, quad, opts) {
    var W = 1600, H = 1000;
    var texCanvas = document.createElement('canvas');
    texCanvas.width = W;
    texCanvas.height = H;
    var tctx = texCanvas.getContext('2d');
    _drawWarpedTextureToQuad(tctx, texImg, quad, opts.repeat || 1.4);
    var texData = tctx.getImageData(0, 0, W, H).data;

    var wp = opts.whitePoint || 0.87;
    var isPeel = !!opts.isPeelOff;

    for (var i = 0; i < outData.length; i += 4) {
      var ma = maskData[i + 3];
      if (ma < 3) continue;
      var ta = texData[i + 3] / 255;
      var a = (ma / 255) * ta;
      if (a <= 0.01) continue;

      var r0 = baseData[i], g0 = baseData[i + 1], b0 = baseData[i + 2];
      var lum = (0.2126 * r0 + 0.7152 * g0 + 0.0722 * b0) / 255;
      var shade = lum / wp;
      if (shade < 0.18) shade = 0.18;
      if (shade > 1.12) shade = 1.12;

      var tr = texData[i], tg = texData[i + 1], tb = texData[i + 2];
      var tLum = (0.2126 * tr + 0.7152 * tg + 0.0722 * tb) / 255;
      var specT = Math.max(0, (lum - 0.80) / 0.20);
      var specBoost = specT * specT * (isPeel ? 18 : 26 + (1 - tLum) * 24);

      var nr = _clampByte(tr * shade + specBoost);
      var ng = _clampByte(tg * shade + specBoost);
      var nb = _clampByte(tb * shade + specBoost);

      outData[i]     = _clampByte(outData[i]     * (1 - a) + nr * a);
      outData[i + 1] = _clampByte(outData[i + 1] * (1 - a) + ng * a);
      outData[i + 2] = _clampByte(outData[i + 2] * (1 - a) + nb * a);
    }
  }

  function _findDesign(list, id) {
    if (!Array.isArray(list) || !id) return null;
    for (var i = 0; i < list.length; i++) {
      if (list[i].id === id) return list[i];
    }
    return null;
  }

  function _render() {
    var tpl = POC_TEMPLATES[_state.gender] || POC_TEMPLATES.men;
    var canvas = document.getElementById('pocCanvas');
    var loading = document.getElementById('pocLoading');
    if (!canvas) return Promise.resolve();
    if (loading) loading.hidden = false;

    var paintSpec = (typeof VayellePeelPaint !== 'undefined')
      ? _findDesign(VayellePeelPaint.PAINT_ART_DESIGNS, _state.paintArtId)
      : null;
    var peelSpec = (typeof VayellePeelPaint !== 'undefined')
      ? _findDesign(VayellePeelPaint.PEEL_OFF_DESIGNS, _state.peelOffId)
      : null;

    var jobs = [
      _loadImage(tpl.baseUrl),
      _loadImage(tpl.masks.upper),
      _loadImage(tpl.masks.sole),
      _loadImage(tpl.masks.laces),
      paintSpec ? _loadImage(tpl.masks[_state.paintArtPanel]) : Promise.resolve(null),
      paintSpec ? _loadImage(paintSpec.textureUrl) : Promise.resolve(null),
      peelSpec ? _loadImage(tpl.masks[_state.peelOffPanel]) : Promise.resolve(null),
      peelSpec ? _loadImage(peelSpec.textureUrl) : Promise.resolve(null),
    ];

    return Promise.all(jobs).then(function (imgs) {
      var baseImg = imgs[0], upperMask = imgs[1], soleMask = imgs[2], lacesMask = imgs[3];
      var paintMask = imgs[4], paintTex = imgs[5];
      var peelMask = imgs[6], peelTex = imgs[7];

      var W = 1600, H = 1000;
      canvas.width = W;
      canvas.height = H;
      var ctx = canvas.getContext('2d');

      ctx.drawImage(baseImg, 0, 0, W, H);
      var baseFrame = ctx.getImageData(0, 0, W, H);
      var outFrame = ctx.createImageData(W, H);
      outFrame.data.set(baseFrame.data);

      function getMaskPixels(img) {
        var mc = document.createElement('canvas');
        mc.width = W; mc.height = H;
        var mctx = mc.getContext('2d');
        mctx.drawImage(img, 0, 0, W, H);
        return mctx.getImageData(0, 0, W, H).data;
      }

      // Layer 1: Base Component Colors (upper -> sole -> laces)
      var upperRgb = _hexToRgb(_state.upperColor);
      if (!_isNeutralWhite(upperRgb) && upperMask) {
        _applyLuminanceColorLayer(outFrame.data, baseFrame.data, getMaskPixels(upperMask), upperRgb, tpl.whitePoint);
      }

      var soleRgb = _hexToRgb(_state.soleColor);
      if (!_isNeutralWhite(soleRgb) && soleMask) {
        _applyLuminanceColorLayer(outFrame.data, baseFrame.data, getMaskPixels(soleMask), soleRgb, tpl.whitePoint);
      }

      var lacesRgb = _hexToRgb(_state.lacesColor);
      if (!_isNeutralWhite(lacesRgb) && lacesMask) {
        _applyLuminanceColorLayer(outFrame.data, baseFrame.data, getMaskPixels(lacesMask), lacesRgb, tpl.whitePoint);
      }

      // Layer 2: Paint Art (applied ON TOP of upper color so it never gets overwritten)
      if (paintMask && paintTex) {
        var pQuad = tpl.panelQuads[_state.paintArtPanel];
        _applyLuminanceTextureLayer(outFrame.data, baseFrame.data, getMaskPixels(paintMask), paintTex, pQuad, {
          whitePoint: tpl.whitePoint,
          repeat: (paintSpec.repeat && paintSpec.repeat[0]) || 1.2,
          isPeelOff: false,
        });
      }

      // Layer 3: Peel-off Material (applied ON TOP with subtle tactile seam depth)
      if (peelMask && peelTex) {
        var poQuad = tpl.panelQuads[_state.peelOffPanel];
        _applyLuminanceTextureLayer(outFrame.data, baseFrame.data, getMaskPixels(peelMask), peelTex, poQuad, {
          whitePoint: tpl.whitePoint,
          repeat: (peelSpec.repeat && peelSpec.repeat[0]) || 1.5,
          isPeelOff: true,
        });
      }

      ctx.putImageData(outFrame, 0, 0);

      // Subtle tactile edge shadow for Peel-off overlay skin boundary
      if (peelMask && peelTex) {
        var edgeCanvas = document.createElement('canvas');
        edgeCanvas.width = W; edgeCanvas.height = H;
        var ectx = edgeCanvas.getContext('2d');
        ectx.save();
        ectx.shadowColor = 'rgba(0, 0, 0, 0.34)';
        ectx.shadowBlur = 4;
        ectx.shadowOffsetX = 1.5;
        ectx.shadowOffsetY = 2;
        ectx.drawImage(peelMask, 0, 0, W, H);
        ectx.restore();
        ectx.globalCompositeOperation = 'destination-out';
        ectx.drawImage(peelMask, 0, 0, W, H);
        ctx.drawImage(edgeCanvas, 0, 0);
      }

      if (loading) loading.hidden = true;
    });
  }

  function _syncUi() {
    var badge = document.getElementById('pocContextBadge');
    if (badge) {
      badge.textContent = _state.gender === 'women' ? "Women's On-Foot Preview" : "Men's On-Foot Preview";
    }
    document.querySelectorAll('.vy-poc-tpl-card').forEach(function (card) {
      card.classList.toggle('is-selected', card.getAttribute('data-gender') === _state.gender);
    });
    var canvas = document.getElementById('pocCanvas');
    if (canvas) {
      canvas.style.transform = 'scale(' + _state.zoom.toFixed(2) + ')';
    }
    var zoomEl = document.getElementById('pocZoomReadout');
    if (zoomEl) zoomEl.textContent = Math.round(_state.zoom * 100) + '%';
  }

  function setGender(gender) {
    _state.gender = gender === 'women' ? 'women' : 'men';
    _syncUi();
    return _render();
  }

  function zoom(delta) {
    _state.zoom = Math.max(1.0, Math.min(2.2, Number((_state.zoom + delta).toFixed(2))));
    _syncUi();
  }

  function resetView() {
    _state.zoom = 1.0;
    _syncUi();
  }

  function updateField(key, val) {
    _state[key] = val;
    var hexEl = document.getElementById('pocHex_' + key);
    if (hexEl) hexEl.textContent = String(val).toUpperCase();
    return _render();
  }

  function init(initialData) {
    if (initialData) {
      if (initialData.upperColor) _state.upperColor = initialData.upperColor;
      if (initialData.soleColor) _state.soleColor = initialData.soleColor;
      if (initialData.lacesColor) _state.lacesColor = initialData.lacesColor;
      if (initialData.paintArtPanel) _state.paintArtPanel = initialData.paintArtPanel;
      if (initialData.paintArtId !== undefined) _state.paintArtId = initialData.paintArtId;
      if (initialData.peelOffPanel) _state.peelOffPanel = initialData.peelOffPanel;
      if (initialData.peelOffId !== undefined) _state.peelOffId = initialData.peelOffId;
    }

    // Hydrate color & Peel-off/Paint Art controls
    var cUpper = document.getElementById('pocColorUpper');
    var cSole = document.getElementById('pocColorSole');
    var cLaces = document.getElementById('pocColorLaces');
    if (cUpper) cUpper.value = _state.upperColor;
    if (cSole) cSole.value = _state.soleColor;
    if (cLaces) cLaces.value = _state.lacesColor;
    ['upperColor', 'soleColor', 'lacesColor'].forEach(function (k) {
      var h = document.getElementById('pocHex_' + k);
      if (h) h.textContent = _state[k].toUpperCase();
    });

    var paintSel = document.getElementById('pocPaintArtSelect');
    if (paintSel && typeof VayellePeelPaint !== 'undefined') {
      paintSel.innerHTML = '<option value="">None (Base Leather)</option>';
      VayellePeelPaint.PAINT_ART_DESIGNS.forEach(function (d) {
        var opt = document.createElement('option');
        opt.value = d.id;
        opt.textContent = d.name + ' (' + d.style + ')';
        paintSel.appendChild(opt);
      });
      paintSel.value = _state.paintArtId;
    }

    var peelSel = document.getElementById('pocPeelOffSelect');
    if (peelSel && typeof VayellePeelPaint !== 'undefined') {
      peelSel.innerHTML = '<option value="">None (No Peel-off)</option>';
      VayellePeelPaint.PEEL_OFF_DESIGNS.forEach(function (d) {
        var opt = document.createElement('option');
        opt.value = d.id;
        opt.textContent = d.name + ' (' + d.style + ')';
        peelSel.appendChild(opt);
      });
      peelSel.value = _state.peelOffId;
    }

    var paintPanelSel = document.getElementById('pocPaintArtPanel');
    var peelPanelSel = document.getElementById('pocPeelOffPanel');
    if (paintPanelSel) paintPanelSel.value = _state.paintArtPanel;
    if (peelPanelSel) peelPanelSel.value = _state.peelOffPanel;

    _syncUi();
    return _render();
  }

  global.VayelleOnFootPoC = {
    init: init,
    setGender: setGender,
    zoom: zoom,
    resetView: resetView,
    updateField: updateField,
    getState: function () { return Object.assign({}, _state); },
  };
})(window);
