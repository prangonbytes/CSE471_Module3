/**
 * VAYELLE — 3D Viewer Controller
 * Loads a Draco-compressed GLB and applies product-specific per-component colors.
 * Requires Three.js r128 (global THREE), GLTFLoader, DRACOLoader, OrbitControls,
 * shoe_configs.js, and vayelle_customizer_state.js to be loaded first.
 *
 * Usage:
 *   var v = new Vayelle3DViewer(canvasEl, containerEl);
 *   v.load('vayelle-runner', stateColors, onReady);
 *   v.setComponentColor('Main_Body', '#ff0000');
 *   v.dispose();
 */
/* global THREE, VayelleState, vayelleGetConfig */
(function (global) {
  'use strict';

  function Vayelle3DViewer(canvas, container) {
    this.canvas    = canvas;
    this.container = container;
    this._scene    = null;
    this._camera   = null;
    this._renderer = null;
    this._controls = null;
    this._glbGroup = null;
    this._matMap   = {};  // { componentKey: [THREE.Material, ...] }
    this._cfg      = null;
    this._animId   = null;
    this._init();
  }

  Vayelle3DViewer.prototype._init = function () {
    var W = this.container.clientWidth  || 560;
    var H = this.container.clientHeight || 380;

    // Scene
    var scene = new THREE.Scene();
    scene.background = new THREE.Color(0x1a1a2e);
    scene.fog        = new THREE.Fog(0x1a1a2e, 15, 40);
    this._scene = scene;

    // Lighting
    scene.add(new THREE.AmbientLight(0xffffff, 0.6));
    var key = new THREE.DirectionalLight(0xffffff, 0.9);
    key.position.set(5, 8, 5);
    scene.add(key);
    var fill = new THREE.DirectionalLight(0x8899cc, 0.4);
    fill.position.set(-4, 2, -4);
    scene.add(fill);

    // Camera
    var cam = new THREE.PerspectiveCamera(45, W / H, 0.01, 100);
    cam.position.set(3, 2, 5);
    this._camera = cam;

    // Renderer
    var renderer = new THREE.WebGLRenderer({ canvas: this.canvas, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(W, H);
    renderer.outputEncoding = THREE.sRGBEncoding;
    renderer.toneMapping    = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.1;
    this._renderer = renderer;

    // OrbitControls
    if (typeof THREE.OrbitControls !== 'undefined') {
      var ctrl = new THREE.OrbitControls(cam, this.canvas);
      ctrl.enableDamping  = true;
      ctrl.dampingFactor  = 0.08;
      ctrl.autoRotate     = false;
      ctrl.autoRotateSpeed= 1.5;
      ctrl.minDistance    = 1;
      ctrl.maxDistance    = 20;
      this._controls = ctrl;
    }

    // Resize observer
    var self = this;
    if (typeof ResizeObserver !== 'undefined') {
      var ro = new ResizeObserver(function () { self._onResize(); });
      ro.observe(this.container);
      this._ro = ro;
    } else {
      window.addEventListener('resize', function () { self._onResize(); });
    }

    // Start render loop
    this._animate();
  };

  Vayelle3DViewer.prototype._animate = function () {
    var self = this;
    this._animId = requestAnimationFrame(function () { self._animate(); });
    if (this._controls) this._controls.update();
    if (this._renderer && this._scene && this._camera) {
      this._renderer.render(this._scene, this._camera);
    }
  };

  Vayelle3DViewer.prototype._onResize = function () {
    var W = this.container.clientWidth;
    var H = this.container.clientHeight;
    if (!W || !H) return;
    this._camera.aspect = W / H;
    this._camera.updateProjectionMatrix();
    this._renderer.setSize(W, H);
  };

  /**
   * Load a shoe by config ID with optional initial colors.
   * @param {string}   shoeId   - key in VAYELLE_SHOE_CONFIGS
   * @param {object}   colors   - { componentKey: hex, ... }
   * @param {function} onReady  - called when model is loaded
   * @param {function} onError  - called on error
   */
  Vayelle3DViewer.prototype.load = function (shoeId, colors, onReady, onError) {
    var cfg = vayelleGetConfig(shoeId);
    if (!cfg) {
      if (onError) onError(new Error('No config for: ' + shoeId));
      return;
    }
    this._cfg = cfg;
    this._matMap = {};

    // Remove old model
    this._disposeModel();

    // Camera position
    if (cfg.cameraPos) {
      this._camera.position.set(cfg.cameraPos[0], cfg.cameraPos[1], cfg.cameraPos[2]);
    }
    if (cfg.cameraTarget && this._controls) {
      this._controls.target.set(cfg.cameraTarget[0], cfg.cameraTarget[1], cfg.cameraTarget[2]);
      this._controls.update();
    }

    // Build loader
    var loader = (typeof global.createVayelleGLTFLoader === 'function') ? global.createVayelleGLTFLoader() : new THREE.GLTFLoader();
    if (typeof global.createVayelleGLTFLoader !== 'function') {
      if (typeof THREE.DRACOLoader !== 'undefined') {
        var dracoLoader = new THREE.DRACOLoader();
        dracoLoader.setDecoderPath('/static/draco/');
        dracoLoader.preload();
        loader.setDRACOLoader(dracoLoader);
      }
      if (typeof global.MeshoptDecoder !== 'undefined' && typeof loader.setMeshoptDecoder === 'function') {
        loader.setMeshoptDecoder(global.MeshoptDecoder);
      }
    }

    var self = this;
    var startLoad = function () {
      loader.load(
        cfg.modelPath,
        function (gltf) { self._onLoaded(gltf, cfg, colors || {}, onReady); },
        undefined,
        function (err) {
          console.error('[VAYELLE 3D] Load error:', err);
          if (onError) onError(err);
        }
      );
    };
    if (typeof global.whenVayelleDecodersReady === 'function') {
      global.whenVayelleDecodersReady().then(startLoad);
    } else if (typeof global.MeshoptDecoder !== 'undefined' && global.MeshoptDecoder.ready && typeof global.MeshoptDecoder.ready.then === 'function') {
      global.MeshoptDecoder.ready.then(startLoad, startLoad);
    } else {
      startLoad();
    }
  };

  Vayelle3DViewer.prototype._onLoaded = function (gltf, cfg, colors, onReady) {
    var group = gltf.scene;
    this._glbGroup = group;
    this._matMap   = {};

    // Hide shadow planes / unwanted nodes
    var hidden = cfg.hiddenNodes || [];
    group.traverse(function (obj) {
      if (hidden.indexOf(obj.name) !== -1) {
        obj.visible = false;
        return;
      }
    });

    // Clone materials per component; build lookup table
    var compDefs = cfg.components;
    var matMap   = this._matMap;

    group.traverse(function (obj) {
      if (!obj.isMesh) return;
      if (obj.name && obj.name.indexOf('PEEL_OFF_') === 0) {
        obj.userData.vayellePeelOffMesh = true;
        obj.visible = false;
        return;
      }

      Object.keys(compDefs).forEach(function (key) {
        var def = compDefs[key];
        var match = false;

        if (def.identifyBy === 'material') {
          // A component can map to one or more source material names.
          var materialNames = Array.isArray(def.matchNames) && def.matchNames.length ? def.matchNames : [key];
          // Single-material mesh or multi-material mesh
          if (Array.isArray(obj.material)) {
            obj.material.forEach(function (m, i) {
              if (m && materialNames.indexOf(m.name) !== -1) {
                var cloned = m.clone();
                obj.material[i] = cloned;
                if (!matMap[key]) matMap[key] = [];
                matMap[key].push(cloned);
                match = true;
              }
            });
          } else if (obj.material && materialNames.indexOf(obj.material.name) !== -1) {
            var cloned = obj.material.clone();
            obj.material = cloned;
            if (!matMap[key]) matMap[key] = [];
            matMap[key].push(cloned);
            match = true;
          }
        } else if (def.identifyBy === 'node') {
          if (obj.name === key) {
            var mats = Array.isArray(obj.material) ? obj.material : [obj.material];
            mats.forEach(function (m, i) {
              if (!m) return;
              var cloned = m.clone();
              if (Array.isArray(obj.material)) obj.material[i] = cloned;
              else obj.material = cloned;
              if (!matMap[key]) matMap[key] = [];
              matMap[key].push(cloned);
            });
            match = true;
          }
        }
      });
    });

    // Apply initial colors
    var self = this;
    Object.keys(compDefs).forEach(function (key) {
      var hex = colors[key] || compDefs[key].default;
      if (hex) self._applyColor(key, hex);
    });

    // Center & scale model
    var box    = new THREE.Box3().setFromObject(group);
    var center = box.getCenter(new THREE.Vector3());
    var size   = box.getSize(new THREE.Vector3());
    var maxDim = Math.max(size.x, size.y, size.z);
    var scale  = 2.5 / maxDim;
    group.scale.setScalar(scale);
    group.position.sub(center.multiplyScalar(scale));

    this._scene.add(group);
    if (onReady) onReady(group, matMap);
  };

  /**
   * Update a single component's color live.
   */
  Vayelle3DViewer.prototype.setComponentColor = function (key, hex) {
    this._applyColor(key, hex);
  };

  Vayelle3DViewer.prototype._applyColor = function (key, hex) {
    var mats = this._matMap[key];
    if (!mats || !mats.length) return;
    var color = new THREE.Color(hex);
    mats.forEach(function (m) {
      m.color.set(color);
      m.needsUpdate = true;
    });
  };

  /**
   * Reset all components to config defaults.
   */
  Vayelle3DViewer.prototype.resetColors = function () {
    if (!this._cfg) return;
    var self = this;
    var defs = this._cfg.components;
    Object.keys(defs).forEach(function (k) {
      if (defs[k].default) self._applyColor(k, defs[k].default);
    });
  };

  /**
   * Toggle wireframe across the whole model.
   */
  Vayelle3DViewer.prototype.setWireframe = function (on) {
    if (!this._glbGroup) return;
    this._glbGroup.traverse(function (o) {
      if (!o.isMesh) return;
      var mats = Array.isArray(o.material) ? o.material : [o.material];
      mats.forEach(function (m) { if (m) m.wireframe = on; });
    });
  };

  /**
   * Toggle auto-rotate.
   */
  Vayelle3DViewer.prototype.setAutoRotate = function (on) {
    if (this._controls) this._controls.autoRotate = on;
  };

  /**
   * Reset camera to config defaults.
   */
  Vayelle3DViewer.prototype.resetCamera = function () {
    if (!this._cfg) return;
    var cp = this._cfg.cameraPos   || [3, 2, 5];
    var ct = this._cfg.cameraTarget|| [0, 0, 0];
    this._camera.position.set(cp[0], cp[1], cp[2]);
    if (this._controls) {
      this._controls.target.set(ct[0], ct[1], ct[2]);
      this._controls.update();
    }
  };

  /**
   * Remove the loaded model from the scene and free GPU memory.
   */
  Vayelle3DViewer.prototype._disposeModel = function () {
    if (!this._glbGroup) return;
    var scene = this._scene;
    this._glbGroup.traverse(function (obj) {
      if (!obj.isMesh) return;
      if (obj.geometry) obj.geometry.dispose();
      var mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      mats.forEach(function (m) {
        if (!m) return;
        Object.keys(m).forEach(function (k) {
          var v = m[k];
          if (v && typeof v.dispose === 'function') v.dispose();
        });
        m.dispose();
      });
    });
    scene.remove(this._glbGroup);
    this._glbGroup = null;
    this._matMap   = {};
  };

  /**
   * Full teardown — call when navigating away.
   */
  Vayelle3DViewer.prototype.dispose = function () {
    if (this._animId) cancelAnimationFrame(this._animId);
    if (this._ro) this._ro.disconnect();
    this._disposeModel();
    if (this._controls) this._controls.dispose();
    if (this._renderer) this._renderer.dispose();
  };

  global.Vayelle3DViewer = Vayelle3DViewer;

})(window);
