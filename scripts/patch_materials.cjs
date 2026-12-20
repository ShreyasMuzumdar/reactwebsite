// Edit material names/colours inside a .glb without rebuilding it.
// usage: node patch_materials.js <file.glb> <json: {"rename": {...}, "colour": {"name": "#rrggbb"}}>
const fs = require('fs');
const [file, spec] = process.argv.slice(2);
const { rename = {}, colour = {} } = JSON.parse(spec);
const b = fs.readFileSync(file);
const len = b.readUInt32LE(12);
const g = JSON.parse(b.slice(20, 20 + len).toString());
const lin = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
for (const m of g.materials || []) {
  if (rename[m.name]) { console.log(`renamed ${m.name} -> ${rename[m.name]}`); m.name = rename[m.name]; }
  if (colour[m.name]) {
    const h = colour[m.name];
    const rgb = [1, 3, 5].map((i) => lin(parseInt(h.slice(i, i + 2), 16) / 255));
    m.pbrMetallicRoughness = m.pbrMetallicRoughness || {};
    const a = (m.pbrMetallicRoughness.baseColorFactor || [1, 1, 1, 1])[3];
    m.pbrMetallicRoughness.baseColorFactor = [...rgb.map((v) => +v.toFixed(5)), a];
    console.log(`coloured ${m.name} ${h}`);
  }
}
let txt = Buffer.from(JSON.stringify(g));
txt = Buffer.concat([txt, Buffer.alloc((4 - (txt.length % 4)) % 4, 0x20)]);
const rest = b.slice(20 + len);
const h = Buffer.alloc(20);
h.writeUInt32LE(0x46546c67, 0); h.writeUInt32LE(2, 4); h.writeUInt32LE(20 + txt.length + rest.length, 8);
h.writeUInt32LE(txt.length, 12); h.writeUInt32LE(0x4e4f534a, 16);
fs.writeFileSync(file, Buffer.concat([h, txt, rest]));