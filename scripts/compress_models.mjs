// Re-save .glb models with Draco, the compression the FTC robots already use (the site bundles its decoder).
// 14 bits per axis for StretchBot; 12 for the rovers, which keeps a 1.2 m rover within about 0.15 mm. Needs @gltf-transform/core, /extensions, /functions, draco3dgltf,
// meshoptimizer. Usage: node compress_models.mjs <in folder> <out folder> Name [Name ...]
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS, KHRDracoMeshCompression } from '@gltf-transform/extensions';
import { dequantize } from '@gltf-transform/functions';
import draco3d from 'draco3dgltf';
import { MeshoptDecoder } from 'meshoptimizer';
import fs from 'fs';
await MeshoptDecoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'draco3d.decoder': await draco3d.createDecoderModule(), 'draco3d.encoder': await draco3d.createEncoderModule(), 'meshopt.decoder': MeshoptDecoder });
const [IN, OUT, ...names] = process.argv.slice(2);
for (const n of names) {
  const doc = await io.read(`${IN}/${n}.glb`);
  await doc.transform(dequantize());
  for (const e of doc.getRoot().listExtensionsUsed()) if (/meshopt|quantization/i.test(e.extensionName)) e.dispose();
  doc.createExtension(KHRDracoMeshCompression).setRequired(true).setEncoderOptions({ method: KHRDracoMeshCompression.EncoderMethod.EDGEBREAKER, encodeSpeed: 0, decodeSpeed: 5, quantizationBits: /^Watney/.test(n) ? { POSITION: 12, NORMAL: 8 } : { POSITION: 14, NORMAL: 9 } });
  await io.write(`${OUT}/${n}.glb`, doc);
  console.log(n, (fs.statSync(`${IN}/${n}.glb`).size / 1e6).toFixed(2), '->', (fs.statSync(`${OUT}/${n}.glb`).size / 1e6).toFixed(2), 'MB');
}
