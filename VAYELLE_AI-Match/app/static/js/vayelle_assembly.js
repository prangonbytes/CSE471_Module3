/**
 * VAYELLE — Iron-Man-Style 3D Shoe Assembly & Exploded View Controller
 *
 * Indexes every real shoe mesh in glbGroup, computes anatomical directional
 * explode vectors (with centroid-radial fallback for Manager-uploaded GLBs),
 * provides smooth cubic-eased Explode / Assemble animation, 0–100% slider
 * scrubbing, raycaster click-to-select with transient highlight (never
 * exported), Show/Hide, Isolate/Show All, Safe Move (X/Y/Z), Safe Rotate,
 * Reset Part, and Assemble / Reset All.
 */
/* global THREE */
(function (global) {
  'use strict';

  var LABEL_MAP = {
    upper_body: 'Upper Body',
    upper_mesh: 'Upper Mesh',
    upper: 'Upper',
    body: 'Upper + Heel',
    outsole: 'Outsole',
    midsole: 'Midsole',
    outsole_midsole: 'Outsole & Midsole',
    sole: 'Sole',
    insole: 'Insole',
    inner_base: 'Insole',
    tongue: 'Tongue',
    flap: 'Tongue',
    tongue_tag: 'Tongue Tag',
    tag: 'Tongue Tag',
    laces: 'Laces',
    eyelets_hardware: 'Eyelets Hardware',
    rings: 'Metal Eyelets',
    hook: 'Lace Hardware',
    stitches: 'Stitching',
    toe_cap: 'Toe Cap',
    caps: 'Toe Cap',
    toe: 'Toe Overlay',
    heel_counter: 'Heel Counter',
    heel_patch: 'Heel Patch',
    patch: 'Heel Patch',
    heel: 'Heel Counter',
    side_panel_outer: 'Outer Side Panel',
    side_panel_inner: 'Inner Side Panel',
    side_stripes: 'Side Stripes',
    stripes: 'Side Stripes',
    collar_band: 'Collar Band',
    band: 'Collar Band',
    inner_lining: 'Inner Lining',
    inner_side: 'Inner Lining',
    inner: 'Inner Lining',
    main_shoe_inside: 'Inner Lining'
  };

  function humanizeName(raw) {
    var s = String(raw || 'Part').trim();
    var lower = s.toLowerCase().replace(/\.\d+$/, '');
    if (LABEL_MAP[lower]) return LABEL_MAP[lower];
    return s.replace(/[_-]+/g, ' ').replace(/\s+/g, ' ').trim();
  }

  function isIgnoredObject(obj, hiddenSet) {
    if (!obj) return true;
    if (obj.name && hiddenSet[obj.name]) return true;
    if (obj.name && obj.name.indexOf('PEEL_OFF_') === 0) return true;
    var cur = obj;
    while (cur) {
      var ud = cur.userData || {};
      if (
        ud.vayelleDecalOverlay ||
        ud.vayelleViewerPhysicalDetail ||
        ud.vayelle3DDeco ||
        ud.vayelleTransientHighlight ||
        ud.vayelleAssemblyIgnore ||
        ud.vayellePeelOffMesh
      ) {
        return true;
      }
      cur = cur.parent;
    }
    return false;
  }

  function cloneMatForHighlight(mat) {
    if (!mat || typeof mat.clone !== 'function') return mat;
    var cl = mat.clone();
    if (cl.emissive && typeof cl.emissive.setHex === 'function') {
      cl.emissive.setHex(0xD4AF37);
      cl.emissiveIntensity = 0.34;
    }
    cl.needsUpdate = true;
    return cl;
  }

  function syncMatProps(dst, src) {
    if (!dst || !src) return;
    if (dst.color && src.color) dst.color.copy(src.color);
    if (typeof src.roughness === 'number') dst.roughness = src.roughness;
    if (typeof src.metalness === 'number') dst.metalness = src.metalness;
    if (typeof src.wireframe === 'boolean') dst.wireframe = src.wireframe;
    if ('bumpMap' in src) dst.bumpMap = src.bumpMap;
    if ('bumpScale' in src) dst.bumpScale = src.bumpScale;
    dst.needsUpdate = true;
  }

  var VayelleAssembly = {
    _scene: null,
    _camera: null,
    _renderer: null,
    _controls: null,
    _glbGroup: null,
    _config: null,
    _parts: [],
    _partsById: {},
    _selectedId: null,
    _isolatedId: null,
    _explodeFactor: 0,
    _animId: null,
    _callbacks: {},
    _shoeInfo: null,
    _pointerDown: null,
    _boundPointerDown: null,
    _boundPointerUp: null,
    _raycaster: null,

    init: function (opts) {
      opts = opts || {};
      this._scene = opts.scene || this._scene;
      this._camera = opts.camera || this._camera;
      this._renderer = opts.renderer || this._renderer;
      this._controls = opts.controls || this._controls;
      this._callbacks = {
        onSelect: opts.onSelect || null,
        onPartsChange: opts.onPartsChange || null,
        onExplodeChange: opts.onExplodeChange || null,
        canSelectOnClick: opts.canSelectOnClick || null
      };
      if (!this._raycaster && typeof THREE !== 'undefined') {
        this._raycaster = new THREE.Raycaster();
      }
      this._attachCanvasEvents();
      if (opts.glbGroup) {
        this.indexModel(opts.glbGroup, opts.config || null);
      }
      return this;
    },

    _attachCanvasEvents: function () {
      if (!this._renderer || !this._renderer.domElement) return;
      var dom = this._renderer.domElement;
      if (this._boundPointerDown) {
        dom.removeEventListener('pointerdown', this._boundPointerDown);
      }
      if (this._boundPointerUp) {
        dom.removeEventListener('pointerup', this._boundPointerUp);
      }
      var self = this;
      this._boundPointerDown = function (e) {
        if (e.button !== 0) return;
        self._pointerDown = { x: e.clientX, y: e.clientY, time: Date.now() };
      };
      this._boundPointerUp = function (e) {
        if (e.button !== 0 || !self._pointerDown) return;
        var dx = e.clientX - self._pointerDown.x;
        var dy = e.clientY - self._pointerDown.y;
        var dt = Date.now() - self._pointerDown.time;
        self._pointerDown = null;
        if (Math.hypot(dx, dy) > 5 || dt > 450) return;
        if (self._callbacks.canSelectOnClick && !self._callbacks.canSelectOnClick(e)) return;
        self.handleCanvasPointerUp(e);
      };
      dom.addEventListener('pointerdown', this._boundPointerDown);
      dom.addEventListener('pointerup', this._boundPointerUp);
    },

    handleCanvasPointerUp: function (e) {
      if (!this._renderer || !this._camera || !this._parts.length) return false;
      var rect = this._renderer.domElement.getBoundingClientRect();
      if (!rect.width || !rect.height) return false;
      var ndc = new THREE.Vector2(
        ((e.clientX - rect.left) / rect.width) * 2 - 1,
        -((e.clientY - rect.top) / rect.height) * 2 + 1
      );
      return this.handleCanvasClick(ndc);
    },

    handleCanvasClick: function (ndc) {
      if (!this._raycaster || !this._camera || !this._parts.length) return false;
      this._raycaster.setFromCamera(ndc, this._camera);
      var visibleMeshes = [];
      for (var i = 0; i < this._parts.length; i++) {
        if (this._parts[i].mesh && this._parts[i].mesh.visible) {
          visibleMeshes.push(this._parts[i].mesh);
        }
      }
      if (!visibleMeshes.length) return false;
      var hits = this._raycaster.intersectObjects(visibleMeshes, false);
      if (!hits.length) {
        if (this._selectedId) {
          this.deselect();
        }
        return false;
      }
      var hitMesh = hits[0].object;
      var part = this.getPartByMesh(hitMesh);
      if (part) {
        this.selectPart(part.id);
        return true;
      }
      return false;
    },

    indexModel: function (glbGroup, config) {
      this._cancelAnim();
      this.clearTransientHighlights();
      this._glbGroup = glbGroup;
      this._config = config || null;
      this._parts = [];
      this._partsById = {};
      this._selectedId = null;
      this._isolatedId = null;
      this._explodeFactor = 0;

      if (!glbGroup || typeof THREE === 'undefined') {
        this._emitPartsChange();
        return [];
      }

      glbGroup.updateMatrixWorld(true);
      var hiddenSet = {};
      if (config && Array.isArray(config.hiddenNodes)) {
        config.hiddenNodes.forEach(function (n) { hiddenSet[n] = true; });
      }

      var rawMeshes = [];
      glbGroup.traverse(function (obj) {
        if (!obj.isMesh) return;
        if (isIgnoredObject(obj, hiddenSet)) return;
        if (obj.visible === false && obj.name && hiddenSet[obj.name]) return;
        if (obj.visible === false) return;
        rawMeshes.push(obj);
      });

      if (!rawMeshes.length) {
        this._emitPartsChange();
        return [];
      }

      // Compute overall shoe bounding box & anatomical axes in world space
      var shoeBox = new THREE.Box3();
      var partBoxes = [];
      for (var i = 0; i < rawMeshes.length; i++) {
        var b = new THREE.Box3().setFromObject(rawMeshes[i]);
        partBoxes.push(b);
        if (!b.isEmpty()) shoeBox.union(b);
      }

      var shoeCenter = shoeBox.getCenter(new THREE.Vector3());
      var shoeSize = shoeBox.getSize(new THREE.Vector3());
      var shoeMaxDim = Math.max(shoeSize.x, shoeSize.y, shoeSize.z, 0.001);

      var longAxis = shoeSize.x >= shoeSize.z ? 'x' : 'z';
      var latAxis = longAxis === 'x' ? 'z' : 'x';

      // Determine toe direction along longAxis
      var toeSign = this._detectToeSign(rawMeshes, partBoxes, shoeCenter, shoeBox, longAxis, config);
      var toeDir = new THREE.Vector3(
        longAxis === 'x' ? toeSign : 0,
        0,
        longAxis === 'z' ? toeSign : 0
      );
      var latVec = new THREE.Vector3(
        latAxis === 'x' ? 1 : 0,
        0,
        latAxis === 'z' ? 1 : 0
      );

      this._shoeInfo = {
        box: shoeBox,
        center: shoeCenter,
        size: shoeSize,
        maxDim: shoeMaxDim,
        longAxis: longAxis,
        latAxis: latAxis,
        toeSign: toeSign,
        toeDir: toeDir,
        latVec: latVec
      };

      // Index each mesh and compute its smart directional explode vector in world space
      var nameCounts = {};
      for (var j = 0; j < rawMeshes.length; j++) {
        var mesh = rawMeshes[j];
        var box = partBoxes[j];
        var center = box.isEmpty() ? shoeCenter.clone() : box.getCenter(new THREE.Vector3());
        var baseName = mesh.name || ('Part_' + (j + 1));
        nameCounts[baseName] = (nameCounts[baseName] || 0) + 1;
        var partId = 'part_' + j + '_' + baseName.replace(/[^a-zA-Z0-9_-]/g, '_');
        var label = humanizeName(baseName) + (nameCounts[baseName] > 1 ? ' #' + nameCounts[baseName] : '');

        var compKey = this._resolveConfigComponentKey(mesh, config);
        var explodeWorld = this._computeExplodeVectorWorld(
          baseName,
          compKey,
          center,
          j,
          rawMeshes.length,
          this._shoeInfo
        );

        var part = {
          id: partId,
          index: j,
          name: baseName,
          label: label,
          componentKey: compKey,
          mesh: mesh,
          basePosition: mesh.position.clone(),
          baseQuaternion: mesh.quaternion.clone(),
          baseScale: mesh.scale.clone(),
          baseVisible: mesh.visible,
          visible: mesh.visible,
          explodeWorld: explodeWorld,
          manualOffset: { x: 0, y: 0, z: 0 },
          manualRotation: { x: 0, y: 0, z: 0 },
          worldCenter: center,
          _savedMaterial: null
        };
        mesh.userData.vayellePartId = partId;
        this._parts.push(part);
        this._partsById[partId] = part;
      }

      this._emitPartsChange();
      this._emitExplodeChange();
      return this._parts;
    },

    _detectToeSign: function (meshes, boxes, shoeCenter, shoeBox, longAxis, config) {
      // 1. Named toe/heel sub-meshes give the most reliable orientation
      var toePos = null;
      var heelPos = null;
      for (var i = 0; i < meshes.length; i++) {
        var n = (meshes[i].name || '').toLowerCase();
        var c = boxes[i].getCenter(new THREE.Vector3());
        if (!toePos && (n.indexOf('toe') !== -1 || n === 'caps')) toePos = c;
        if (!heelPos && (n.indexOf('heel') !== -1 || n === 'patch')) heelPos = c;
      }
      if (toePos && heelPos) {
        return toePos[longAxis] >= heelPos[longAxis] ? 1 : -1;
      }
      if (toePos) {
        return toePos[longAxis] >= shoeCenter[longAxis] ? 1 : -1;
      }
      if (heelPos) {
        return heelPos[longAxis] >= shoeCenter[longAxis] ? -1 : 1;
      }

      // 2. Explicit config hint (heelDirectionX: 1 means +X is heel -> -X is toe)
      if (config && typeof config.heelDirectionX === 'number' && longAxis === 'x') {
        return config.heelDirectionX > 0 ? -1 : 1;
      }
      if (config && typeof config.heelDirection === 'number') {
        return config.heelDirection > 0 ? -1 : 1;
      }

      // 3. Geometry fallback: compare max-Y in +half vs -half (heel collar is taller than toe box)
      var posMaxY = -Infinity;
      var negMaxY = -Infinity;
      var mid = shoeCenter[longAxis];
      var v = new THREE.Vector3();
      for (var m = 0; m < meshes.length; m++) {
        var geom = meshes[m].geometry;
        var pos = geom && geom.attributes && geom.attributes.position;
        if (!pos) continue;
        var mw = meshes[m].matrixWorld;
        var step = Math.max(1, Math.floor(pos.count / 120));
        for (var k = 0; k < pos.count; k += step) {
          v.fromBufferAttribute(pos, k).applyMatrix4(mw);
          if (v[longAxis] >= mid) {
            if (v.y > posMaxY) posMaxY = v.y;
          } else {
            if (v.y > negMaxY) negMaxY = v.y;
          }
        }
      }
      if (posMaxY > -Infinity && negMaxY > -Infinity) {
        return posMaxY <= negMaxY ? 1 : -1;
      }
      return 1;
    },

    _resolveConfigComponentKey: function (mesh, config) {
      if (!config || !config.components) return null;
      var mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      var keys = Object.keys(config.components);
      for (var i = 0; i < keys.length; i++) {
        var key = keys[i];
        var def = config.components[key];
        if (def.identifyBy === 'node' && mesh.name === key) return key;
        if (def.identifyBy === 'dynamic') {
          if (Array.isArray(def.meshNames) && def.meshNames.indexOf(mesh.name) !== -1) return key;
          for (var m = 0; m < mats.length; m++) {
            if (mats[m] && Array.isArray(def.matchNames) && def.matchNames.indexOf(mats[m].name) !== -1) return key;
          }
        }
        if (def.identifyBy === 'material') {
          var names = Array.isArray(def.matchNames) && def.matchNames.length ? def.matchNames : [key];
          for (var j = 0; j < mats.length; j++) {
            if (mats[j] && names.indexOf(mats[j].name) !== -1) return key;
          }
        }
      }
      return null;
    },

    _computeExplodeVectorWorld: function (rawName, compKey, partCenter, idx, totalCount, info) {
      var n = (rawName || '').toLowerCase();
      var k = (compKey || '').toLowerCase();
      var D = info.maxDim;
      var rel = partCenter.clone().sub(info.center);
      var toeDir = info.toeDir;
      var latVec = info.latVec;
      var latSign = rel[info.latAxis] >= 0 ? 1 : -1;
      var out = new THREE.Vector3(0, 0, 0);

      if (n.indexOf('outsole_midsole') !== -1 || n === 'sole' || k === 'sole') {
        out.set(0, -0.50 * D, 0);
      } else if (n.indexOf('outsole') !== -1 || n.indexOf('bottum') !== -1) {
        out.set(0, -0.58 * D, 0);
      } else if (n.indexOf('midsole') !== -1) {
        out.set(0, -0.30 * D, 0);
      } else if (n.indexOf('insole') !== -1 || n === 'inner_base' || k === 'insole') {
        out.set(0, 0.30 * D, 0);
      } else if (n.indexOf('tongue_tag') !== -1 || n === 'tag' || n.indexOf('flap.008') !== -1 || k === 'tag') {
        out.set(0, 0.68 * D, 0).addScaledVector(toeDir, 0.24 * D);
      } else if (n.indexOf('tongue') !== -1 || n === 'flap' || n.indexOf('flap.009') !== -1 || k === 'flap') {
        out.set(0, 0.46 * D, 0).addScaledVector(toeDir, 0.22 * D);
      } else if (n.indexOf('lace') !== -1 || k === 'laces') {
        out.set(0, 0.64 * D, 0).addScaledVector(toeDir, 0.08 * D);
      } else if (n.indexOf('eyelet') !== -1 || n === 'rings' || n === 'hook') {
        out.set(0, 0.44 * D, 0).addScaledVector(latVec, latSign * 0.24 * D);
      } else if (n.indexOf('toe_cap') !== -1 || n === 'caps' || n.indexOf('toe') !== -1) {
        out.addScaledVector(toeDir, 0.52 * D);
        out.y = 0.08 * D;
      } else if (n.indexOf('heel_counter') !== -1 || n.indexOf('heel_patch') !== -1 || n === 'patch' || n.indexOf('heel') !== -1) {
        out.addScaledVector(toeDir, -0.52 * D);
        out.y = 0.10 * D;
      } else if (n.indexOf('side_panel_outer') !== -1) {
        out.addScaledVector(latVec, (Math.abs(rel[info.latAxis]) > 0.01 ? latSign : 1) * 0.52 * D);
        out.y = 0.08 * D;
      } else if (n.indexOf('side_panel_inner') !== -1) {
        out.addScaledVector(latVec, (Math.abs(rel[info.latAxis]) > 0.01 ? latSign : -1) * 0.52 * D);
        out.y = 0.08 * D;
      } else if (n.indexOf('side_stripe') !== -1 || n === 'stripes') {
        out.addScaledVector(latVec, latSign * 0.48 * D);
        out.y = 0.06 * D;
      } else if (n.indexOf('collar') !== -1 || n === 'band') {
        out.set(0, 0.36 * D, 0).addScaledVector(toeDir, -0.22 * D);
      } else if (n.indexOf('inner_lining') !== -1 || n === 'inner_side' || n === 'inner' || n === 'main_shoe_inside') {
        out.set(0, 0.38 * D, 0);
      } else if (n.indexOf('upper_body') !== -1 || n.indexOf('upper_mesh') !== -1 || n === 'body' || n === 'mesh' || n === 'main_body') {
        out.set(0, 0.14 * D, 0);
      } else {
        // Fallback centroid radial explode for any Manager-uploaded GLB or unmapped mesh
        if (rel.length() < 0.03 * D) {
          var angle = (idx / Math.max(1, totalCount)) * Math.PI * 2;
          out.set(Math.cos(angle) * 0.36 * D, 0.18 * D + (idx % 3) * 0.08 * D, Math.sin(angle) * 0.36 * D);
        } else {
          out.copy(rel).normalize().multiplyScalar(0.45 * D);
          if (out.y > -0.05 * D && out.y < 0.08 * D) {
            out.y += 0.12 * D;
          }
        }
      }
      return out;
    },

    getParts: function () {
      return this._parts.slice();
    },

    getMeshes: function () {
      var out = [];
      for (var i = 0; i < this._parts.length; i++) {
        if (this._parts[i].mesh) out.push(this._parts[i].mesh);
      }
      return out;
    },

    getPartById: function (partId) {
      return this._partsById[partId] || null;
    },

    getPartByMesh: function (mesh) {
      if (!mesh) return null;
      if (mesh.userData && mesh.userData.vayellePartId && this._partsById[mesh.userData.vayellePartId]) {
        return this._partsById[mesh.userData.vayellePartId];
      }
      for (var i = 0; i < this._parts.length; i++) {
        if (this._parts[i].mesh === mesh) return this._parts[i];
      }
      return null;
    },

    getSelectedPart: function () {
      return this._selectedId ? (this._partsById[this._selectedId] || null) : null;
    },

    getExplode: function () {
      return this._explodeFactor;
    },

    isIsolated: function () {
      return Boolean(this._isolatedId);
    },

    selectPart: function (partId) {
      if (this._selectedId === partId) return this.getSelectedPart();
      this.clearTransientHighlights();
      var part = this._partsById[partId] || null;
      this._selectedId = part ? part.id : null;
      if (part && part.mesh) {
        this._applyHighlight(part);
      }
      if (this._callbacks.onSelect) {
        this._callbacks.onSelect(part);
      }
      return part;
    },

    deselect: function () {
      this.clearTransientHighlights();
      this._selectedId = null;
      if (this._callbacks.onSelect) {
        this._callbacks.onSelect(null);
      }
    },

    _applyHighlight: function (part) {
      var mesh = part.mesh;
      if (!mesh || !mesh.material || part._savedMaterial) return;
      part._savedMaterial = mesh.material;
      if (Array.isArray(mesh.material)) {
        mesh.material = mesh.material.map(cloneMatForHighlight);
      } else {
        mesh.material = cloneMatForHighlight(mesh.material);
      }
    },

    clearTransientHighlights: function () {
      for (var i = 0; i < this._parts.length; i++) {
        var part = this._parts[i];
        if (!part._savedMaterial || !part.mesh) continue;
        var curMat = part.mesh.material;
        var saved = part._savedMaterial;
        if (Array.isArray(curMat) && Array.isArray(saved)) {
          for (var j = 0; j < curMat.length; j++) {
            syncMatProps(saved[j], curMat[j]);
            if (curMat[j] && typeof curMat[j].dispose === 'function') curMat[j].dispose();
          }
        } else if (!Array.isArray(curMat) && !Array.isArray(saved)) {
          syncMatProps(saved, curMat);
          if (curMat && typeof curMat.dispose === 'function') curMat.dispose();
        }
        part.mesh.material = saved;
        part._savedMaterial = null;
      }
    },

    setExplode: function (factor) {
      var clamped = Math.max(0, Math.min(1, Number(factor) || 0));
      this._explodeFactor = clamped;
      this._applyAllTransforms();
      this._emitExplodeChange();
    },

    animateExplode: function (targetFactor, durationMs) {
      this._cancelAnim();
      var target = Math.max(0, Math.min(1, Number(targetFactor) || 0));
      var start = this._explodeFactor;
      if (Math.abs(target - start) < 0.0005) {
        this.setExplode(target);
        return;
      }
      var dur = Math.max(120, durationMs || 650);
      var t0 = performance.now();
      var self = this;

      function step(now) {
        var p = Math.min(1, (now - t0) / dur);
        // Cubic ease-in-out
        var ease = p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
        self._explodeFactor = start + (target - start) * ease;
        self._applyAllTransforms();
        self._emitExplodeChange();
        if (p < 1) {
          self._animId = requestAnimationFrame(step);
        } else {
          self._animId = null;
          self._explodeFactor = target;
          self._applyAllTransforms();
          self._emitExplodeChange();
        }
      }
      this._animId = requestAnimationFrame(step);
    },

    toggleExplode: function () {
      var target = this._explodeFactor > 0.45 ? 0 : 1;
      this.animateExplode(target, 680);
      return target;
    },

    _cancelAnim: function () {
      if (this._animId) {
        cancelAnimationFrame(this._animId);
        this._animId = null;
      }
    },

    _applyAllTransforms: function () {
      if (!this._glbGroup || !this._parts.length) return;
      // Compute world-to-parent displacement vectors cleanly regardless of parent node rotations
      this._glbGroup.updateMatrixWorld(true);
      var invParent = new THREE.Matrix4();
      var p0 = new THREE.Vector3();
      var p1 = new THREE.Vector3();
      var worldDelta = new THREE.Vector3();
      var localDelta = new THREE.Vector3();
      var euler = new THREE.Euler();
      var rotQuat = new THREE.Quaternion();

      for (var i = 0; i < this._parts.length; i++) {
        var part = this._parts[i];
        var mesh = part.mesh;
        if (!mesh) continue;

        worldDelta.copy(part.explodeWorld).multiplyScalar(this._explodeFactor);
        worldDelta.x += part.manualOffset.x;
        worldDelta.y += part.manualOffset.y;
        worldDelta.z += part.manualOffset.z;

        if (mesh.parent) {
          mesh.parent.updateMatrixWorld(true);
          invParent.copy(mesh.parent.matrixWorld).invert();
          p0.set(0, 0, 0).applyMatrix4(invParent);
          p1.copy(worldDelta).applyMatrix4(invParent);
          localDelta.copy(p1).sub(p0);
        } else {
          localDelta.copy(worldDelta);
        }

        mesh.position.copy(part.basePosition).add(localDelta);

        var degToRad = Math.PI / 180;
        euler.set(
          part.manualRotation.x * degToRad,
          part.manualRotation.y * degToRad,
          part.manualRotation.z * degToRad,
          'XYZ'
        );
        rotQuat.setFromEuler(euler);
        mesh.quaternion.copy(part.baseQuaternion).multiply(rotQuat);
        mesh.scale.copy(part.baseScale);
      }
      this._glbGroup.updateMatrixWorld(true);
    },

    setPartVisible: function (partId, visible) {
      var part = this._partsById[partId];
      if (!part || !part.mesh) return;
      part.visible = Boolean(visible);
      if (this._isolatedId) {
        part.mesh.visible = (part.id === this._isolatedId) && part.visible;
      } else {
        part.mesh.visible = part.visible;
      }
      this._emitPartsChange();
    },

    togglePartVisibility: function (partId) {
      var part = this._partsById[partId];
      if (!part) return;
      this.setPartVisible(partId, !part.visible);
    },

    isolatePart: function (partId) {
      var target = this._partsById[partId];
      if (!target) return;
      if (this._isolatedId === partId) {
        this.showAllParts();
        return;
      }
      this._isolatedId = partId;
      for (var i = 0; i < this._parts.length; i++) {
        var p = this._parts[i];
        if (p.mesh) {
          p.mesh.visible = (p.id === partId);
        }
      }
      this.selectPart(partId);
      this._emitPartsChange();
    },

    showAllParts: function () {
      this._isolatedId = null;
      for (var i = 0; i < this._parts.length; i++) {
        var p = this._parts[i];
        p.visible = true;
        if (p.mesh) p.mesh.visible = p.baseVisible;
      }
      this._emitPartsChange();
    },

    setPartOffset: function (partId, axis, val) {
      var part = this._partsById[partId];
      if (!part) return;
      var clamped = Math.max(-1.2, Math.min(1.2, Number(val) || 0));
      if (typeof axis === 'string' && axis in part.manualOffset) {
        part.manualOffset[axis] = clamped;
      } else if (axis && typeof axis === 'object') {
        part.manualOffset.x = Math.max(-1.2, Math.min(1.2, Number(axis.x) || 0));
        part.manualOffset.y = Math.max(-1.2, Math.min(1.2, Number(axis.y) || 0));
        part.manualOffset.z = Math.max(-1.2, Math.min(1.2, Number(axis.z) || 0));
      }
      this._applyAllTransforms();
    },

    setPartRotation: function (partId, axis, deg) {
      var part = this._partsById[partId];
      if (!part) return;
      var clamped = Math.max(-180, Math.min(180, Number(deg) || 0));
      if (typeof axis === 'string' && axis in part.manualRotation) {
        part.manualRotation[axis] = clamped;
      } else if (axis && typeof axis === 'object') {
        part.manualRotation.x = Math.max(-180, Math.min(180, Number(axis.x) || 0));
        part.manualRotation.y = Math.max(-180, Math.min(180, Number(axis.y) || 0));
        part.manualRotation.z = Math.max(-180, Math.min(180, Number(axis.z) || 0));
      }
      this._applyAllTransforms();
    },

    resetPart: function (partId) {
      var part = this._partsById[partId];
      if (!part) return;
      part.manualOffset = { x: 0, y: 0, z: 0 };
      part.manualRotation = { x: 0, y: 0, z: 0 };
      part.visible = part.baseVisible;
      if (part.mesh && !this._isolatedId) {
        part.mesh.visible = part.baseVisible;
      }
      this._applyAllTransforms();
      this._emitPartsChange();
    },

    resetAll: function (animate) {
      this._cancelAnim();
      this._isolatedId = null;
      for (var i = 0; i < this._parts.length; i++) {
        var p = this._parts[i];
        p.manualOffset = { x: 0, y: 0, z: 0 };
        p.manualRotation = { x: 0, y: 0, z: 0 };
        p.visible = p.baseVisible;
        if (p.mesh) {
          p.mesh.visible = p.baseVisible;
        }
      }
      if (animate && this._explodeFactor > 0.01) {
        this.animateExplode(0, 520);
      } else {
        this._explodeFactor = 0;
        for (var j = 0; j < this._parts.length; j++) {
          var part = this._parts[j];
          if (part.mesh) {
            part.mesh.position.copy(part.basePosition);
            part.mesh.quaternion.copy(part.baseQuaternion);
            part.mesh.scale.copy(part.baseScale);
            part.mesh.visible = part.baseVisible;
          }
        }
        if (this._glbGroup) this._glbGroup.updateMatrixWorld(true);
        this._emitExplodeChange();
      }
      this._emitPartsChange();
    },

    _emitPartsChange: function () {
      if (this._callbacks.onPartsChange) {
        this._callbacks.onPartsChange(this._parts, this);
      }
    },

    _emitExplodeChange: function () {
      if (this._callbacks.onExplodeChange) {
        this._callbacks.onExplodeChange(this._explodeFactor, this);
      }
    }
  };

  global.VayelleAssembly = VayelleAssembly;
})(typeof window !== 'undefined' ? window : globalThis);
