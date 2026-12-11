/**
 * VAYELLE — Shared Customizer State Singleton
 * Single source of truth for product ID, component colors, material, sole, and
 * decorations. Used by both 2D (Fabric.js) and 3D (Three.js) views.
 *
 * Usage:
 *   VayelleState.setColor('Main_Body', '#ff0000');
 *   VayelleState.getColor('Sole');          // → '#1A1A1A'
 *   VayelleState.serialize();               // → JSON string
 *   VayelleState.deserialize(json);
 *   VayelleState.on('colorChange', fn);     // fn(componentKey, hex)
 *   VayelleState.on('reset', fn);
 */
var VayelleState = (function () {
  'use strict';

  var _productId     = null;    // e.g. 'vayelle-runner'
  var _componentColors = {};    // { 'Main_Body': '#E55B3C', ... }
  var _material      = 'mesh';
  var _sole          = 'flat';
  var _decos         = [];
  var _peelOff       = {};      // { panelId: designId }
  var _paintArt      = {};      // { panelId: designId }
  var _listeners     = {};      // { eventName: [fn, ...] }

  function _emit(event) {
    var args = Array.prototype.slice.call(arguments, 1);
    if (_listeners[event]) {
      _listeners[event].forEach(function (fn) {
        try { fn.apply(null, args); } catch (e) { /* silent */ }
      });
    }
  }

  var api = {

    // ── Product ID ───────────────────────────────────────
    getProductId: function () { return _productId; },
    setProductId: function (id) {
      _productId = id;
      _emit('productChange', id);
    },

    // ── Component Colors ─────────────────────────────────
    getColor: function (key) { return _componentColors[key] || null; },
    getAllColors: function () { return Object.assign({}, _componentColors); },

    setColor: function (key, hex) {
      if (!key || !hex) return;
      hex = hex.charAt(0) === '#' ? hex : '#' + hex;
      _componentColors[key] = hex;
      _emit('colorChange', key, hex);
    },

    setColorsFromLegacy: function (cfg, legacyColors) {
      /* legacyColors = { upper, sole, laces, toe, heel, stripe } */
      if (!cfg || !legacyColors) return;
      Object.keys(legacyColors).forEach(function (lk) {
        var ck = vayelleMapLegacyKey(cfg, lk);
        if (ck && legacyColors[lk]) {
          api.setColor(ck, legacyColors[lk]);
        }
      });
    },

    // ── Material / Sole ──────────────────────────────────
    getMaterial: function () { return _material; },
    setMaterial: function (m) { _material = m; _emit('materialChange', m); },
    getSole:     function () { return _sole; },
    setSole:     function (s) { _sole = s; _emit('soleChange', s); },

    // ── Decorations ──────────────────────────────────────
    getDecos: function () { return _decos.slice(); },
    setDecos: function (d) {
      _decos = Array.isArray(d) ? d.slice() : [];
      _emit('decosChange', _decos.slice());
    },

    // ── Peel-off & Paint Art ─────────────────────────────
    getPeelOff: function () { return Object.assign({}, _peelOff); },
    setPeelOff: function (map) {
      _peelOff = (map && typeof map === 'object') ? Object.assign({}, map) : {};
      _emit('peelPaintChange', { peelOff: api.getPeelOff(), paintArt: api.getPaintArt() });
    },
    getPaintArt: function () { return Object.assign({}, _paintArt); },
    setPaintArt: function (map) {
      _paintArt = (map && typeof map === 'object') ? Object.assign({}, map) : {};
      _emit('peelPaintChange', { peelOff: api.getPeelOff(), paintArt: api.getPaintArt() });
    },
    setPanelPeelOff: function (panelId, designId) {
      if (!panelId) return;
      if (designId) _peelOff[panelId] = String(designId);
      else delete _peelOff[panelId];
      _emit('peelPaintChange', { peelOff: api.getPeelOff(), paintArt: api.getPaintArt() });
    },
    setPanelPaintArt: function (panelId, designId) {
      if (!panelId) return;
      if (designId) _paintArt[panelId] = String(designId);
      else delete _paintArt[panelId];
      _emit('peelPaintChange', { peelOff: api.getPeelOff(), paintArt: api.getPaintArt() });
    },

    // ── Reset ─────────────────────────────────────────────
    reset: function (cfg) {
      _componentColors = {};
      _peelOff = {};
      _paintArt = {};
      if (cfg) {
        Object.keys(cfg.components).forEach(function (k) {
          _componentColors[k] = cfg.components[k].default || '#FFFFFF';
        });
      }
      _emit('reset');
    },

    // ── Serialization ────────────────────────────────────
    serialize: function () {
      return JSON.stringify({
        productId      : _productId,
        componentColors: _componentColors,
        material       : _material,
        sole           : _sole,
        decos          : _decos,
        peelOff        : _peelOff,
        paintArt       : _paintArt
      });
    },

    deserialize: function (json) {
      try {
        var d = (typeof json === 'string') ? JSON.parse(json) : json;
        if (d.productId)       _productId       = d.productId;
        if (d.componentColors) _componentColors = d.componentColors;
        if (d.material)        _material        = d.material;
        if (d.sole)            _sole            = d.sole;
        if (d.decos)           _decos           = d.decos;
        if (d.peelOff && typeof d.peelOff === 'object')   _peelOff  = Object.assign({}, d.peelOff);
        if (d.paintArt && typeof d.paintArt === 'object') _paintArt = Object.assign({}, d.paintArt);
        _emit('reset');
      } catch (e) { /* silent */ }
    },

    // ── Build URL params from current state ──────────────
    toURLParams: function () {
      var q = new URLSearchParams();
      if (_productId) q.set('shoe_id', _productId);
      if (_material)  q.set('material', _material);
      if (_sole)      q.set('sole_style', _sole);
      Object.keys(_componentColors).forEach(function (k) {
        // Also persist the 6 legacy keys for backward compatibility
        q.set('comp_' + k, _componentColors[k]);
      });
      return q;
    },

    // ── Load URL params into state ───────────────────────
    fromURLParams: function (params, cfg) {
      var urlP = params || new URLSearchParams(window.location.search);
      if (urlP.get('material'))  _material = urlP.get('material');
      if (urlP.get('sole_style'))_sole     = urlP.get('sole_style');
      // `sole` is a legacy HEX color parameter; profile selection is only `sole_style`.
      if (urlP.get('sole_style')) _sole = urlP.get('sole_style');
      // Legacy keys
      var legacy = { upper: null, sole: null, laces: null, toe: null, heel: null, stripe: null };
      Object.keys(legacy).forEach(function (lk) {
        if (urlP.get(lk)) legacy[lk] = urlP.get(lk);
      });
      api.setColorsFromLegacy(cfg, legacy);
      // Component-keyed params
      urlP.forEach(function (val, key) {
        if (key.indexOf('comp_') === 0) {
          api.setColor(key.slice(5), val);
        }
      });
    },

    // ── Event subscription ───────────────────────────────
    on: function (event, fn) {
      if (!_listeners[event]) _listeners[event] = [];
      _listeners[event].push(fn);
      return api; // chainable
    },

    off: function (event, fn) {
      if (_listeners[event]) {
        _listeners[event] = _listeners[event].filter(function (f) { return f !== fn; });
      }
    }
  };

  return api;
})();
