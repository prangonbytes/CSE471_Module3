/**
 * VAYELLE — Interactive 3D Sole Collection & Magnetic Attachment Engine
 *
 * Manages:
 * - Loading real sculpted 3D sole GLBs & manifest (/static/models/soles/manifest.json)
 * - Merging with MongoDB sole definitions (slug, name, extra_cost, available)
 * - Inspecting target shoe meshes for real separated sole compatibility
 * - Drag-to-shoe raycast hover + magnetic snap preview + alignment ring
 * - Confirm attachment (non-destructively hides original sole, mounts scaled/aligned
 *   3D sole GLB, snaps display plinth, updates assembly & design state)
 * - Sole replacement, detach/restore original sole, and sole color tinting
 */
/* global THREE */
(function (global) {
  'use strict';

  var SOLES_MANIFEST_URL = '/static/models/soles/manifest.json';

  function computeMeshListBox(meshes) {
    var box = new THREE.Box3();
    (meshes || []).forEach(function (m) {
      if (!m) return;
      m.updateMatrixWorld(true);
      var b = new THREE.Box3().setFromObject(m);
      if (!b.isEmpty()) box.union(b);
    });
    return box;
  }

  function cloneForPreviewMaterial(mat, snapped) {
    var col = snapped ? 0xD4AF37 : 0x747966;
    var base = (mat && mat.color) ? mat.color.clone() : new THREE.Color(0xEAE6DC);
    base.lerp(new THREE.Color(col), snapped ? 0.34 : 0.22);
    return new THREE.MeshStandardMaterial({
      color: base,
      roughness: 0.45,
      metalness: 0.15,
      transparent: true,
      opacity: snapped ? 0.78 : 0.56,
      depthWrite: true
    });
  }

  function Vayelle3DSoles() {
    this._scene = null;
    this._camera = null;
    this._renderer = null;
    this._controls = null;
    this._assembly = null;
    this._environments = null;
    this._glbGroup = null;
    this._cfg = null;
    this._shoeMeta = null;

    this._manifest = [];
    this._mongoSoles = [];
    this._soleCache = {};       // slug -> gltf.scene template
    this._soleMeshes = [];      // original separated sole meshes in target shoe
    this._upperMeshes = [];     // non-sole meshes
    this._shoeCategory = 'sneaker';
    this._isPaired = false;
    this._canSwap = false;
    this._incompatReason = '';

    this._targetAnchor = null;  // { centerX, centerZ, topY, bottomY, length, width, height, toeDir }
    this._previewGroup = null;
    this._snapRing = null;
    this._previewSlug = null;
    this._isSnapped = false;

    this._attachedGroup = null;
    this._attachedSlug = null;
    this._attachedColorHex = '#1A1A1A';

    this._callbacks = {};
    this._raycaster = typeof THREE !== 'undefined' ? new THREE.Raycaster() : null;
  }

  Vayelle3DSoles.prototype.init = function (opts) {
    opts = opts || {};
    this._scene = opts.scene || null;
    this._camera = opts.camera || null;
    this._renderer = opts.renderer || null;
    this._controls = opts.controls || null;
    this._assembly = opts.assembly || null;
    this._environments = opts.environments || null;
    this._mongoSoles = Array.isArray(opts.mongoSoles) ? opts.mongoSoles : [];
    this._callbacks = {
      onReady: opts.onReady || null,
      onAnalysis: opts.onAnalysis || null,
      onPreviewChange: opts.onPreviewChange || null,
      onAttached: opts.onAttached || null,
      onDetached: opts.onDetached || null,
      onStatus: opts.onStatus || null
    };
    this._loadManifest();
    return this;
  };

  Vayelle3DSoles.prototype._loadManifest = function () {
    var self = this;
    fetch(SOLES_MANIFEST_URL)
      .then(function (r) { return r.json(); })
      .then(function (data) {
        self._manifest = (data && Array.isArray(data.soles)) ? data.soles : [];
        if (typeof self._callbacks.onReady === 'function') {
          self._callbacks.onReady(self.getCatalog());
        }
      })
      .catch(function (err) {
        console.warn('[VAYELLE 3D Soles] Manifest load failed:', err);
      });
  };

  Vayelle3DSoles.prototype.getCatalog = function () {
    var self = this;
    var bySlug = {};
    this._mongoSoles.forEach(function (ms) {
      if (ms && ms.slug) bySlug[String(ms.slug).toLowerCase()] = ms;
    });

    if (this._manifest.length) {
      return this._manifest.map(function (entry) {
        var slug = String(entry.slug || '').toLowerCase();
        var db = bySlug[slug] || null;
        return {
          slug: slug,
          name: (db && db.name) || entry.name || slug,
          glb_url: entry.glb_url,
          preview_url: entry.preview_url,
          description: entry.description || '',
          height_ratio: entry.height_ratio || 0.12,
          compatible_categories: entry.compatible_categories || ['sneaker', 'sneakers', 'casual', 'sport'],
          extra_cost: db ? Number(db.extra_cost || 0) : 0,
          available: db ? (db.available !== false && db.active !== false) : true
        };
      });
    }

    return this._mongoSoles.map(function (db) {
      var slug = String(db.slug || '').toLowerCase();
      return {
        slug: slug,
        name: db.name || slug,
        glb_url: '/static/models/soles/' + slug + '.glb',
        preview_url: '/static/models/soles/previews/' + slug + '.png',
        description: '',
        height_ratio: 0.14,
        compatible_categories: ['sneaker', 'sneakers', 'casual', 'sport'],
        extra_cost: Number(db.extra_cost || 0),
        available: db.available !== false && db.active !== false
      };
    });
  };

  Vayelle3DSoles.prototype.getAnalysis = function () {
    return {
      canSwap: this._canSwap,
      incompatReason: this._incompatReason,
      shoeCategory: this._shoeCategory,
      isPaired: this._isPaired,
      soleMeshCount: this._soleMeshes.length,
      attachedSlug: this._attachedSlug,
      previewSlug: this._previewSlug,
      isSnapped: this._isSnapped
    };
  };

  Vayelle3DSoles.prototype.getAttachedSlug = function () {
    return this._attachedSlug;
  };

  Vayelle3DSoles.prototype._detectShoeCategory = function () {
    var parts = [];
    if (this._cfg) {
      parts.push(this._cfg.category || '');
      parts.push(this._cfg.silhouette2D || '');
      parts.push(this._cfg.displayName || '');
    }
    if (this._shoeMeta) {
      parts.push(this._shoeMeta.category || '');
      parts.push(this._shoeMeta.shoe_name || this._shoeMeta.name || '');
    }
    var txt = parts.join(' ').toLowerCase();
    if (/heel|stiletto|pump|slingback|sandal/.test(txt)) return 'heel';
    if (/loaf|formal|oxford|derby|brogue|leather/.test(txt)) return 'formal';
    return 'sneaker';
  };

  Vayelle3DSoles.prototype.analyzeShoe = function (glbGroup, cfg, shoeMeta, assemblyInfo) {
    this.detachSole(true);
    this.cancelPreview(true);
    this._glbGroup = glbGroup || null;
    this._cfg = cfg || null;
    this._shoeMeta = shoeMeta || null;
    this._soleMeshes = [];
    this._upperMeshes = [];
    this._targetAnchor = null;
    this._shoeCategory = this._detectShoeCategory();
    this._isPaired = false;
    this._canSwap = false;
    this._incompatReason = '';

    if (!glbGroup || typeof THREE === 'undefined') {
      this._incompatReason = 'No active 3D shoe mesh loaded.';
      if (typeof this._callbacks.onAnalysis === 'function') this._callbacks.onAnalysis(this.getAnalysis());
      return this.getAnalysis();
    }

    var hiddenSet = {};
    if (cfg && Array.isArray(cfg.hiddenNodes)) {
      cfg.hiddenNodes.forEach(function (n) { hiddenSet[n] = true; });
    }

    var soleDef = (cfg && cfg.components) ? (cfg.components.sole || cfg.components.Sole || null) : null;
    var soleMatNames = soleDef && Array.isArray(soleDef.matchNames) ? soleDef.matchNames : ['Sole', 'sole'];
    var soleMeshNames = soleDef && Array.isArray(soleDef.meshNames) ? soleDef.meshNames : [];

    var self = this;
    glbGroup.traverse(function (obj) {
      if (!obj.isMesh) return;
      if (obj.name && hiddenSet[obj.name]) return;
      var ud = obj.userData || {};
      if (ud.vayelleAttachedSole || ud.vayelle3DDeco || ud.vayelleAssemblyIgnore || ud.vayelleDecalOverlay || ud.vayelleViewerPhysicalDetail) return;

      var nameLower = (obj.name || '').toLowerCase();
      var mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      var hasSoleMat = mats.some(function (m) {
        if (!m || !m.name) return false;
        return soleMatNames.indexOf(m.name) !== -1 || /(outsole|midsole|sole)/i.test(m.name);
      });
      var hasSoleMeshName = soleMeshNames.indexOf(obj.name) !== -1 ||
        /(^sole$|^sole[_\.\d]|outsole|midsole)/i.test(nameLower);

      if (hasSoleMat || hasSoleMeshName) {
        self._soleMeshes.push(obj);
      } else {
        self._upperMeshes.push(obj);
      }
    });

    // Detect paired left+right dual-shoe GLBs (like Air Jordan 1 pair)
    var shoeNameLow = ((cfg && cfg.displayName) || (shoeMeta && (shoeMeta.shoe_name || shoeMeta.name)) || '').toLowerCase();
    if (/jordan|pair/.test(shoeNameLow) || (this._soleMeshes.length >= 2 && this._upperMeshes.length >= 1)) {
      var sBox = computeMeshListBox(this._soleMeshes);
      var sSize = sBox.getSize(new THREE.Vector3());
      if (sSize.z > sSize.x * 0.9 && this._soleMeshes.length >= 2) {
        this._isPaired = true;
      }
    }

    if (this._shoeCategory === 'heel') {
      this._canSwap = false;
      this._incompatReason = 'Athletic 3D soles are incompatible with high-heel and stiletto lasts.';
    } else if (!this._soleMeshes.length) {
      this._canSwap = false;
      this._incompatReason = 'This model has a fused upper/sole mesh and requires further sole modularization before 3D sole swapping.';
    } else if (this._isPaired) {
      this._canSwap = false;
      this._incompatReason = 'Paired two-shoe models are excluded from single-sole swapping.';
    } else {
      var soleBox = computeMeshListBox(this._soleMeshes);
      var upperBox = this._upperMeshes.length ? computeMeshListBox(this._upperMeshes) : soleBox.clone();
      if (soleBox.isEmpty()) {
        this._canSwap = false;
        this._incompatReason = 'Could not read separated sole geometry bounds.';
      } else {
        var soleSize = soleBox.getSize(new THREE.Vector3());
        var soleCenter = soleBox.getCenter(new THREE.Vector3());
        var info = assemblyInfo || (this._assembly && this._assembly._shoeInfo) || null;

        // Determine toe direction unit vector in world XZ plane
        var toeDir = (info && info.toeDir) ? info.toeDir.clone() : new THREE.Vector3(1, 0, 0);
        if (cfg && typeof cfg.heelDirectionX === 'number' && !info) {
          toeDir.set(cfg.heelDirectionX > 0 ? -1 : 1, 0, 0);
        }
        toeDir.y = 0;
        if (toeDir.lengthSq() < 0.001) toeDir.set(1, 0, 0);
        toeDir.normalize();

        // Determine length and width along toeDir and perpendicular lateral vector
        var isAlongX = Math.abs(toeDir.x) >= Math.abs(toeDir.z);
        var length = isAlongX ? soleSize.x : soleSize.z;
        var width = isAlongX ? soleSize.z : soleSize.x;

        // Mating plane sits cleanly at the upper's bottom seam underneath the cupsole lip (prevents toe/collar clipping)
        var rawTopY = soleBox.min.y + soleSize.y * 0.62;
        var maxSafeTopY = soleBox.max.y - soleSize.y * 0.24;
        var upperFloorY = upperBox.min.y + soleSize.y * 0.06;
        var matingTopY = Math.min(maxSafeTopY, Math.max(upperFloorY, rawTopY));
        if (matingTopY > soleBox.max.y - soleSize.y * 0.16) {
          matingTopY = soleBox.max.y - soleSize.y * 0.16;
        }

        this._targetAnchor = {
          centerX: soleCenter.x,
          centerZ: soleCenter.z,
          topY: matingTopY,
          bottomY: soleBox.min.y,
          length: length,
          width: width,
          height: soleSize.y,
          toeDir: toeDir
        };
        this._canSwap = true;
      }
    }

    if (typeof this._callbacks.onAnalysis === 'function') {
      this._callbacks.onAnalysis(this.getAnalysis());
    }
    return this.getAnalysis();
  };

  Vayelle3DSoles.prototype.checkCompatibility = function (soleSlug) {
    if (!this._canSwap) {
      return { compatible: false, reason: this._incompatReason || 'This shoe model does not support 3D sole swapping.' };
    }
    var item = this.getCatalog().find(function (s) { return s.slug === soleSlug; });
    if (!item) {
      return { compatible: false, reason: 'Selected 3D sole asset not found.' };
    }
    if (!item.available) {
      return { compatible: false, reason: item.name + ' is currently unavailable.' };
    }
    var cats = (item.compatible_categories || []).map(function (c) { return String(c).toLowerCase(); });
    if (cats.length && cats.indexOf(this._shoeCategory) === -1 && cats.indexOf('all') === -1) {
      return {
        compatible: false,
        reason: item.name + ' is sculpted for sneaker/casual lasts and does not fit "' + this._shoeCategory + '" footwear.'
      };
    }
    return { compatible: true, reason: 'Aligned & ready to attach to shoe sole seam.' };
  };

  Vayelle3DSoles.prototype._loadSoleTemplate = function (soleItem) {
    var self = this;
    var slug = soleItem.slug;
    if (this._soleCache[slug]) {
      return Promise.resolve(this._soleCache[slug].clone(true));
    }
    var loader = (typeof global.createVayelleGLTFLoader === 'function')
      ? global.createVayelleGLTFLoader()
      : new THREE.GLTFLoader();

    var runLoad = function () {
      return new Promise(function (resolve, reject) {
        loader.load(
          soleItem.glb_url,
          function (gltf) {
            self._soleCache[slug] = gltf.scene;
            resolve(gltf.scene.clone(true));
          },
          undefined,
          function (err) { reject(err); }
        );
      });
    };

    if (typeof global.whenVayelleDecodersReady === 'function') {
      return global.whenVayelleDecodersReady().then(runLoad);
    }
    return runLoad();
  };

  Vayelle3DSoles.prototype._buildAlignedSoleWrapper = function (rawScene, isPreview, snapped) {
    var a = this._targetAnchor;
    if (!a) return null;

    var rawBox = new THREE.Box3().setFromObject(rawScene);
    var rawSize = rawBox.getSize(new THREE.Vector3());
    var sx = (a.length * 0.992) / Math.max(0.001, rawSize.x);
    var sz = (a.width * 0.935) / Math.max(0.001, rawSize.z);
    // Keep sculpted height balanced to footwear proportions without swallowing upper collar
    var sy = sx * 0.72;

    rawScene.scale.set(sx, sy, sz);
    rawScene.traverse(function (obj) {
      if (!obj.isMesh) return;
      obj.castShadow = !isPreview;
      obj.receiveShadow = true;
      if (isPreview) {
        obj.material = cloneForPreviewMaterial(
          Array.isArray(obj.material) ? obj.material[0] : obj.material,
          snapped
        );
      } else {
        var mats = Array.isArray(obj.material) ? obj.material : [obj.material];
        var cloned = mats.map(function (m) { return m ? m.clone() : m; });
        obj.material = Array.isArray(obj.material) ? cloned : cloned[0];
      }
      obj.userData = obj.userData || {};
      if (isPreview) obj.userData.vayelleAssemblyIgnore = true;
      else obj.userData.vayelleAttachedSole = true;
    });

    // Align canonical +X (toeDir of GLB) to target shoe's world toeDir using right-handed basis
    var up = new THREE.Vector3(0, 1, 0);
    var forward = a.toeDir.clone().normalize();
    var right = new THREE.Vector3().crossVectors(forward, up).normalize();
    var mat4 = new THREE.Matrix4().makeBasis(forward, up, right);

    var wrapper = new THREE.Group();
    wrapper.name = isPreview ? 'VAYELLE_SOLE_PREVIEW' : ('VAYELLE_ATTACHED_SOLE_' + (this._previewSlug || 'custom'));
    wrapper.userData = { vayelleAttachedSole: !isPreview, vayelleAssemblyIgnore: Boolean(isPreview) };
    wrapper.quaternion.setFromRotationMatrix(mat4);
    wrapper.position.set(a.centerX, a.topY, a.centerZ);
    wrapper.add(rawScene);
    return wrapper;
  };

  Vayelle3DSoles.prototype._ensureSnapRing = function () {
    if (!this._targetAnchor || !this._scene) return null;
    if (this._snapRing) {
      this._scene.remove(this._snapRing);
      this._snapRing = null;
    }
    var a = this._targetAnchor;
    var ringGeo = new THREE.RingGeometry(Math.max(a.length, a.width) * 0.44, Math.max(a.length, a.width) * 0.47, 56);
    var ringMat = new THREE.MeshBasicMaterial({
      color: 0xD4AF37,
      transparent: true,
      opacity: 0.72,
      side: THREE.DoubleSide
    });
    var ring = new THREE.Mesh(ringGeo, ringMat);
    ring.rotation.x = -Math.PI / 2;
    ring.position.set(a.centerX, a.bottomY + 0.015, a.centerZ);
    ring.userData = { vayelleAssemblyIgnore: true };
    this._scene.add(ring);
    this._snapRing = ring;
    return ring;
  };

  Vayelle3DSoles.prototype.startPreview = function (soleSlug, initialOffset) {
    var self = this;
    var compat = this.checkCompatibility(soleSlug);
    if (!compat.compatible) {
      if (typeof this._callbacks.onStatus === 'function') this._callbacks.onStatus(compat.reason, 'warn');
      if (typeof this._callbacks.onPreviewChange === 'function') {
        this._callbacks.onPreviewChange({ active: false, compat: compat, slug: soleSlug });
      }
      return Promise.resolve({ ok: false, reason: compat.reason });
    }

    var soleItem = this.getCatalog().find(function (s) { return s.slug === soleSlug; });
    this.cancelPreview(true);
    this._previewSlug = soleSlug;
    this._isSnapped = !initialOffset;

    return this._loadSoleTemplate(soleItem).then(function (rawScene) {
      var wrapper = self._buildAlignedSoleWrapper(rawScene, true, self._isSnapped);
      if (!wrapper || !self._scene) return { ok: false, reason: 'Anchor unavailable.' };
      if (initialOffset) {
        wrapper.position.x += initialOffset.x || 0;
        wrapper.position.y += initialOffset.y || -0.35;
        wrapper.position.z += initialOffset.z || 0;
      }
      self._previewGroup = wrapper;
      self._scene.add(wrapper);
      self._ensureSnapRing();
      if (typeof self._callbacks.onPreviewChange === 'function') {
        self._callbacks.onPreviewChange({
          active: true,
          slug: soleSlug,
          item: soleItem,
          snapped: self._isSnapped,
          compat: compat
        });
      }
      if (typeof self._callbacks.onStatus === 'function') {
        self._callbacks.onStatus('Previewing ' + soleItem.name + ' aligned to shoe seam. Click "Confirm Sole" to lock.', 'info');
      }
      return { ok: true, item: soleItem };
    }).catch(function (err) {
      console.warn('[VAYELLE 3D Soles] Preview failed:', err);
      return { ok: false, reason: 'Failed to load 3D sole asset.' };
    });
  };

  Vayelle3DSoles.prototype.updateDragPointer = function (clientX, clientY) {
    if (!this._previewGroup || !this._targetAnchor || !this._renderer || !this._camera || !this._raycaster) return;
    var rect = this._renderer.domElement.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    var ndc = new THREE.Vector2(
      ((clientX - rect.left) / rect.width) * 2 - 1,
      -((clientY - rect.top) / rect.height) * 2 + 1
    );
    this._raycaster.setFromCamera(ndc, this._camera);
    var a = this._targetAnchor;
    var dragPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -(a.topY - 0.12));
    var hitPt = new THREE.Vector3();
    if (!this._raycaster.ray.intersectPlane(dragPlane, hitPt)) return;

    var distToTarget = Math.hypot(hitPt.x - a.centerX, hitPt.z - a.centerZ);
    var snapRadius = Math.max(a.length, a.width) * 0.72;
    var snappedNow = distToTarget <= snapRadius;
    this._isSnapped = snappedNow;

    if (snappedNow) {
      // Magnetic snap to exact anatomical shoe seam
      this._previewGroup.position.lerp(new THREE.Vector3(a.centerX, a.topY, a.centerZ), 0.78);
    } else {
      this._previewGroup.position.set(hitPt.x, a.topY - 0.16, hitPt.z);
    }

    this._previewGroup.traverse(function (obj) {
      if (!obj.isMesh || !obj.material) return;
      obj.material.opacity = snappedNow ? 0.80 : 0.50;
      obj.material.emissive = new THREE.Color(snappedNow ? 0xD4AF37 : 0x000000);
      obj.material.emissiveIntensity = snappedNow ? 0.22 : 0.0;
    });
    if (this._snapRing && this._snapRing.material) {
      this._snapRing.material.opacity = snappedNow ? 0.95 : 0.45;
      this._snapRing.scale.setScalar(snappedNow ? 1.0 : 1.08);
    }

    if (typeof this._callbacks.onPreviewChange === 'function') {
      var soleItem = this.getCatalog().find(function (s) { return s.slug === this._previewSlug; }.bind(this));
      this._callbacks.onPreviewChange({
        active: true,
        slug: this._previewSlug,
        item: soleItem || null,
        snapped: snappedNow,
        compat: { compatible: true }
      });
    }
  };

  Vayelle3DSoles.prototype.confirmAttachment = function (explicitSlug, silent) {
    var self = this;
    var slug = explicitSlug || this._previewSlug;
    if (!slug) return Promise.resolve({ ok: false, reason: 'No sole selected.' });

    var compat = this.checkCompatibility(slug);
    if (!compat.compatible) {
      if (!silent && typeof this._callbacks.onStatus === 'function') this._callbacks.onStatus(compat.reason, 'warn');
      return Promise.resolve({ ok: false, reason: compat.reason });
    }

    var soleItem = this.getCatalog().find(function (s) { return s.slug === slug; });
    return this._loadSoleTemplate(soleItem).then(function (rawScene) {
      self.cancelPreview(false);
      self._removeAttachedGroupOnly();

      // Hide original separated sole meshes non-destructively
      self._soleMeshes.forEach(function (m) {
        if (!m) return;
        if (m.userData.vayelleOrigVisible === undefined) {
          m.userData.vayelleOrigVisible = m.visible;
        }
        m.visible = false;
      });

      var wrapper = self._buildAlignedSoleWrapper(rawScene, false, true);
      if (!wrapper || !self._scene) return { ok: false, reason: 'Scene not ready.' };

      // Attach inside scene cleanly using glbGroup's inverse parent if needed, or scene + re-snap plinth
      self._attachedGroup = wrapper;
      self._attachedSlug = slug;
      self._scene.add(wrapper);
      self.applySoleColor(self._attachedColorHex);

      // Resnap display plinth to combined upper + new sole bottom so chunky/wedge soles rest cleanly on stage!
      if (self._environments && self._glbGroup) {
        var comboBox = new THREE.Box3().setFromObject(self._glbGroup);
        var soleBox = new THREE.Box3().setFromObject(wrapper);
        comboBox.union(soleBox);
        if (self._environments._stageGroup && !comboBox.isEmpty()) {
          var c = comboBox.getCenter(new THREE.Vector3());
          var sz = comboBox.getSize(new THREE.Vector3());
          var horizR = Math.max(1.15, Math.max(sz.x, sz.z) * 0.72);
          self._environments._stageGroup.scale.set(horizR / 1.52, 1, horizR / 1.52);
          self._environments._stageGroup.position.set(c.x, comboBox.min.y - 0.004, c.z);
        }
      }

      if (!silent && typeof self._callbacks.onAttached === 'function') {
        self._callbacks.onAttached(slug, soleItem);
      }
      if (!silent && typeof self._callbacks.onStatus === 'function') {
        self._callbacks.onStatus('Attached 3D sole: ' + soleItem.name + '.', 'success');
      }
      return { ok: true, slug: slug, item: soleItem };
    });
  };

  Vayelle3DSoles.prototype.cancelPreview = function (silent) {
    if (this._previewGroup && this._scene) {
      this._scene.remove(this._previewGroup);
      this._previewGroup = null;
    }
    if (this._snapRing && this._scene) {
      this._scene.remove(this._snapRing);
      this._snapRing = null;
    }
    this._previewSlug = null;
    this._isSnapped = false;
    if (!silent && typeof this._callbacks.onPreviewChange === 'function') {
      this._callbacks.onPreviewChange({ active: false });
    }
  };

  Vayelle3DSoles.prototype._removeAttachedGroupOnly = function () {
    if (this._attachedGroup && this._scene) {
      this._scene.remove(this._attachedGroup);
      this._attachedGroup.traverse(function (obj) {
        if (obj.geometry) obj.geometry.dispose();
        if (obj.material) {
          var ms = Array.isArray(obj.material) ? obj.material : [obj.material];
          ms.forEach(function (m) { if (m && m.dispose) m.dispose(); });
        }
      });
      this._attachedGroup = null;
    }
    this._attachedSlug = null;
  };

  Vayelle3DSoles.prototype.detachSole = function (silent) {
    var hadAttached = Boolean(this._attachedGroup);
    this._removeAttachedGroupOnly();
    this._soleMeshes.forEach(function (m) {
      if (!m) return;
      m.visible = (m.userData.vayelleOrigVisible !== undefined) ? m.userData.vayelleOrigVisible : true;
    });
    if (this._environments && this._glbGroup) {
      this._environments.snapStageToModel(this._glbGroup);
    }
    if (!silent && hadAttached) {
      if (typeof this._callbacks.onDetached === 'function') this._callbacks.onDetached();
      if (typeof this._callbacks.onStatus === 'function') this._callbacks.onStatus('Restored original shoe sole.', 'info');
    }
    return hadAttached;
  };

  Vayelle3DSoles.prototype.applySoleColor = function (hex) {
    if (!hex) return;
    this._attachedColorHex = hex;
    if (!this._attachedGroup) return;
    var c = new THREE.Color(String(hex).startsWith('#') ? hex : '#' + hex);
    this._attachedGroup.traverse(function (obj) {
      if (!obj.isMesh || !obj.material) return;
      var mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      mats.forEach(function (m) {
        if (!m || !m.color) return;
        var nm = (m.name || '').toLowerCase();
        if (nm.indexOf('midsole') !== -1 || (!nm && m === mats[0])) {
          m.color.copy(c);
          m.needsUpdate = true;
        }
      });
    });
  };

  Vayelle3DSoles.prototype.applyExplodeOffset = function (explodeFactor) {
    if (!this._attachedGroup || !this._targetAnchor) return;
    var dy = -Math.max(0, Number(explodeFactor) || 0) * Math.max(0.45, this._targetAnchor.length * 0.22);
    this._attachedGroup.position.set(this._targetAnchor.centerX, this._targetAnchor.topY + dy, this._targetAnchor.centerZ);
  };

  global.Vayelle3DSoles = new Vayelle3DSoles();
})(window);
