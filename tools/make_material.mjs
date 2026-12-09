// Rem's shirt material: a clone of her coat material (Deadlock's pbr.vfx with the NPR settings) whose
// colour slots point at the I<3NY texture and whose normal/AO slots use Deadlock's neutral defaults
// (the coat's maps are laid out for the coat's UVs). RED2 and INSG are copied from the coat unchanged.
//
// node make_material.mjs <coat.vmat_c> <coat DATA as KV3 text> <shirt.rgba> <width> <height> <out dir>
// Writes <out>/models/heroes_wip/familiar/materials/familiar_nyshirt.vmat_c and _color_png.vtex_c.
import fs from 'node:fs';
import path from 'node:path';
import { parseKV3Text } from '../../../truejectiles/src/kv3text.js';
import { encodeKV3, collectFlaggedStrings, Flag, resource, double } from '../../../truejectiles/src/kv3.js';
import { resourceId } from '../../../truejectiles/src/vpcf.js';
import { encodeVtex } from '../../../truejectiles/src/vtex.js';

const [coatPath, dataText, rgbaPath, W, H, outDir] = process.argv.slice(2);
const DIR = 'models/heroes_wip/familiar/materials';
const MAT = `${DIR}/familiar_nyshirt.vmat`, TEX = `${DIR}/familiar_nyshirt_color_png.vtex`;
const SLOTS = {
  g_tColor: TEX,
  g_tNprTransmissiveColor: TEX,
  g_tAmbientOcclusion: 'materials/default/default_ao_tga_559f1ac6.vtex',
  g_tNormalRoughness: 'materials/default/default_normal_tga_7be61377.vtex',
};

// blocks of the coat material
const coat = fs.readFileSync(coatPath);
const dv = new DataView(coat.buffer, coat.byteOffset, coat.byteLength);
const blocks = {};
for (let i = 0, n = dv.getUint32(12, true); i < n; i++) {
  const e = 16 + 12 * i, tag = coat.subarray(e, e + 4).toString('latin1');
  const at = e + 4 + dv.getUint32(e + 4, true), size = dv.getUint32(e + 8, true);
  blocks[tag] = coat.subarray(at, at + size);
}

const { value } = parseKV3Text(fs.readFileSync(dataText, 'utf8').replace(/^[^]*?(?=<!--)/, ''));
value.m_materialName = MAT;
const seen = new Set();
for (const p of value.m_textureParams) {
  if (SLOTS[p.m_name]) { p.m_pValue = resource(SLOTS[p.m_name]); seen.add(p.m_name); }
}
// the NPR outline: the coat's is a dusty red, which shows wherever the shirt folds through itself; use the
// shirt's own off-white so those spots blend in
for (const p of value.m_vectorParams) {
  if (p.m_name === 'g_vSolidOutlineTint') p.m_value = [0.94, 0.93, 0.91, 1.0].map(double);
}
if (seen.size !== Object.keys(SLOTS).length) throw new Error('missing texture slots: ' + Object.keys(SLOTS).filter((k) => !seen.has(k)));

function rerl(names) {
  const enc = new TextEncoder(), strs = names.map((s) => enc.encode(s));
  const out = new Uint8Array(12 + 16 * names.length + strs.reduce((a, s) => a + s.length + 1, 0));
  const v = new DataView(out.buffer);
  v.setUint32(0, 12, true); v.setUint32(4, names.length, true);
  let sp = 12 + 16 * names.length;
  names.forEach((nm, i) => {
    const e = 12 + 16 * i;
    v.setBigUint64(e, resourceId(nm), true); v.setUint32(e + 8, sp - (e + 8), true);
    out.set(strs[i], sp); sp += strs[i].length + 1;
  });
  return out;
}
const names = [...collectFlaggedStrings(value, Flag.RESOURCE)].sort();
const parts = [['RERL', rerl(names)], ['RED2', blocks.RED2], ['DATA', encodeKV3(value, { format: 'generic' })], ['INSG', blocks.INSG]];

let pos = 16 + 12 * parts.length;
const placed = parts.map(([tag, bytes], i) => { if (i > 0) pos = (pos + 15) & ~15; const at = pos; pos += bytes.length; return { tag, bytes, at }; });
const out = new Uint8Array(pos), ov = new DataView(out.buffer);
ov.setUint32(0, pos, true); ov.setUint16(4, 12, true); ov.setUint16(6, 1, true); ov.setUint32(8, 8, true); ov.setUint32(12, parts.length, true);
placed.forEach(({ tag, bytes, at }, i) => {
  const e = 16 + 12 * i;
  for (let k = 0; k < 4; k++) out[e + k] = tag.charCodeAt(k);
  ov.setUint32(e + 4, at - (e + 4), true); ov.setUint32(e + 8, bytes.length, true); out.set(bytes, at);
});

const write = (rel, bytes) => { const f = path.join(outDir, rel); fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(f, bytes); console.log('wrote', rel, bytes.length); };
write(MAT + '_c', out);
write(TEX + '_c', encodeVtex(new Uint8Array(fs.readFileSync(rgbaPath)), +W, +H));
console.log('refs', names);
