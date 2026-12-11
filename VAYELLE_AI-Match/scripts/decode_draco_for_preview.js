/* Decode KHR_draco_mesh_compression primitives into plain arrays for local preview generation. */
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const sourcePath = path.resolve('app/static/draco/draco_decoder.js');
const source = fs.readFileSync(sourcePath, 'utf8') + '\nmodule.exports = DracoDecoderModule;';
const context = { module: { exports: {} }, exports: {}, require, __filename: sourcePath, __dirname: path.dirname(sourcePath) };
vm.runInNewContext(source, context, { timeout: 30000 });
const DracoDecoderModule = context.module.exports;

function readGlb(file) {
  const bytes = fs.readFileSync(file);
  if (bytes.toString('ascii', 0, 4) !== 'glTF') throw new Error('Not a GLB file');
  let offset = 12, json = null, bin = null;
  while (offset < bytes.length) {
    const size = bytes.readUInt32LE(offset), type = bytes.readUInt32LE(offset + 4);
    offset += 8;
    const chunk = bytes.subarray(offset, offset + size);
    offset += size;
    if (type === 0x4e4f534a) json = JSON.parse(chunk.toString('utf8').replace(/[\0\s]+$/, ''));
    else if (type === 0x004e4942) bin = chunk;
  }
  if (!json || !bin) throw new Error('GLB JSON/BIN chunk missing');
  return { json, bin };
}

(async () => {
  const input = process.argv[2];
  const output = process.argv[3];
  if (!input || !output) throw new Error('Usage: node decode_draco_for_preview.js input.glb output.json');
  const { json, bin } = readGlb(input);
  const draco = await DracoDecoderModule({ locateFile: f => path.resolve('app/static/draco', f) });
  const decoder = new draco.Decoder();
  const primitives = [];
  for (let meshIndex = 0; meshIndex < (json.meshes || []).length; meshIndex++) {
    const meshDef = json.meshes[meshIndex];
    for (let primitiveIndex = 0; primitiveIndex < (meshDef.primitives || []).length; primitiveIndex++) {
      const prim = meshDef.primitives[primitiveIndex];
      const ext = prim.extensions && prim.extensions.KHR_draco_mesh_compression;
      if (!ext) continue;
      const bv = json.bufferViews[ext.bufferView];
      const start = bv.byteOffset || 0;
      const raw = bin.subarray(start, start + bv.byteLength);
      const db = new draco.DecoderBuffer();
      db.Init(new Int8Array(raw.buffer, raw.byteOffset, raw.byteLength), raw.byteLength);
      const geometry = new draco.Mesh();
      const status = decoder.DecodeBufferToMesh(db, geometry);
      if (!status.ok() || !geometry.ptr) throw new Error(`Decode failed mesh ${meshIndex} primitive ${primitiveIndex}: ${status.error_msg()}`);
      const attrs = {};
      for (const name of ['POSITION', 'NORMAL', 'TEXCOORD_0']) {
        const uid = ext.attributes[name];
        if (uid === undefined) continue;
        const attr = decoder.GetAttributeByUniqueId(geometry, uid);
        if (!attr || !attr.ptr) continue;
        const itemSize = attr.num_components();
        const count = geometry.num_points() * itemSize;
        const ptr = draco._malloc(count * 4);
        decoder.GetAttributeDataArrayForAllPoints(geometry, attr, draco.DT_FLOAT32, count * 4, ptr);
        attrs[name] = Array.from(new Float32Array(draco.HEAPF32.buffer, ptr, count));
        attrs[name + '_itemSize'] = itemSize;
        draco._free(ptr);
      }
      const faceCount = geometry.num_faces();
      const indexCount = faceCount * 3;
      const indexPtr = draco._malloc(indexCount * 4);
      decoder.GetTrianglesUInt32Array(geometry, indexCount * 4, indexPtr);
      const indices = Array.from(new Uint32Array(draco.HEAPU32.buffer, indexPtr, indexCount));
      draco._free(indexPtr);
      primitives.push({
        meshIndex, primitiveIndex, meshName: meshDef.name || `mesh_${meshIndex}`,
        materialIndex: prim.material === undefined ? null : prim.material,
        position: attrs.POSITION || [], normal: attrs.NORMAL || null,
        uv: attrs.TEXCOORD_0 || null, indices,
        positionItemSize: attrs.POSITION_itemSize || 3,
        normalItemSize: attrs.NORMAL_itemSize || 3,
        uvItemSize: attrs.TEXCOORD_0_itemSize || 2
      });
      draco.destroy(geometry); draco.destroy(db);
    }
  }
  draco.destroy(decoder);
  fs.writeFileSync(output, JSON.stringify({ asset: json.asset, nodes: json.nodes, scenes: json.scenes, scene: json.scene, materials: json.materials || [], images: json.images || [], textures: json.textures || [], primitives }));
  console.log(`Decoded ${primitives.length} primitives from ${path.basename(input)} -> ${output}`);
})().catch(err => { console.error(err.stack || err); process.exit(1); });
