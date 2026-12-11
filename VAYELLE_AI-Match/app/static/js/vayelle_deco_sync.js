/**
 * VAYELLE — Shared Decoration Sync, Canonical Schema & Smart Shoe Compatibility
 *
 * Provides:
 * 1. Canonical `physical_3d` record schema & tolerant normalization alongside legacy
 *    `uv_decal` and `physical_detail` records.
 * 2. Smart Shoe Compatibility Engine (`resolveShoeProfile`, `isItemCompatible`,
 *    `filterManifest`) so women's bridal/heels embellishments, men's loafer/formal
 *    hardware, and sneaker brand logos match the active shoe silhouette.
 * 3. Cross-view `localStorage` draft persistence & timestamp-aware deduplicated merge
 *    (`saveDraft`, `loadDraft`, `mergeDecos`, `encodeCompactURLDecos`) bridging
 *    `/studio` and `/viewer`.
 */
(function (global) {
  'use strict';

  var STORAGE_PREFIX = 'vayelle_shared_decos_v1:';
  var SYNC_EVENT_NAME = 'vayelle:decos-synced';

  var SHOE_PROFILES = {
    women_heels:         { profileKey: 'women_heels',         label: "Women's Heels",           gender: 'Women',  category: 'Heels' },
    women_flats_sandals: { profileKey: 'women_flats_sandals', label: "Women's Flats & Sandals", gender: 'Women',  category: 'Sandals' },
    women_sneakers:      { profileKey: 'women_sneakers',      label: "Women's Sneakers",        gender: 'Women',  category: 'Sneakers' },
    men_loafers_formal:  { profileKey: 'men_loafers_formal',  label: "Men's Loafers & Formal",  gender: 'Men',    category: 'Formal' },
    men_sneakers:        { profileKey: 'men_sneakers',        label: "Men's Sneakers",          gender: 'Men',    category: 'Sneakers' },
    unisex_sneakers:     { profileKey: 'unisex_sneakers',     label: 'Unisex Sneakers',         gender: 'Unisex', category: 'Sneakers' }
  };

  function _round(num, decimals) {
    var n = Number(num);
    if (!Number.isFinite(n)) return 0;
    var factor = Math.pow(10, decimals || 4);
    return Math.round(n * factor) / factor;
  }

  function _toVec3Array(val) {
    if (Array.isArray(val) && val.length >= 3) {
      var x = Number(val[0]), y = Number(val[1]), z = Number(val[2]);
      if (Number.isFinite(x) && Number.isFinite(y) && Number.isFinite(z)) {
        return [_round(x, 5), _round(y, 5), _round(z, 5)];
      }
      return null;
    }
    if (val && typeof val === 'object' && val.x !== undefined && val.y !== undefined && val.z !== undefined) {
      var vx = Number(val.x), vy = Number(val.y), vz = Number(val.z);
      if (Number.isFinite(vx) && Number.isFinite(vy) && Number.isFinite(vz)) {
        return [_round(vx, 5), _round(vy, 5), _round(vz, 5)];
      }
    }
    return null;
  }

  function _normalizeCanvasState(cs) {
    if (!cs || typeof cs !== 'object') return null;
    var out = {};
    if (cs.left !== undefined) out.left = _round(Number(cs.left) || 0, 2);
    if (cs.top !== undefined) out.top = _round(Number(cs.top) || 0, 2);
    if (cs.scaleX !== undefined) out.scaleX = _round(Number(cs.scaleX) || 1, 4);
    if (cs.scaleY !== undefined) out.scaleY = _round(Number(cs.scaleY) || 1, 4);
    if (cs.angle !== undefined) out.angle = _round(Number(cs.angle) || 0, 2);
    if (cs.width !== undefined && Number.isFinite(Number(cs.width))) out.width = _round(Number(cs.width), 2);
    if (cs.height !== undefined && Number.isFinite(Number(cs.height))) out.height = _round(Number(cs.height), 2);
    return Object.keys(out).length ? out : null;
  }

  function _generateId(prefix) {
    return (prefix || 'deco3d_') + Date.now() + '_' + Math.random().toString(36).slice(2, 6);
  }

  function isPhysical3DRecord(d) {
    return Boolean(d && typeof d === 'object' && d.layer_type === 'physical_3d');
  }

  function isLegacyDecoRecord(d) {
    return Boolean(d && typeof d === 'object' && (d.layer_type === 'uv_decal' || d.layer_type === 'physical_detail'));
  }

  function normalizeRecord(d, fallbackProductId) {
    if (!d || typeof d !== 'object') return null;

    if (isLegacyDecoRecord(d)) {
      var legacyCopy = Object.assign({}, d);
      if (!legacyCopy.id) legacyCopy.id = _generateId('deco_');
      if (!legacyCopy.product_id && fallbackProductId) legacyCopy.product_id = fallbackProductId;
      legacyCopy.visible = legacyCopy.visible !== false;
      legacyCopy.updated_at = Number(legacyCopy.updated_at) || 0;
      if (legacyCopy.canvas_state) {
        legacyCopy.canvas_state = _normalizeCanvasState(legacyCopy.canvas_state);
      }
      return legacyCopy;
    }

    if (!isPhysical3DRecord(d)) {
      // Tolerate partial physical_3d objects lacking layer_type only if they carry item_id/local_anchor/zone
      if (d.item_id || d.local_anchor || d.localAnchor || d.target_mesh || d.targetMesh) {
        // treat as physical_3d below
      } else {
        var unknownCopy = Object.assign({}, d);
        if (!unknownCopy.id) unknownCopy.id = _generateId('deco_');
        if (!unknownCopy.product_id && fallbackProductId) unknownCopy.product_id = fallbackProductId;
        unknownCopy.visible = unknownCopy.visible !== false;
        unknownCopy.updated_at = Number(unknownCopy.updated_at) || 0;
        return unknownCopy;
      }
    }

    var itemId = d.item_id || d.asset_id || null;
    var rawScale = Number(d.scale);
    var scale = Number.isFinite(rawScale) && rawScale > 0 ? Math.max(0.25, Math.min(3.0, rawScale)) : 1.0;
    var rawRot = (d.rotation !== undefined && d.rotation !== null) ? Number(d.rotation) : Number(d.rotationDeg);
    var rotation = Number.isFinite(rawRot) ? Math.max(-180, Math.min(180, rawRot)) : 0;

    return {
      id: String(d.id || d.source_2d_id || _generateId('deco3d_')),
      layer_type: 'physical_3d',
      item_id: itemId,
      asset_id: d.asset_id || itemId,
      name: d.name || d.asset_name || itemId || '3D Decoration',
      category: d.category || 'zardozi',
      compatibility: Array.isArray(d.compatibility) ? d.compatibility.slice() : [],
      product_id: d.product_id || fallbackProductId || null,
      target_mesh: d.target_mesh || d.targetMesh || d.mesh_name || null,
      zone: d.zone || 'outer_side',
      local_anchor: _toVec3Array(d.local_anchor || d.localAnchor || d.local_position),
      local_normal: _toVec3Array(d.local_normal || d.localNormal),
      canvas_state: _normalizeCanvasState(d.canvas_state || d.canvasState),
      scale: _round(scale, 3),
      rotation: _round(rotation, 2),
      finish: String(d.finish || 'original'),
      tint: d.tint ? String(d.tint) : null,
      visible: d.visible !== false,
      updated_at: Number(d.updated_at) || 0
    };
  }

  // ── Smart Shoe Compatibility Engine ────────────────────────────────────────
  function resolveShoeProfile(product, cfg) {
    var rawGender = String((product && (product.gender || product.audience_category)) || '').trim().toLowerCase();
    var rawCat = String((product && (product.category || product.type || product.style)) || (cfg && cfg.category) || '').trim().toLowerCase();
    var rawName = String((product && (product.shoe_name || product.name)) || (cfg && cfg.displayName) || '').trim().toLowerCase();
    var sil = String((cfg && cfg.silhouette2D) || '').trim().toLowerCase();
    var combined = (rawCat + ' ' + rawName + ' ' + sil).trim();

    var gender = 'Unisex';
    if (rawGender === 'women' || rawGender === 'woman' || rawGender === 'female' || rawGender === 'ladies') {
      gender = 'Women';
    } else if (rawGender === 'men' || rawGender === 'man' || rawGender === 'male' || rawGender === 'gents') {
      gender = 'Men';
    } else if (!rawGender || rawGender === 'unisex') {
      if (/\b(heels?|stilettos?|pumps?|sandals?|kolhapuri|slingbacks?|mules?|bridal|women'?s?)\b/i.test(combined)) {
        gender = 'Women';
      } else if (/\b(loafers?|oxfords?|derby|brogues?|monk|men'?s?)\b/i.test(combined)) {
        gender = 'Men';
      } else {
        gender = 'Unisex';
      }
    }

    var profileKey = 'unisex_sneakers';
    if (gender === 'Women') {
      if (/(heel|stiletto|pump|wedge|block[\s_-]*heel)/i.test(combined)) {
        profileKey = 'women_heels';
      } else if (/(sandal|flat|slingback|mule|kolhapuri|loafer|slip[\s_-]*on|ballet|jutti|mojari|khussa|slide|daily[\s_-]*canvas)/i.test(combined)) {
        profileKey = 'women_flats_sandals';
      } else if (/(sneaker|runner|trainer|keds|court|street|retro|flex|athletic|sport)/i.test(combined)) {
        profileKey = 'women_sneakers';
      } else if (rawCat === 'casual' && !/sneaker|runner|keds/i.test(combined)) {
        profileKey = 'women_flats_sandals';
      } else {
        profileKey = 'women_sneakers';
      }
    } else if (gender === 'Men') {
      if (/(loafer|formal|slip[\s_-]*on|oxford|dress|derby|brogue|monk|moccasin)/i.test(combined)) {
        profileKey = 'men_loafers_formal';
      } else {
        profileKey = 'men_sneakers';
      }
    } else {
      if (/(heel|stiletto|pump)/i.test(combined)) {
        profileKey = 'women_heels';
      } else if (/(loafer|formal|oxford|dress)/i.test(combined)) {
        profileKey = 'men_loafers_formal';
      } else {
        profileKey = 'unisex_sneakers';
      }
    }

    var base = SHOE_PROFILES[profileKey] || SHOE_PROFILES.unisex_sneakers;
    var displayCategory = (product && (product.category || product.type)) || (cfg && cfg.category) || base.category;
    return {
      profileKey: base.profileKey,
      label: base.label,
      gender: gender === 'Unisex' ? base.gender : gender,
      category: String(displayCategory || base.category)
    };
  }

  function isItemCompatible(item, profile, showAll) {
    if (showAll === true) return true;
    if (!item || typeof item !== 'object') return false;
    var tags = Array.isArray(item.compatibility)
      ? item.compatibility.map(function (t) { return String(t || '').trim().toLowerCase(); }).filter(Boolean)
      : [];
    // Unclassified decorations stay hidden by default unless showAll is toggled on
    if (!tags.length) return false;
    if (tags.indexOf('shared') !== -1) return true;
    var key = profile && profile.profileKey ? String(profile.profileKey).trim().toLowerCase() : 'unisex_sneakers';
    return tags.indexOf(key) !== -1;
  }

  function filterManifest(items, profile, showAll) {
    if (!Array.isArray(items)) return [];
    return items.filter(function (item) {
      return Boolean(showAll) || isItemCompatible(item, profile, false);
    });
  }

  // ── Shared Cross-View Draft Persistence & Merge ────────────────────────────
  function getStorageKey(shoeId, designId) {
    return STORAGE_PREFIX + (designId ? ('design:' + designId) : ('shoe:' + (shoeId || 'default')));
  }

  function _dedupeById(list, fallbackProductId) {
    var out = [];
    var indexById = {};
    if (!Array.isArray(list)) return out;
    for (var i = 0; i < list.length; i++) {
      var norm = normalizeRecord(list[i], fallbackProductId);
      if (!norm || !norm.id) continue;
      if (Object.prototype.hasOwnProperty.call(indexById, norm.id)) {
        var idx = indexById[norm.id];
        var existing = out[idx];
        if ((norm.updated_at || 0) >= (existing.updated_at || 0)) {
          out[idx] = norm;
        }
      } else {
        indexById[norm.id] = out.length;
        out.push(norm);
      }
    }
    return out;
  }

  function saveDraft(shoeId, designId, allDecos) {
    var key = getStorageKey(shoeId, designId);
    var deduped = _dedupeById(Array.isArray(allDecos) ? allDecos : [], shoeId);
    var payload = {
      shoe_id: shoeId || null,
      design_id: designId || null,
      updated_at: Date.now(),
      decos: deduped
    };
    try {
      if (typeof global.localStorage !== 'undefined' && global.localStorage) {
        global.localStorage.setItem(key, JSON.stringify(payload));
      }
    } catch (e) {
      // Ignore storage quota or private-mode errors
    }
    try {
      if (typeof global.dispatchEvent === 'function' && typeof global.CustomEvent === 'function') {
        global.dispatchEvent(new global.CustomEvent(SYNC_EVENT_NAME, {
          detail: {
            shoeId: shoeId || null,
            designId: designId || null,
            key: key,
            decos: deduped.slice(),
            updated_at: payload.updated_at
          }
        }));
      }
    } catch (e2) {
      // Ignore event dispatch errors in headless/non-DOM envs
    }
    return deduped;
  }

  function loadDraft(shoeId, designId) {
    var key = getStorageKey(shoeId, designId);
    try {
      if (typeof global.localStorage === 'undefined' || !global.localStorage) return [];
      var raw = global.localStorage.getItem(key);
      if (!raw) return [];
      var parsed = JSON.parse(raw);
      var arr = Array.isArray(parsed) ? parsed : (parsed && Array.isArray(parsed.decos) ? parsed.decos : []);
      return _dedupeById(arr, shoeId);
    } catch (e) {
      return [];
    }
  }

  function _matchesProduct(rec, productId) {
    if (!rec) return false;
    if (!productId || !rec.product_id) return true;
    return String(rec.product_id) === String(productId);
  }

  /**
   * Merge decoration lists without duplicates by `id`.
   * - Filters out records explicitly belonging to a different productId.
   * - Between `urlDecos` and `draftDecos`, prefers the newer `updated_at` (with `draftDecos` winning ties).
   * - When `savedDecos` has entries for a matching design, `savedDecos` wins on ties or when newer,
   *   while strictly newer unsaved edits in `draftDecos` / `urlDecos` (higher `updated_at`) are preserved.
   */
  function mergeDecos(urlDecos, savedDecos, draftDecos, productId, options) {
    options = options || {};
    var byId = {};
    var order = [];

    function upsert(list, sourcePriority) {
      if (!Array.isArray(list)) return;
      for (var i = 0; i < list.length; i++) {
        var rec = normalizeRecord(list[i], productId);
        if (!rec || !rec.id || !_matchesProduct(rec, productId)) continue;
        rec._srcPri = sourcePriority;
        if (!Object.prototype.hasOwnProperty.call(byId, rec.id)) {
          byId[rec.id] = rec;
          order.push(rec.id);
        } else {
          var cur = byId[rec.id];
          var curTs = Number(cur.updated_at) || 0;
          var nextTs = Number(rec.updated_at) || 0;
          if (nextTs > curTs || (nextTs === curTs && sourcePriority >= cur._srcPri)) {
            byId[rec.id] = rec;
          }
        }
      }
    }

    // Priority order on timestamp ties: url (1) < draft (2) < saved (3)
    upsert(urlDecos, 1);
    upsert(draftDecos, 2);
    upsert(savedDecos, options.preferDraftOverSaved ? 1 : 3);

    return order.map(function (id) {
      var item = byId[id];
      delete item._srcPri;
      return item;
    });
  }

  function encodeCompactURLDecos(decos) {
    var deduped = _dedupeById(Array.isArray(decos) ? decos : [], null);
    var compact = deduped.map(function (d) {
      if (isPhysical3DRecord(d)) {
        var out = {
          id: d.id,
          layer_type: 'physical_3d',
          item_id: d.item_id || d.asset_id,
          zone: d.zone || 'outer_side',
          scale: _round(d.scale, 3),
          rotation: _round(d.rotation, 2),
          finish: d.finish || 'original',
          visible: d.visible !== false
        };
        if (d.asset_id && d.asset_id !== out.item_id) out.asset_id = d.asset_id;
        if (d.name) out.name = d.name;
        if (d.category) out.category = d.category;
        if (d.product_id) out.product_id = d.product_id;
        if (d.target_mesh) out.target_mesh = d.target_mesh;
        if (Array.isArray(d.local_anchor)) out.local_anchor = d.local_anchor.map(function (v) { return _round(v, 4); });
        if (Array.isArray(d.local_normal)) out.local_normal = d.local_normal.map(function (v) { return _round(v, 4); });
        if (d.canvas_state) out.canvas_state = d.canvas_state;
        if (d.tint) out.tint = d.tint;
        if (d.updated_at) out.updated_at = d.updated_at;
        return out;
      }
      var leg = {};
      Object.keys(d).forEach(function (k) {
        if (d[k] !== null && d[k] !== undefined) {
          leg[k] = d[k];
        }
      });
      return leg;
    });
    return JSON.stringify(compact);
  }

  global.VayelleDecoSync = {
    STORAGE_PREFIX: STORAGE_PREFIX,
    SYNC_EVENT_NAME: SYNC_EVENT_NAME,
    SHOE_PROFILES: SHOE_PROFILES,
    isPhysical3DRecord: isPhysical3DRecord,
    isLegacyDecoRecord: isLegacyDecoRecord,
    normalizeRecord: normalizeRecord,
    resolveShoeProfile: resolveShoeProfile,
    isItemCompatible: isItemCompatible,
    filterManifest: filterManifest,
    getStorageKey: getStorageKey,
    saveDraft: saveDraft,
    loadDraft: loadDraft,
    mergeDecos: mergeDecos,
    encodeCompactURLDecos: encodeCompactURLDecos
  };
})(typeof window !== 'undefined' ? window : globalThis);
