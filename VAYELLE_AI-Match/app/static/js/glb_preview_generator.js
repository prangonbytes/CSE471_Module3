/* VAYELLE browser-side GLB preview renderer.
 * Generates six real PNG views from the exact model selected in the Manager Portal.
 * This avoids requiring a separate server-side WebGL/Chromium installation.
 */
(function (global) {
  'use strict';

  const SIZE = { width: 900, height: 700 };
  const DIRECTIONS = {
    three_quarter: { direction: [3, 2, 4], up: [0, 1, 0] },
    side:           { direction: [0, 0.18, 1], up: [0, 1, 0] },
    front:          { direction: [1, 0.12, 0], up: [0, 1, 0] },
    rear:           { direction: [-1, 0.12, 0], up: [0, 1, 0] },
    top:            { direction: [0, 1, 0.001], up: [0, 0, -1] },
    bottom:         { direction: [0, -1, 0.001], up: [0, 0, 1] }
  };

  function toBlob(canvas) {
    return new Promise((resolve, reject) => {
      canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error('The browser could not export a preview PNG.')), 'image/png');
    });
  }

  function disposeScene(scene) {
    if (!scene) return;
    scene.traverse(node => {
      if (node.geometry) node.geometry.dispose();
      if (node.material) {
        const materials = Array.isArray(node.material) ? node.material : [node.material];
        materials.forEach(material => {
          if (!material) return;
          ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'emissiveMap'].forEach(key => {
            if (material[key] && material[key].dispose) material[key].dispose();
          });
          if (material.dispose) material.dispose();
        });
      }
    });
  }

  function suggestCategory(meshName, materialName) {
    const combined = `${meshName || ''} ${materialName || ''}`.toLowerCase();
    if (/(outsole|sole|bottom)/.test(combined) && !/insole|midsole/.test(combined)) return 'sole';
    if (/midsole/.test(combined)) return 'midsole';
    if (/heel/.test(combined)) return 'heel';
    if (/(lace|shoelace|eyelet|hook|ring)/.test(combined)) return 'laces';
    if (/(tongue|flap)/.test(combined)) return 'tongue';
    if (/(strap|buckle|chain)/.test(combined)) return 'straps';
    if (/(upper|body|vamp|quarter|shoe|leather|fabric|canvas|mesh)/.test(combined)) return 'upper';
    return 'other';
  }

  function extractComponents(model) {
    const items = [];
    const seen = new Set();
    let idx = 0;
    model.traverse(node => {
      if (!node.isMesh) return;
      const meshName = (node.name || `Mesh_${idx}`).trim();
      const mats = Array.isArray(node.material) ? node.material : [node.material];
      mats.forEach((mat, mIdx) => {
        const matName = (mat && mat.name ? mat.name : `${meshName}_mat_${mIdx}`).trim();
        const key = `${meshName}::${matName}`;
        if (seen.has(key)) return;
        seen.add(key);
        items.push({
          id: `comp_${idx}_${mIdx}`,
          meshName,
          materialName: matName,
          hasExplicitMaterialName: Boolean(mat && mat.name),
          suggestedCategory: suggestCategory(meshName, matName),
        });
      });
      idx += 1;
    });
    return items;
  }

  async function parseGLBFile(file) {
    if (!global.THREE || !global.THREE.GLTFLoader) {
      throw new Error('Three.js or GLTFLoader did not load. Refresh the Manager Portal and try again.');
    }
    if (!file || !/\.glb$/i.test(file.name)) {
      throw new Error('Please select a .glb file.');
    }
    if (file.size > 50 * 1024 * 1024) {
      throw new Error('The GLB file must be 50 MB or smaller.');
    }

    const bytes = await file.arrayBuffer();
    if (bytes.byteLength < 20) throw new Error('The GLB file is empty or incomplete.');
    const header = new DataView(bytes);
    if (header.getUint32(0, true) !== 0x46546c67 || header.getUint32(4, true) !== 2 || header.getUint32(8, true) !== bytes.byteLength) {
      throw new Error('Invalid GLB v2 file. Check that the uploaded file is a valid binary GLB.');
    }

    const loader = (typeof global.createVayelleGLTFLoader === 'function') ? global.createVayelleGLTFLoader() : new THREE.GLTFLoader();
    let draco = null;
    if (typeof global.createVayelleGLTFLoader !== 'function') {
      if (THREE.DRACOLoader) {
        draco = new THREE.DRACOLoader();
        draco.setDecoderPath('/static/draco/');
        draco.preload();
        loader.setDRACOLoader(draco);
      }
      if (typeof global.MeshoptDecoder !== 'undefined' && typeof loader.setMeshoptDecoder === 'function') {
        loader.setMeshoptDecoder(global.MeshoptDecoder);
      }
    }
    try {
      if (typeof global.whenVayelleDecodersReady === 'function') {
        await global.whenVayelleDecodersReady();
      } else if (typeof global.MeshoptDecoder !== 'undefined' && global.MeshoptDecoder.ready && typeof global.MeshoptDecoder.ready.then === 'function') {
        await global.MeshoptDecoder.ready.catch(() => null);
      }
      const gltf = await new Promise((resolve, reject) => {
        loader.parse(bytes, window.location.origin + '/static/', resolve, error => reject(error || new Error('The GLB model could not be parsed.')));
      });
      return { gltf, draco };
    } catch (error) {
      if (draco) draco.dispose();
      throw error;
    }
  }

  async function inspect(file) {
    const { gltf, draco } = await parseGLBFile(file);
    try {
      const model = gltf.scene;
      if (!model) throw new Error('The GLB does not contain a scene.');
      const box = new THREE.Box3().setFromObject(model);
      if (box.isEmpty()) throw new Error('The GLB contains no visible 3D geometry.');
      return { components: extractComponents(model) };
    } finally {
      if (draco) draco.dispose();
      disposeScene(gltf.scene);
    }
  }

  async function generate(file) {
    const { gltf, draco } = await parseGLBFile(file);
    const model = gltf.scene;
    if (!model) {
      if (draco) draco.dispose();
      throw new Error('The GLB does not contain a scene.');
    }

    const box = new THREE.Box3().setFromObject(model);
    if (box.isEmpty()) {
      if (draco) draco.dispose();
      disposeScene(model);
      throw new Error('The GLB contains no visible 3D geometry.');
    }
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const maxDimension = Math.max(size.x, size.y, size.z);
    if (!Number.isFinite(maxDimension) || maxDimension <= 0) throw new Error('The GLB model has empty geometry.');

    const wrapper = new THREE.Group();
    wrapper.add(model);
    model.position.sub(center);
    const normalizedBox = new THREE.Box3().setFromObject(wrapper);
    const normalizedSize = normalizedBox.getSize(new THREE.Vector3());
    const normalizedCenter = normalizedBox.getCenter(new THREE.Vector3());
    wrapper.position.sub(normalizedCenter);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#f4f2ed');
    scene.add(wrapper);
    scene.add(new THREE.HemisphereLight(0xffffff, 0xbab5aa, 1.35));
    const key = new THREE.DirectionalLight(0xffffff, 2.25);
    key.position.set(4, 7, 6);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0xdbe7f2, 0.9);
    fill.position.set(-5, 2, -4);
    scene.add(fill);
    const rim = new THREE.DirectionalLight(0xffe7c1, 0.65);
    rim.position.set(0, 5, -6);
    scene.add(rim);

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, preserveDrawingBuffer: true });
    } catch (error) {
      disposeScene(scene);
      throw new Error('WebGL is unavailable in this browser. Enable hardware acceleration or use a browser with WebGL support.');
    }
    renderer.setSize(SIZE.width, SIZE.height, false);
    renderer.setPixelRatio(1);
    renderer.setClearColor('#f4f2ed', 1);
    if ('outputEncoding' in renderer) renderer.outputEncoding = THREE.sRGBEncoding;
    if ('toneMapping' in renderer) renderer.toneMapping = THREE.ACESFilmicToneMapping;
    if ('toneMappingExposure' in renderer) renderer.toneMappingExposure = 1.08;

    const camera = new THREE.PerspectiveCamera(34, SIZE.width / SIZE.height, 0.001, Math.max(1000, maxDimension * 20));
    const target = new THREE.Vector3(0, 0, 0);
    const distance = Math.max(normalizedSize.x, normalizedSize.y, normalizedSize.z) * 2.65;
    const previews = {};

    try {
      for (const [keyName, view] of Object.entries(DIRECTIONS)) {
        const dir = new THREE.Vector3(...view.direction).normalize();
        camera.up.set(...view.up).normalize();
        camera.position.copy(target).add(dir.multiplyScalar(distance));
        camera.lookAt(target);
        camera.updateProjectionMatrix();
        renderer.render(scene, camera);
        previews[keyName] = await toBlob(renderer.domElement);
      }
    } finally {
      renderer.dispose();
      renderer.forceContextLoss?.();
      if (draco) draco.dispose();
      disposeScene(scene);
    }
    return previews;
  }

  global.VAYELLEPreviewGenerator = { generate, inspect };
})(window);
