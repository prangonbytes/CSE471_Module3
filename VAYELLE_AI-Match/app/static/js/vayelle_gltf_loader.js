/**
 * Shared GLTFLoader factory for VAYELLE Studio, Viewer, and Manager Portal.
 * Configures both DRACOLoader and MeshoptDecoder without breaking non-compressed GLBs.
 */
(function (global) {
  'use strict';

  function createVayelleGLTFLoader() {
    var loader = new THREE.GLTFLoader();
    if (typeof THREE.DRACOLoader !== 'undefined') {
      var draco = new THREE.DRACOLoader();
      draco.setDecoderPath('/static/draco/');
      draco.preload();
      loader.setDRACOLoader(draco);
    }
    if (typeof global.MeshoptDecoder !== 'undefined' && typeof loader.setMeshoptDecoder === 'function') {
      loader.setMeshoptDecoder(global.MeshoptDecoder);
    }
    return loader;
  }

  function whenVayelleDecodersReady() {
    if (typeof global.MeshoptDecoder !== 'undefined' && global.MeshoptDecoder.ready && typeof global.MeshoptDecoder.ready.then === 'function') {
      var timeoutPromise = new Promise(function (resolve) {
        setTimeout(resolve, 1500);
      });
      return Promise.race([
        global.MeshoptDecoder.ready.catch(function () { return null; }),
        timeoutPromise
      ]);
    }
    return Promise.resolve();
  }

  global.createVayelleGLTFLoader = createVayelleGLTFLoader;
  global.whenVayelleDecodersReady = whenVayelleDecodersReady;
})(typeof window !== 'undefined' ? window : globalThis);
