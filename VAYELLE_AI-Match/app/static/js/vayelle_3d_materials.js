/**
 * VAYELLE — Per-Component & Global 3D Material / Surface Texture Engine
 *
 * Applies realistic procedural PBR CanvasTextures (bump + roughness + envMapIntensity)
 * and surface finishes exclusively to targeted shoe components without overwriting
 * other meshes, hardware, stitching, or physical decorations.
 */
/* global THREE */
(function (global) {
  'use strict';

  var MATERIAL_DEFS = {
    leather: {
      slug: 'leather',
      label: 'Full-Grain Leather',
      roughness: 0.40,
      metalness: 0.03,
      bumpScale: 0.011,
      envMapIntensity: 1.05,
      swatch: 'radial-gradient(circle at 30% 30%, #A96B49, #6E3B23 70%, #3E1F11)'
    },
    suede: {
      slug: 'suede',
      label: 'Brushed Suede',
      roughness: 0.93,
      metalness: 0.00,
      bumpScale: 0.015,
      envMapIntensity: 0.72,
      swatch: 'radial-gradient(circle at 30% 30%, #D9B78E, #B08657 72%, #7D5B34)'
    },
    mesh: {
      slug: 'mesh',
      label: 'Engineered Mesh',
      roughness: 0.78,
      metalness: 0.00,
      bumpScale: 0.013,
      envMapIntensity: 0.85,
      swatch: 'radial-gradient(circle at 30% 30%, #94A3B8, #475569 72%, #1E293B)'
    },
    canvas: {
      slug: 'canvas',
      label: 'Woven Canvas',
      roughness: 0.87,
      metalness: 0.00,
      bumpScale: 0.010,
      envMapIntensity: 0.75,
      swatch: 'radial-gradient(circle at 30% 30%, #E7E3D8, #C7BFA9 72%, #8F8773)'
    },
    synthetic: {
      slug: 'synthetic',
      label: 'Technical Synthetic',
      roughness: 0.28,
      metalness: 0.09,
      bumpScale: 0.005,
      envMapIntensity: 1.18,
      swatch: 'radial-gradient(circle at 30% 30%, #CBD5E1, #64748B 72%, #334155)'
    }
  };

  var FINISH_TEXTURES = [
    {
      id: 'natural',
      label: 'Natural Grain',
      desc: 'Balanced atelier finish matching base material',
      roughnessOverride: null,
      metalnessOverride: null,
      envBoost: 1.0,
      texKind: null,
      swatch: 'linear-gradient(135deg, #F5F4F0, #CBD5E1)'
    },
    {
      id: 'matte',
      label: 'Velvet Matte',
      desc: 'Low-glare soft-touch luxury finish',
      roughnessOverride: 0.90,
      metalnessOverride: 0.00,
      envBoost: 0.70,
      texKind: 'suede',
      swatch: 'linear-gradient(135deg, #475569, #1E293B)'
    },
    {
      id: 'satin',
      label: 'Lustrous Satin',
      desc: 'Refined semi-sheen silk-calf finish',
      roughnessOverride: 0.34,
      metalnessOverride: 0.06,
      envBoost: 1.18,
      texKind: null,
      swatch: 'linear-gradient(135deg, #E2E8F0, #94A3B8)'
    },
    {
      id: 'glossy',
      label: 'Patent Gloss',
      desc: 'Mirror-lacquered high-shine finish',
      roughnessOverride: 0.14,
      metalnessOverride: 0.08,
      envBoost: 1.45,
      texKind: 'patent',
      swatch: 'linear-gradient(135deg, #FFFFFF 0%, #334155 48%, #0F172A 100%)'
    },
    {
      id: 'metallic',
      label: 'Brushed Metal',
      desc: 'Anodized metallic foil & hardware sheen',
      roughnessOverride: 0.24,
      metalnessOverride: 0.82,
      envBoost: 1.40,
      texKind: 'brushed_metal',
      swatch: 'linear-gradient(135deg, #E7D28B, #9A7B2C)'
    },
    {
      id: 'carbon_weave',
      label: 'Carbon Weave',
      desc: 'Sculpted technical twill micro-weave bump',
      roughnessOverride: 0.36,
      metalnessOverride: 0.22,
      envBoost: 1.25,
      texKind: 'carbon_weave',
      swatch: 'repeating-linear-gradient(45deg, #1E293B 0 4px, #334155 4px 8px)'
    },
    {
      id: 'pebbled_grain',
      label: 'Pebbled Grain',
      desc: 'Deep tumbled calfskin pebble texture',
      roughnessOverride: 0.50,
      metalnessOverride: 0.02,
      envBoost: 1.05,
      texKind: 'pebbled_grain',
      swatch: 'radial-gradient(circle, #7C5841 30%, #4E3323 100%)'
    }
  ];

  function Vayelle3DMaterials() {
    this._textures = {};
    this._maxAniso = 4;
    this._partOverrides = {}; // { compKey: { material: slug, texture: finishId } }
  }

  Vayelle3DMaterials.prototype.init = function (renderer) {
    if (renderer && renderer.capabilities && typeof renderer.capabilities.getMaxAnisotropy === 'function') {
      this._maxAniso = Math.min(4, renderer.capabilities.getMaxAnisotropy() || 4);
    }
    return this;
  };

  Vayelle3DMaterials.prototype.getMaterialDefs = function () {
    return MATERIAL_DEFS;
  };

  Vayelle3DMaterials.prototype.getFinishTextures = function () {
    return FINISH_TEXTURES.slice();
  };

  Vayelle3DMaterials.prototype.getPartOverrides = function () {
    var out = {};
    var self = this;
    Object.keys(this._partOverrides).forEach(function (k) {
      out[k] = Object.assign({}, self._partOverrides[k]);
    });
    return out;
  };

  Vayelle3DMaterials.prototype.setPartOverrides = function (map) {
    this._partOverrides = {};
    if (!map || typeof map !== 'object') return;
    var self = this;
    Object.keys(map).forEach(function (k) {
      if (map[k] && typeof map[k] === 'object') {
        self._partOverrides[k] = {
          material: map[k].material || 'mesh',
          texture: map[k].texture || 'natural'
        };
      }
    });
  };

  Vayelle3DMaterials.prototype.getSurfaceTexture = function (kind) {
    if (this._textures[kind]) return this._textures[kind];
    if (typeof document === 'undefined' || typeof THREE === 'undefined') return null;
    var size = 256;
    var c = document.createElement('canvas');
    c.width = c.height = size;
    var ctx = c.getContext('2d');
    ctx.fillStyle = '#808080';
    ctx.fillRect(0, 0, size, size);

    var seed = ({
      leather: 17, suede: 31, mesh: 47, canvas: 61, synthetic: 79,
      carbon_weave: 97, pebbled_grain: 113, brushed_metal: 131, patent: 151
    }[kind] || 101);
    var rand = function () {
      seed = (seed * 9301 + 49297) % 233280;
      return seed / 233280;
    };

    if (kind === 'mesh') {
      ctx.strokeStyle = 'rgba(28,28,28,0.52)';
      ctx.lineWidth = 1.6;
      for (var x = -size; x < size * 2; x += 10) {
        ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x + size, size); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(x, size); ctx.lineTo(x + size, 0); ctx.stroke();
      }
    } else if (kind === 'canvas') {
      for (var p = 0; p < size; p += 5) {
        ctx.strokeStyle = p % 10 ? 'rgba(30,30,30,0.28)' : 'rgba(245,245,245,0.30)';
        ctx.lineWidth = 1.1;
        ctx.beginPath(); ctx.moveTo(p, 0); ctx.lineTo(p, size); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(0, p); ctx.lineTo(size, p); ctx.stroke();
      }
    } else if (kind === 'leather') {
      for (var i = 0; i < 2400; i++) {
        var r = rand() * 1.3 + 0.35;
        ctx.fillStyle = rand() > 0.5 ? 'rgba(32,32,32,0.26)' : 'rgba(245,245,245,0.24)';
        ctx.beginPath();
        ctx.ellipse(rand() * size, rand() * size, r * 1.8, r, rand() * Math.PI, 0, Math.PI * 2);
        ctx.fill();
      }
    } else if (kind === 'pebbled_grain') {
      for (var gy = 0; gy < size; gy += 8) {
        for (var gx = 0; gx < size; gx += 8) {
          var ox = gx + (rand() - 0.5) * 3.5;
          var oy = gy + (rand() - 0.5) * 3.5;
          var pr = 2.4 + rand() * 1.5;
          ctx.fillStyle = 'rgba(235,235,235,0.36)';
          ctx.beginPath(); ctx.arc(ox, oy, pr, 0, Math.PI * 2); ctx.fill();
          ctx.strokeStyle = 'rgba(20,20,20,0.38)';
          ctx.lineWidth = 1.0;
          ctx.stroke();
        }
      }
    } else if (kind === 'carbon_weave') {
      for (var cy = 0; cy < size; cy += 12) {
        for (var cx = 0; cx < size; cx += 12) {
          var diag = ((cx + cy) / 12) % 2 === 0;
          ctx.fillStyle = diag ? 'rgba(230,230,230,0.34)' : 'rgba(25,25,25,0.38)';
          ctx.fillRect(cx, cy, 11, 5);
          ctx.fillStyle = diag ? 'rgba(25,25,25,0.38)' : 'rgba(230,230,230,0.34)';
          ctx.fillRect(cx, cy + 6, 11, 5);
        }
      }
    } else if (kind === 'brushed_metal') {
      for (var by = 0; by < size; by += 2) {
        ctx.strokeStyle = rand() > 0.5 ? 'rgba(240,240,240,0.26)' : 'rgba(28,28,28,0.22)';
        ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(0, by); ctx.lineTo(size, by); ctx.stroke();
      }
    } else if (kind === 'suede') {
      for (var si = 0; si < 4200; si++) {
        var sr = rand() * 1.2 + 0.3;
        ctx.fillStyle = rand() > 0.52 ? 'rgba(24,24,24,0.32)' : 'rgba(245,245,245,0.24)';
        ctx.beginPath(); ctx.arc(rand() * size, rand() * size, sr, 0, Math.PI * 2); ctx.fill();
      }
    } else {
      ctx.fillStyle = 'rgba(135,135,135,0.12)';
      ctx.fillRect(0, 0, size, size);
    }

    var tex = new THREE.CanvasTexture(c);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(kind === 'carbon_weave' || kind === 'pebbled_grain' ? 3.2 : 2.2, 2.2);
    tex.anisotropy = this._maxAniso;
    tex.needsUpdate = true;
    this._textures[kind] = tex;
    return tex;
  };

  Vayelle3DMaterials.prototype._applyToMaterialList = function (mats, matSlug, textureId) {
    var matDef = MATERIAL_DEFS[matSlug] || MATERIAL_DEFS.mesh;
    var texDef = FINISH_TEXTURES.find(function (t) { return t.id === textureId; }) || FINISH_TEXTURES[0];
    var bumpKind = texDef.texKind || matDef.slug;
    var tex = this.getSurfaceTexture(bumpKind);

    var roughness = (texDef.roughnessOverride !== null && texDef.roughnessOverride !== undefined)
      ? texDef.roughnessOverride : matDef.roughness;
    var metalness = (texDef.metalnessOverride !== null && texDef.metalnessOverride !== undefined)
      ? texDef.metalnessOverride : matDef.metalness;
    var bumpScale = texDef.id === 'glossy'
      ? 0.0025
      : (texDef.id === 'carbon_weave' || texDef.id === 'pebbled_grain' ? 0.017 : matDef.bumpScale);
    var envInt = (matDef.envMapIntensity || 1.0) * (texDef.envBoost || 1.0);

    (mats || []).forEach(function (m) {
      if (!m) return;
      if (typeof m.roughness === 'number') m.roughness = roughness;
      if (typeof m.metalness === 'number') m.metalness = metalness;
      if (tex) {
        m.bumpMap = tex;
        m.bumpScale = bumpScale;
      }
      if (typeof m.envMapIntensity === 'number') m.envMapIntensity = envInt;
      m.needsUpdate = true;
    });
  };

  Vayelle3DMaterials.prototype.applyToComponent = function (compKey, matLookup, opts, assembly) {
    if (!compKey || !matLookup || !matLookup[compKey]) return false;
    opts = opts || {};
    var prev = this._partOverrides[compKey] || {};
    var matSlug = MATERIAL_DEFS[opts.material] ? opts.material : (prev.material || 'mesh');
    var texId = opts.texture || prev.texture || 'natural';

    this._partOverrides[compKey] = { material: matSlug, texture: texId };
    this._applyToMaterialList(matLookup[compKey], matSlug, texId);

    // Keep highlighted temporary mesh clone in sync if selected in VayelleAssembly
    if (assembly && typeof assembly.getSelectedPart === 'function') {
      var sel = assembly.getSelectedPart();
      if (sel && sel.componentKey === compKey && sel.mesh) {
        var ms = Array.isArray(sel.mesh.material) ? sel.mesh.material : [sel.mesh.material];
        this._applyToMaterialList(ms, matSlug, texId);
      }
    }
    return true;
  };

  Vayelle3DMaterials.prototype.applyGlobalMaterial = function (matSlug, matLookup, assembly, forceAllEligible) {
    if (!matLookup) return;
    var chosen = MATERIAL_DEFS[matSlug] ? matSlug : 'mesh';
    var self = this;

    Object.keys(matLookup).forEach(function (key) {
      var isSole = key.toLowerCase() === 'sole';
      var isHardware = /(rings|hook|hardware|eyelet)/i.test(key);
      var isStitch = /stitch/i.test(key);
      var mats = matLookup[key] || [];
      if (isSole) {
        mats.forEach(function (m) {
          if (!m) return;
          if (typeof m.roughness === 'number') m.roughness = 0.78;
          if (typeof m.metalness === 'number') m.metalness = 0.02;
          m.needsUpdate = true;
        });
        return;
      }
      if (isHardware) {
        mats.forEach(function (m) {
          if (!m) return;
          if (typeof m.roughness === 'number') m.roughness = 0.24;
          if (typeof m.metalness === 'number') m.metalness = 0.82;
          m.needsUpdate = true;
        });
        return;
      }
      if (isStitch) {
        mats.forEach(function (m) {
          if (!m) return;
          if (typeof m.roughness === 'number') m.roughness = 0.90;
          if (typeof m.metalness === 'number') m.metalness = 0.02;
          m.needsUpdate = true;
        });
        return;
      }

      var override = self._partOverrides[key];
      if (!forceAllEligible && override && override.texture && override.texture !== 'natural') {
        self._applyToMaterialList(mats, override.material || chosen, override.texture);
      } else {
        var textureEligible = !/(lace|insole|inside|lining|tag|patch)/i.test(key);
        if (textureEligible) {
          var texId = override ? (override.texture || 'natural') : 'natural';
          self._applyToMaterialList(mats, chosen, texId);
        } else {
          mats.forEach(function (m) {
            if (!m) return;
            if (typeof m.roughness === 'number') m.roughness = MATERIAL_DEFS[chosen].roughness;
            if (typeof m.metalness === 'number') m.metalness = MATERIAL_DEFS[chosen].metalness;
            m.needsUpdate = true;
          });
        }
      }
    });

    if (assembly && typeof assembly.getSelectedPart === 'function') {
      var sel = assembly.getSelectedPart();
      if (sel && sel.componentKey && matLookup[sel.componentKey] && sel.mesh) {
        var srcMat = matLookup[sel.componentKey][0];
        var ms = Array.isArray(sel.mesh.material) ? sel.mesh.material : [sel.mesh.material];
        ms.forEach(function (m) {
          if (!m || !srcMat) return;
          if (typeof srcMat.roughness === 'number') m.roughness = srcMat.roughness;
          if (typeof srcMat.metalness === 'number') m.metalness = srcMat.metalness;
          m.bumpMap = srcMat.bumpMap || null;
          m.bumpScale = srcMat.bumpScale || 0.01;
          m.needsUpdate = true;
        });
      }
    }
  };

  global.Vayelle3DMaterials = new Vayelle3DMaterials();
})(window);
