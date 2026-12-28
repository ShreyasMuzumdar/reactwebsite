// One self-contained .html per robot: double-click to open, no server and no internet needed.
// Usage: node scripts/build-standalone.mjs <output folder> <robot id> [<robot id> ...]
// Packs in the page's code and styles, the robot's .glb, the Draco decoder, the lighting image and the fonts. Robots with a
// physics demo (the FTC ones) aren't supported: their physics engine is left out.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { build } from 'vite';
import react from '@vitejs/plugin-react';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const [outDir, ...ids] = process.argv.slice(2);
if (!outDir || !ids.length) { console.error('usage: node scripts/build-standalone.mjs <output folder> <robot id> ...'); process.exit(1); }
const SITE = 'https://shreyasmuzumdar.github.io/reactwebsite/';      // the live site (only used as the page's base address)
const HDRI = 'https://raw.githack.com/pmndrs/drei-assets/456060a26bbeb8fdf79326f224b6d99b8bcce736/hdri/studio_small_03_1k.hdr';   // drei's "studio" lighting
const get = async (url, headers) => { const r = await fetch(url, { headers }); if (!r.ok) throw new Error(`${r.status} ${url}`); return Buffer.from(await r.arrayBuffer()); };

const pageHtml = fs.readFileSync(path.join(root, 'robot.html'), 'utf8');
const src = fs.readFileSync(path.join(root, 'src/robot/robots.ts'), 'utf8');

// fonts: the Latin part of the page's Google Fonts, as data
const fontUrl = pageHtml.match(/https:\/\/fonts\.googleapis\.com\/css2[^"]+/)[0].replaceAll('&amp;', '&');
let fonts = (await get(fontUrl, { 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36' })).toString();
fonts = [...fonts.matchAll(/\/\* latin \*\/\s*(@font-face \{[^}]+\})/g)].map((m) => m[1]).join('\n');
const data = {};
for (const u of new Set([...fonts.matchAll(/url\((https:[^)]+)\)/g)].map((m) => m[1]))) data[u] = (await get(u)).toString('base64');
// weights of one family share a file: declare it once with its whole weight range
const faces = {};
for (const f of fonts.match(/@font-face \{[^}]+\}/g)) {
  const fam = f.match(/font-family: '([^']+)'/)[1], u = f.match(/url\((https:[^)]+)\)/)[1], w = Number(f.match(/font-weight: (\d+)/)[1]);
  const k = `${fam}|${u}`; (faces[k] ??= []).push(w);
}
const fontCss = Object.entries(faces).map(([k, w]) => { const [fam, u] = k.split('|'); return `@font-face{font-family:'${fam}';font-weight:${Math.min(...w)} ${Math.max(...w)};font-display:swap;src:url(data:font/woff2;base64,${data[u]}) format('woff2')}`; }).join('\n');

const shared = { 'studio_small_03_1k.hdr': await get(HDRI) };
for (const f of ['draco_wasm_wrapper.js', 'draco_decoder.wasm']) shared[f] = fs.readFileSync(path.join(root, 'public/draco', f));

fs.mkdirSync(outDir, { recursive: true });
for (const id of ids) {
  const at = src.indexOf(`\n  ${id}: {`);
  if (at < 0) throw new Error(`no robot "${id}" in robots.ts`);
  const model = src.slice(at).match(/model: '([^']+)'/)[1], name = src.slice(at).match(/name: '([^']+)'/)[1];
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'standalone-'));
  let swapped = 0, unlinked = 0;
  await build({
    root, base: SITE, configFile: false, publicDir: false, logLevel: 'warn',
    plugins: [{
      name: 'standalone', enforce: 'pre',
      resolveId: (s) => (/\/DemoPhysics$/.test(s) ? '\0no-physics' : null),
      load: (i) => (i === '\0no-physics' ? 'export default () => null;' : null),
      transform(code, file) {
        if (!/RobotPage\.tsx$/.test(file)) return null;
        return code.replace("new URLSearchParams(window.location.search).get('id')", () => { swapped++; return JSON.stringify(id); })   // always this robot
          .replace(/<a className="robot-back"[^]*?<\/a>/g, () => { unlinked++; return ''; });                                                    // no Portfolio button
      },
    }, react()],
    build: { outDir: tmp, emptyOutDir: true, assetsInlineLimit: 1e9, cssCodeSplit: false, modulePreload: false, chunkSizeWarningLimit: 1e5,
      rollupOptions: { input: path.join(root, 'robot.html'), output: { inlineDynamicImports: true } } },
  });
  if (!unlinked) throw new Error('RobotPage.tsx: the Portfolio button has changed');
  if (swapped !== 1) throw new Error('RobotPage.tsx: the robot id lookup has changed');
  const files = fs.readdirSync(path.join(tmp, 'assets')), read = (e) => files.filter((f) => f.endsWith(e)).map((f) => fs.readFileSync(path.join(tmp, 'assets', f), 'utf8')).join('\n');
  const safe = (js) => js.replace(/<\/script/gi, '<\\/script').replace(/<!--/g, '<\\!--');

  const files64 = Object.fromEntries(Object.entries({ ...shared, [path.basename(model)]: fs.readFileSync(path.join(root, 'public', model)) }).map(([k, v]) => [k, v.toString('base64')]));
  // the page asks for these files as usual; this hands them over from inside the document
  const serve = `(() => {
  const files = ${JSON.stringify(files64)}, real = window.fetch.bind(window);
  const bytes = (b) => { const s = atob(b), a = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) a[i] = s.charCodeAt(i); return a; };
  window.fetch = (q, o) => {
    const name = String(q && q.url || q).split(/[?#]/)[0].split('/').pop();
    if (!(name in files)) return real(q, o);
    const b = bytes(files[name]);
    return Promise.resolve(new Response(b, { status: 200, headers: { 'Content-Length': String(b.length), 'Content-Type': name.endsWith('.wasm') ? 'application/wasm' : 'application/octet-stream' } }));
  };
})();`;
  const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>${name} | Interactive 3D</title>
<style>
${fontCss}
${read('.css')}
</style>
<script>
${serve}
</script>
</head>
<body>
<div id="root"></div>
<noscript>This page needs JavaScript to show the 3D rover.</noscript>
<script type="module">
${safe(read('.js'))}
</script>
</body>
</html>
`;
  const out = path.join(outDir, `${name}.html`);
  fs.writeFileSync(out, html);
  fs.rmSync(tmp, { recursive: true, force: true });
  console.log(`${out}  ${(fs.statSync(out).size / 1e6).toFixed(1)} MB`);
}
