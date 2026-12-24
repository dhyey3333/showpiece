#!/usr/bin/env node
/* node pack.mjs index.html [standalone.html]
   node pack.mjs index.html --all                 a site with several pages: the folder standalone/, every page complete in itself
   Puts the page's own CSS, scripts and pictures inside one HTML file that opens anywhere: a double-click, an email,
   a preview pane that blocks separate files. Google Fonts and other web addresses stay as links.
   Then it opens what it made, by itself: the rescan (rescan.mjs). Exit 1 while that finds a fault. */
import { copyFileSync, existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { dirname, extname, join, relative, resolve } from 'node:path';
import { localLinks, pagesFrom } from './kit.mjs'; import { finished, note } from './last.mjs';
const args = process.argv.slice(2), every = args.includes('--all'), [first, to = every ? 'standalone' : 'standalone.html'] = args.filter((a) => a !== '--all');
if (!first || !existsSync(first)) { console.error('usage: node pack.mjs index.html [standalone.html]   or, for a site with several pages: node pack.mjs index.html --all'); process.exit(2); }
const home = dirname(resolve(first)), pages = pagesFrom(first), missing = []; let root = home;
const TYPE = { '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.avif': 'image/avif', '.gif': 'image/gif', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.mp4': 'video/mp4' };
const local = (u) => !/^(?:[a-z][a-z\d+.-]*:|\/\/|#)/i.test(u), clean = (u) => decodeURIComponent(u.split(/[?#]/)[0]);
const read = (u, dir = root) => { const f = join(dir, clean(u)); if (existsSync(f)) return readFileSync(f); missing.push(u); return null; };
const data = (u, dir) => { const t = TYPE[extname(clean(u)).toLowerCase()], b = t && local(u) ? read(u, dir) : null; return b ? `data:${t};base64,${b.toString('base64')}` : u; };
const css = (text, dir) => text.replace(/url\(\s*(['"]?)([^'")]+)\1\s*\)/g, (m, q, u) => `url("${data(u, dir)}")`);
const attr = (tag, name) => tag.match(new RegExp(`\\s${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)')`, 'i'))?.slice(1).find((x) => x !== undefined);
note({ what: 'work', page: resolve(first) }); let ready;
const pack = (from, out) => {
root = dirname(resolve(from)); let html = readFileSync(from, 'utf8');
html = html.replace(/<link\b[^>]*>/gi, (tag) => {
  const u = attr(tag, 'href'); if (!u || !local(u)) return tag;
  if (/\bstylesheet\b/i.test(attr(tag, 'rel') || '')) { const b = read(u); return b ? `<style>\n${css(b.toString('utf8'), dirname(join(root, clean(u)))).replace(/<\/style/gi, '<\\/style')}\n</style>` : tag; }
  return tag.replace(u, () => data(u));
}).replace(/<script\b([^>]*)><\/script>/gi, (tag, a) => {
  const u = attr(tag, 'src'); if (!u || !local(u)) return tag; const b = read(u); if (!b) return tag;
  const module = /\bmodule\b/i.test(attr(tag, 'type') || ''); if (module && /\bfrom\s*['"]\.|\bimport\s*\(|\bimport\s*['"]\.|import\.meta/.test(b.toString('utf8'))) { missing.push(`${u} (it imports other files; bundle it first)`); return tag; }
  const code = b.toString('utf8').replace(/<\/script/gi, '<\\/script');
  // an inline script can't be deferred, so one that was waits for the page itself
  return module ? `<script type="module">\n${code}\n</script>` : /\bdefer\b/i.test(a) ? `<script>\naddEventListener('DOMContentLoaded', () => {\n${code}\n});\n</script>` : `<script>\n${code}\n</script>`;
}).replace(/<(?:img|source)\b[^>]*\ssrcset\s*=[^>]*>/gi, (tag) => { // one size is enough inside a file: keep src, or the largest offered
  const set = attr(tag, 'srcset').split(/,\s+/).map((x) => x.trim().split(/\s+/)).sort((a, b) => parseFloat(b[1] || 0) - parseFloat(a[1] || 0));
  if (!set.some(([u]) => local(u))) return tag; const bare = tag.replace(/\s(?:srcset|sizes)\s*=\s*(?:"[^"]*"|'[^']*')/gi, '');
  return attr(tag, 'src') ? bare : bare.replace(/\s*\/?>$/, () => ` srcset="${data(set[0][0])}">`);
}).replace(/(<(?:img|source|video|image)\b[^>]*?\s(?:src|poster|href)\s*=\s*")([^"]+)(")/gi, (m, a, u, z) => a + data(u) + z);
mkdirSync(dirname(out), { recursive: true }); writeFileSync(out, html); return (Buffer.byteLength(html) / 1024).toFixed(0);
};
if (every) {
  const folder = resolve(home, to), size = pages.map((p) => +pack(p, join(folder, relative(home, p)))); let extra = 0;
  for (const f of new Set(pages.flatMap(localLinks))) if (!pages.includes(f) && f.startsWith(home) && existsSync(f) && statSync(f).isFile()) { const o = join(folder, relative(home, f)); mkdirSync(dirname(o), { recursive: true }); copyFileSync(f, o); extra++; } // a prospectus or a menu to download
  ready = join(folder, relative(home, pages[0])); console.log(`${folder} (${pages.length} pages${extra ? ` and ${extra} file${extra > 1 ? 's' : ''} to download` : ''}, ${size.reduce((a, b) => a + b, 0)} KB). Open ${relative(home, pages[0])} in it; send the whole folder.`);
} else {
  const out = ready = resolve(home, to); console.log(`${out} (${pack(first, out)} KB, opens on its own)`);
  if (pages.length > 1) console.log(`It leads to ${pages.length - 1} other page${pages.length > 2 ? 's' : ''}, and those links are dead when this file is sent alone: node pack.mjs ${first} --all packs the whole site.`);
}
if (missing.length) { console.error(`Not found, still linked: ${missing.join(', ')}. Mend that and pack again; the rescan starts when nothing is missing`); process.exit(1); }
process.exitCode = await finished([ready], home);
