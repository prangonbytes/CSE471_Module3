/**
 * VAYELLE — Luxury 3D Studio Environments & Display Stage
 *
 * Manages 4 curated photography environments (Clean Atelier, Dark Luxury,
 * Soft Daylight, Minimal Product), lazy PMREM studio lighting maps,
 * 3-point key/fill/rim light balance, and an elevated architectural display plinth.
 */
/* global THREE */
(function (global) {
  'use strict';

  var PRESETS = [
    {
      id: 'clean_atelier',
      name: 'Clean Atelier',
      kicker: 'Warm Ivory · Signature',
      isDark: false,
      swatch: 'linear-gradient(135deg, #FAFAF8 0%, #E7E4DC 60%, #D4AF37 100%)',
      bgHex: 0xF5F4F0,
      fogHex: 0xF5F4F0,
      exposure: 1.08,
      hemiSky: 0xFDFBF7,
      hemiGround: 0xD8D4CB,
      hemiIntensity: 0.46,
      keyColor: 0xFFF9F0,
      keyIntensity: 1.15,
      fillColor: 0xCBD9F0,
      fillIntensity: 0.56,
      rimColor: 0xFFE7C6,
      rimIntensity: 0.68,
      plinthColor: 0xEAE7DF,
      plinthRimColor: 0xC9B171,
      floorColor: 0xE7E4DC,
      shadowOpacity: 0.20,
      envBase: 0x2A2C33,
      envTop: [2.3, 2.25, 2.12],
      envKey: [2.05, 1.90, 1.65],
      envFill: [1.32, 1.48, 1.82],
      envRim: [2.10, 1.95, 1.72]
    },
    {
      id: 'dark_luxury',
      name: 'Dark Luxury',
      kicker: 'Obsidian · Editorial',
      isDark: true,
      swatch: 'linear-gradient(135deg, #1E222D 0%, #101218 65%, #D4AF37 100%)',
      bgHex: 0x13161D,
      fogHex: 0x13161D,
      exposure: 1.12,
      hemiSky: 0xB8C4D8,
      hemiGround: 0x161922,
      hemiIntensity: 0.36,
      keyColor: 0xFFF5E6,
      keyIntensity: 1.28,
      fillColor: 0x8EA6CC,
      fillIntensity: 0.48,
      rimColor: 0xF2D399,
      rimIntensity: 0.92,
      plinthColor: 0x1C2029,
      plinthRimColor: 0xD4AF37,
      floorColor: 0x0E1016,
      shadowOpacity: 0.44,
      envBase: 0x12151C,
      envTop: [1.9, 1.85, 1.78],
      envKey: [2.35, 2.10, 1.75],
      envFill: [0.95, 1.15, 1.55],
      envRim: [2.45, 2.05, 1.50]
    },
    {
      id: 'soft_daylight',
      name: 'Soft Daylight',
      kicker: 'Cool Alabaster · Natural',
      isDark: false,
      swatch: 'linear-gradient(135deg, #F3F6FA 0%, #DDE5EE 65%, #747966 100%)',
      bgHex: 0xEEF2F6,
      fogHex: 0xEEF2F6,
      exposure: 1.10,
      hemiSky: 0xFFFFFF,
      hemiGround: 0xCDD6E0,
      hemiIntensity: 0.58,
      keyColor: 0xFFFDF8,
      keyIntensity: 1.05,
      fillColor: 0xDCE8F8,
      fillIntensity: 0.72,
      rimColor: 0xFFFFFF,
      rimIntensity: 0.55,
      plinthColor: 0xE6EBF0,
      plinthRimColor: 0x9CA3AF,
      floorColor: 0xE0E5EC,
      shadowOpacity: 0.16,
      envBase: 0x353D49,
      envTop: [2.5, 2.55, 2.6],
      envKey: [1.9, 1.92, 1.95],
      envFill: [1.7, 1.82, 2.05],
      envRim: [1.8, 1.85, 1.95]
    },
    {
      id: 'minimal_product',
      name: 'Minimal Product',
      kicker: 'Gallery Crisp · Catalog',
      isDark: false,
      swatch: 'linear-gradient(135deg, #FFFFFF 0%, #F1F5F9 65%, #0F172A 100%)',
      bgHex: 0xFAFAFA,
      fogHex: 0xFAFAFA,
      exposure: 1.04,
      hemiSky: 0xFFFFFF,
      hemiGround: 0xE5E7EB,
      hemiIntensity: 0.52,
      keyColor: 0xFFFFFF,
      keyIntensity: 1.18,
      fillColor: 0xE2E8F0,
      fillIntensity: 0.62,
      rimColor: 0xFFF8EC,
      rimIntensity: 0.60,
      plinthColor: 0xF3F4F6,
      plinthRimColor: 0xCBD5E1,
      floorColor: 0xF4F4F5,
      shadowOpacity: 0.15,
      envBase: 0x3A3D42,
      envTop: [2.4, 2.4, 2.4],
      envKey: [2.0, 2.0, 2.0],
      envFill: [1.5, 1.55, 1.65],
      envRim: [1.8, 1.8, 1.8]
    }
  ];

  function ignoreTree(obj) {
    if (!obj) return;
    obj.traverse(function (node) {
      node.userData = node.userData || {};
      node.userData.vayelleAssemblyIgnore = true;
    });
  }

  function Vayelle3DEnvironments() {
    this._scene = null;
    this._renderer = null;
    this._container = null;
    this._currentId = 'clean_atelier';
    this._envCache = {};
    this._lights = {};
    this._stageGroup = null;
    this._plinthTopMat = null;
    this._plinthRingMat = null;
    this._floorMat = null;
    this._shadowMat = null;
    this._onChange = null;
  }

  Vayelle3DEnvironments.prototype.getPresets = function () {
    return PRESETS.slice();
  };

  Vayelle3DEnvironments.prototype.getCurrentId = function () {
    return this._currentId;
  };

  Vayelle3DEnvironments.prototype.init = function (opts) {
    opts = opts || {};
    this._scene = opts.scene;
    this._renderer = opts.renderer;
    this._container = opts.container || null;
    this._onChange = opts.onChange || null;
    this._buildLighting();
    this._buildStage();
    this.setEnvironment(opts.initialPreset || 'clean_atelier', true);
    return this;
  };

  Vayelle3DEnvironments.prototype._buildLighting = function () {
    if (!this._scene || typeof THREE === 'undefined') return;
    var scene = this._scene;

    var hemi = new THREE.HemisphereLight(0xFDFBF7, 0xD8D4CB, 0.46);
    scene.add(hemi);

    var key = new THREE.DirectionalLight(0xFFF9F0, 1.15);
    key.position.set(4.5, 7.5, 5.0);
    key.castShadow = true;
    key.shadow.mapSize.set(1024, 1024);
    key.shadow.camera.near = 0.8;
    key.shadow.camera.far = 22.0;
    key.shadow.camera.left = -3.4;
    key.shadow.camera.right = 3.4;
    key.shadow.camera.top = 3.4;
    key.shadow.camera.bottom = -3.4;
    key.shadow.bias = -0.0005;
    key.shadow.normalBias = 0.02;
    scene.add(key);

    var fill = new THREE.DirectionalLight(0xCBD9F0, 0.56);
    fill.position.set(-4.5, 3.0, 2.5);
    scene.add(fill);

    var rim = new THREE.DirectionalLight(0xFFE7C6, 0.68);
    rim.position.set(-2.5, 4.5, -5.0);
    scene.add(rim);

    this._lights = { hemi: hemi, key: key, fill: fill, rim: rim };
  };

  Vayelle3DEnvironments.prototype._buildStage = function () {
    if (!this._scene || typeof THREE === 'undefined') return;
    var stage = new THREE.Group();
    stage.name = 'VAYELLE_DISPLAY_STAGE';

    this._floorMat = new THREE.MeshStandardMaterial({
      color: 0xE7E4DC,
      roughness: 0.94,
      metalness: 0.02
    });
    var floor = new THREE.Mesh(new THREE.CircleGeometry(14, 64), this._floorMat);
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = -0.068;
    floor.receiveShadow = true;
    stage.add(floor);

    // Subtle luxury atelier pedestal disc (upper surface sits at local y = 0)
    this._plinthTopMat = new THREE.MeshStandardMaterial({
      color: 0xEAE7DF,
      roughness: 0.72,
      metalness: 0.08
    });
    var plinthDeck = new THREE.Mesh(new THREE.CylinderGeometry(1.52, 1.58, 0.056, 64), this._plinthTopMat);
    plinthDeck.position.y = -0.030;
    plinthDeck.receiveShadow = true;
    plinthDeck.castShadow = false;
    stage.add(plinthDeck);

    // Restrained brushed metallic hairline bevel trim around plinth
    this._plinthRingMat = new THREE.MeshStandardMaterial({
      color: 0xC9B171,
      roughness: 0.34,
      metalness: 0.65
    });
    var ring = new THREE.Mesh(new THREE.TorusGeometry(1.525, 0.0085, 12, 80), this._plinthRingMat);
    ring.rotation.x = Math.PI / 2;
    ring.position.y = -0.004;
    stage.add(ring);

    // Soft contact shadow plane directly above plinth top
    this._shadowMat = new THREE.ShadowMaterial({ opacity: 0.20 });
    var shadowCatcher = new THREE.Mesh(new THREE.CircleGeometry(1.50, 48), this._shadowMat);
    shadowCatcher.rotation.x = -Math.PI / 2;
    shadowCatcher.position.y = 0.001;
    shadowCatcher.receiveShadow = true;
    stage.add(shadowCatcher);

    stage.position.y = -0.65;
    ignoreTree(stage);
    this._scene.add(stage);
    this._stageGroup = stage;
  };

  Vayelle3DEnvironments.prototype.snapStageToModel = function (group) {
    if (!group || !this._stageGroup || typeof THREE === 'undefined') return;
    group.updateMatrixWorld(true);
    var box = new THREE.Box3().setFromObject(group);
    if (box.isEmpty()) return;
    var size = box.getSize(new THREE.Vector3());
    var center = box.getCenter(new THREE.Vector3());
    var horizRadius = Math.max(1.15, Math.max(size.x, size.z) * 0.72);
    var scaleFactor = horizRadius / 1.52;
    this._stageGroup.scale.set(scaleFactor, 1, scaleFactor);
    this._stageGroup.position.set(center.x, box.min.y - 0.004, center.z);
  };

  Vayelle3DEnvironments.prototype._getEnvTexture = function (preset) {
    if (this._envCache[preset.id]) return this._envCache[preset.id];
    if (!this._renderer || typeof THREE.PMREMGenerator === 'undefined') return null;
    try {
      var pmrem = new THREE.PMREMGenerator(this._renderer);
      pmrem.compileEquirectangularShader();
      var envScene = new THREE.Scene();
      envScene.background = new THREE.Color(preset.envBase);

      var addPanel = function (w, h, pos, col) {
        var m = new THREE.Mesh(
          new THREE.PlaneGeometry(w, h),
          new THREE.MeshBasicMaterial({ color: new THREE.Color(col[0], col[1], col[2]), side: THREE.DoubleSide })
        );
        m.position.set(pos[0], pos[1], pos[2]);
        m.lookAt(0, 0, 0);
        envScene.add(m);
      };

      addPanel(16, 16, [0, 9, 0], preset.envTop);
      addPanel(10, 8, [8, 3.8, 5], preset.envKey);
      addPanel(10, 8, [-8, 2.5, 3], preset.envFill);
      addPanel(12, 5, [0, 4.5, -8], preset.envRim);

      var bounce = new THREE.Mesh(
        new THREE.PlaneGeometry(18, 18),
        new THREE.MeshBasicMaterial({ color: preset.isDark ? new THREE.Color(0.14, 0.15, 0.18) : new THREE.Color(0.42, 0.40, 0.37), side: THREE.DoubleSide })
      );
      bounce.position.set(0, -5.5, 0);
      bounce.rotation.x = -Math.PI / 2;
      envScene.add(bounce);

      var rt = pmrem.fromScene(envScene, 0.04);
      pmrem.dispose();
      this._envCache[preset.id] = rt.texture;
      return rt.texture;
    } catch (err) {
      console.warn('[VAYELLE Environments] PMREM env build failed:', err);
      return null;
    }
  };

  Vayelle3DEnvironments.prototype.setEnvironment = function (presetId, silent) {
    var preset = PRESETS.find(function (p) { return p.id === presetId; }) || PRESETS[0];
    this._currentId = preset.id;

    if (this._scene) {
      this._scene.background = new THREE.Color(preset.bgHex);
      if (this._scene.fog) {
        this._scene.fog.color.setHex(preset.fogHex);
      } else {
        this._scene.fog = new THREE.Fog(preset.fogHex, 18, 48);
      }
      var envTex = this._getEnvTexture(preset);
      if (envTex) this._scene.environment = envTex;
    }

    if (this._renderer) {
      this._renderer.toneMappingExposure = preset.exposure;
    }

    if (this._lights.hemi) {
      this._lights.hemi.color.setHex(preset.hemiSky);
      this._lights.hemi.groundColor.setHex(preset.hemiGround);
      this._lights.hemi.intensity = preset.hemiIntensity;
    }
    if (this._lights.key) {
      this._lights.key.color.setHex(preset.keyColor);
      this._lights.key.intensity = preset.keyIntensity;
    }
    if (this._lights.fill) {
      this._lights.fill.color.setHex(preset.fillColor);
      this._lights.fill.intensity = preset.fillIntensity;
    }
    if (this._lights.rim) {
      this._lights.rim.color.setHex(preset.rimColor);
      this._lights.rim.intensity = preset.rimIntensity;
    }

    if (this._plinthTopMat) {
      this._plinthTopMat.color.setHex(preset.plinthColor);
      this._plinthTopMat.envMapIntensity = preset.isDark ? 0.45 : 0.85;
      this._plinthTopMat.needsUpdate = true;
    }
    if (this._plinthRingMat) {
      this._plinthRingMat.color.setHex(preset.plinthRimColor);
      this._plinthRingMat.needsUpdate = true;
    }
    if (this._floorMat) {
      this._floorMat.color.setHex(preset.floorColor);
      this._floorMat.envMapIntensity = preset.isDark ? 0.12 : 0.90;
      this._floorMat.needsUpdate = true;
    }
    if (this._shadowMat) {
      this._shadowMat.opacity = preset.shadowOpacity;
      this._shadowMat.needsUpdate = true;
    }

    if (this._container) {
      this._container.classList.toggle('is-dark-studio', Boolean(preset.isDark));
      this._container.setAttribute('data-env', preset.id);
    }

    if (!silent && typeof this._onChange === 'function') {
      this._onChange(preset);
    }
    return preset;
  };

  global.Vayelle3DEnvironments = new Vayelle3DEnvironments();
})(window);
