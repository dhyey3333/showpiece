// node --test next/tests/rescan.test.mjs   finished files with known mistakes in them, opened by the real rescan
import { describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, utimesSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
/* what a finished file does by itself has tests of its own (last.test.mjs); here it would only take time */ process.env.SHOWPIECE_RESCAN = 'off'; delete process.env.CLAUDE_CODE_SESSION_ID;

const KIT = join(dirname(fileURLToPath(import.meta.url)), '..', 'showpiece'), { browser } = await import(pathToFileURL(join(KIT, 'scripts', 'kit.mjs')).href);
const node = (script, args, cwd) => new Promise((ok) => execFile(process.execPath, [join(KIT, 'scripts', script), ...args], { cwd, maxBuffer: 1e8 }, (e, so, se) => ok({ code: e?.code ?? 0, text: so + se })));
const scan = async (files, names, prepare) => { const dir = mkdtempSync(join(tmpdir(), 'sp-re-')); try { for (const [f, t] of Object.entries(files)) { mkdirSync(dirname(join(dir, f)), { recursive: true }); writeFileSync(join(dir, f), t); } await prepare?.(dir); const r = await node('rescan.mjs', names, dir), j = join(dir, 'rescan', 'rescan.json'); return { ...r, found: existsSync(j) ? JSON.parse(readFileSync(j, 'utf8')).files.flatMap((f) => f.found) : [], sheets: existsSync(j) ? JSON.parse(readFileSync(j, 'utf8')).files.flatMap((f) => f.sheets).map((s) => existsSync(s)) : [] }; } finally { rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); } };
const PAGE = (body, css = '', js = '') => `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>t</title><style>body{margin:0;font:20px/1.4 Verdana}h1{font-size:40px}section{padding:30px 16px}button{font:inherit;padding:10px 16px}${css}</style>${body}<script>${js}</script></html>`;

describe('rescan', { concurrency: 2 }, () => {
test('a finished page with nine mistakes in it: each is named, and where', async () => {
  const r = await scan({ 'standalone.html': PAGE(`<section><h1>Boats</h1><p><a href="#nowhere">To the prices</a> <a href="gone.html">To the rules</a> <a href="#">More</a></p>
    <p><button id="dead">Book it</button> <button id="open">Show the total</button> <button id="bang">Work it out</button></p>
    <div style="position:relative;height:60px;width:200px"><button style="position:absolute;inset:0">Under the lid</button><div style="position:absolute;inset:0;background:#ccc"></div></div>
    <img src="photos/lost.jpg" alt="The harbour" width="200" height="100"><div style="width:120px;height:30px;overflow:hidden;white-space:nowrap">Harbourmaster's office</div>
    <div style="width:375px;background:#eee">Tide table</div><div id="sum" style="position:relative;height:60px"><span>Berth and power</span></div></section>`, '',
    `document.getElementById('open').onclick = () => { const s = document.createElement('span'); s.textContent = 'Total 84 pounds'; s.style.cssText = 'position:absolute;left:0;top:4px'; document.getElementById('sum').append(s); }; document.getElementById('bang').onclick = () => { missing.sum(); };`) }, ['standalone.html']);
  const has = (rule, text, where = /./) => assert.ok(r.found.some((f) => f.rule === rule && text.test(f.text) && where.test(f.where.join(';') || 'x')), `${rule} ${text}\n${r.text}`);
  assert.equal(r.code, 1, r.text); has('dead link', /To the prices.*nowhere/); has('dead link', /gone\.html/); has('dead link', /"More" leads nowhere/); has('dead button', /Book it/); has('overlap', /Berth and power.*Total 84|Total 84.*Berth and power/, /after pressing "Show the total"/); has('script error', /missing is not defined/, /Work it out/);
  has('covered', /Under the lid/); has('picture missing', /The harbour/); has('cut off', /Harbourmaster/); has('sideways scroll', /./, /^on a small phone$/); assert.ok(!r.found.some((f) => f.rule === 'dead button' && /Show the total/.test(f.text)), r.text); assert.deepEqual(r.sheets, [true]); });

test('a sound page with a skip link, a pinned header, a row that rolls, a window, tabs, a form and an app address: nothing is named', async () => {
  const r = await scan({ 'standalone.html': PAGE(`<a class="skip" href="#main">Skip to the page</a><header style="position:sticky;top:0;background:#fff;padding:10px 16px;z-index:3"><b>Quayside</b> <a href="#prices">Prices</a> <a href="#/bookings" id="route">Bookings</a></header>
    <main id="main"><section><h1>Boats</h1><p><button id="w">Book a berth</button> <button id="copy">Copy the address</button></p><dialog id="d"><p>Which night?</p><button id="shut">Close</button></dialog>
    <div role="tablist"><button role="tab" aria-selected="true">Today</button><button role="tab" aria-selected="false" id="t2">Tomorrow</button></div><p id="when">Four boats today</p>
    <div style="overflow-x:auto;white-space:nowrap" tabindex="0">${'<span style="display:inline-block;width:260px">A photograph of a pontoon</span>'.repeat(8)}</div>
    <p><span style="position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)">For people who listen</span> Open every day.</p><p style="width:140px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">A very long name of a very long boat</p>
    <form><label>Email <input type="email" name="e" required></label> <button>Send it to me</button></form><p id="said"></p><details><summary>Tides</summary><p>High at ten.</p></details></section>
    <section id="prices" style="margin-top:900px"><h2>Prices</h2><p>Forty pounds a night.</p><p style="position:relative"><span style="position:absolute;left:0;top:0;background:#fff;width:100%">New price: thirty pounds</span>Old price: forty pounds</p></section></main>`, '.skip{position:absolute;top:-80px}.skip:focus{top:0}',
    `const $ = (i) => document.getElementById(i); $('w').onclick = () => $('d').showModal(); $('shut').onclick = () => $('d').close(); $('copy').onclick = () => { $('copy').textContent = 'Copied'; }; $('t2').onclick = () => { $('t2').setAttribute('aria-selected', true); $('when').textContent = 'Nine boats tomorrow'; };
     addEventListener('hashchange', () => { if (location.hash === '#/bookings') $('when').textContent = 'All bookings'; }); document.forms[0].onsubmit = (e) => { e.preventDefault(); $('said').textContent = 'It is on its way.'; };`) }, ['standalone.html']);
  assert.deepEqual(r.found.map((f) => `${f.rule}: ${f.text} ${f.where}`), [], r.text); assert.equal(r.code, 0, r.text); assert.match(r.text, /LOOK at every one/); });

/* words that lie under something: a bar pinned in the same scene, a picture, a bar at the foot of the window that the last line can't get out from under */
const PRICE = 'Rooms from 140 euros a night, breakfast included';
test('words hidden behind something else are named, in the window size where it happens', async () => {
  const r = await scan({ 'standalone.html': PAGE(`<section style="height:300vh;padding:0"><div style="position:sticky;top:0;height:100vh;background:#cde"><h1 style="padding:20px 16px;margin:0">Forty steps</h1>
      <p style="position:absolute;left:16px;bottom:130px;margin:0;width:260px">${PRICE}</p><div class="bar"><b>Drag through a day</b></div></div></section>
    <section style="position:relative;height:200px"><p style="margin:0">Fourteen rooms, all with a window</p><img alt="A pier" src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='300' height='100'%3E%3Crect width='300' height='100' fill='teal'/%3E%3C/svg%3E" style="position:absolute;left:150px;top:20px;width:180px;height:100px"></section>
    <section><p style="margin:0;line-height:28px">Mooring rings and shackles</p><div style="position:relative;height:40px;margin-top:-8px;background:#abc"></div><p style="margin:40px 0 0;line-height:28px">Buoys and paddles</p><div style="position:relative;height:40px;margin-top:-5px;background:#abc"></div></section>
    <section><h2>Find us</h2><p>12 Shore Road</p><p style="margin:0">Ring 555 014 2270</p></section><nav style="position:fixed;left:0;right:0;bottom:0;height:70px;background:#123;color:#fff">Book now</nav>`,
    '.bar{position:absolute;left:16px;right:16px;bottom:80px;height:40px;background:rgb(6 23 31/.86);color:#fff}@media(max-height:700px){.bar{height:75px}}') }, ['standalone.html']);
  const of = (text) => r.found.filter((f) => f.rule === 'covered' && text.test(f.text));
  assert.equal(of(/Rooms from 140/).length, 1, r.text); assert.match(of(/Rooms from 140/)[0].text, /Drag through a day/); assert.deepEqual(of(/Rooms from 140/)[0].where, ['on a small phone', 'on a phone on its side']);
  assert.equal(of(/Fourteen rooms/).length, 1, r.text); assert.equal(of(/Ring 555/).length, 1, r.text); assert.match(of(/Ring 555/)[0].text, /Book now/); assert.equal(of(/Forty steps|Find us|Shore Road/).length, 0, r.text);
  /* a line whose letters lose their feet, and one where only the tails of p and y are touched */ assert.match(of(/Mooring rings/)[0]?.text || '', /cut off at the foot/, r.text); assert.equal(of(/Buoys/).length, 0, r.text); assert.equal(r.code, 1); });

test('what covers words on purpose, or only in passing, is not named', async () => {
  const card = (t, i) => `<article class="card" style="top:${i * 14}px;z-index:${i};background:${['#fdd', '#dfd', '#ddf'][i]}"><h3>${t}</h3><p>${t} for two people</p></article>`;
  const r = await scan({ 'standalone.html': PAGE(`<header style="position:sticky;top:0;z-index:9;background:#fff;padding:12px 16px"><b>Quayside</b></header><section><h1>Boats</h1><p>Open every day of the week.</p></section>
    <section><div style="position:relative;height:260px">${card('Rowing boat', 0)}${card('Sailing boat', 1)}${card('Motor boat', 2)}</div></section>
    <section style="position:relative"><p>Words under a veil of mist that hides nothing</p><canvas style="position:absolute;inset:0;width:100%;height:100%;pointer-events:none"></canvas><div style="position:absolute;inset:0;background:rgb(255 255 255/.12);pointer-events:none"></div></section>
    <section style="position:relative;height:190px"><h2 style="font-size:60px;margin:0;line-height:1">HARBOUR</h2><i style="position:absolute;left:120px;top:50px;width:34px;height:120px;background:#c33"></i></section>
    <section style="position:relative;height:120px"><div style="position:absolute;inset:16px"><p>The second answer, not on yet</p></div><div class="top" style="position:absolute;inset:0;background:#eee"><p>The first answer</p></div></section>
    <section style="margin-bottom:900px"><p>Ropes, fenders and a pump</p></section><section><p>12 Shore Road</p></section>
    <div style="position:fixed;left:0;right:0;bottom:0;background:#123;color:#fff;padding:16px">We count visits. <button id="ok">Accept</button></div>`, '.card{position:absolute;left:0;width:240px;height:200px;padding:10px;box-sizing:border-box}', "document.getElementById('ok').onclick = (e) => e.target.parentElement.remove();") }, ['standalone.html']);
  assert.deepEqual(r.found.map((f) => `${f.rule}: ${f.text} ${f.where}`), [], r.text); });

test('what a form or a script would send away is stopped, and that is not called a mistake', async () => {
  let got = 0; const s = createServer((q, a) => { got++; a.end('ok'); }); await new Promise((ok) => s.listen(0, '127.0.0.1', ok)); const at = `http://127.0.0.1:${s.address().port}/`;
  try { const r = await scan({ 'standalone.html': PAGE(`<section><h1>Write to us</h1><form action="${at}order" method="post"><label>Name <input name="n"></label> <button>Order now</button></form><p><button id="b">Join the list</button></p><p id="o">Not joined</p></section>`, '', `document.getElementById('b').onclick = async () => { document.getElementById('o').textContent = 'One moment'; await fetch('${at}join', { method: 'POST', body: 'x' }); };`) }, ['standalone.html']);
    assert.equal(got, 0, 'something was sent'); assert.ok(!r.found.some((f) => f.rule === 'script error'), r.text); } finally { s.close(); } });

test('every page of a packed site is opened, and one made before its source changed is called old', async () => {
  const r = await scan({ 'index.html': 'x', 'standalone/index.html': PAGE('<section><h1>Front</h1><p><a href="fees.html#kids">Fees for children</a></p></section>'), 'standalone/fees.html': PAGE('<section><h1>Fees</h1><p>Nine pounds.</p></section>') }, ['standalone/index.html'], (d) => { const t = Date.now() / 1000 - 600; utimesSync(join(d, 'standalone', 'index.html'), t, t); });
  assert.match(r.text, /== standalone.fees\.html/, r.text); assert.ok(r.found.some((f) => f.rule === 'old file'), r.text); assert.ok(r.found.some((f) => f.rule === 'dead link' && /"kids" in fees\.html/.test(f.text)), r.text); });

test('a PDF is drawn page by page: an empty page and a font that is not inside are named', async () => {
  const r = await scan({ 'loose.pdf': `%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 6 0 R/Resources<</Font<</F1 4 0 R>>>>>>endobj\n4 0 obj<</Type/Font/Subtype/TrueType/BaseFont/BrandSans/FontDescriptor 5 0 R/FirstChar 32/LastChar 32/Widths[300]>>endobj\n5 0 obj<</Type/FontDescriptor/FontName/BrandSans/Flags 32/FontBBox[0 0 1 1]/ItalicAngle 0/Ascent 800/Descent -200/CapHeight 700/StemV 80>>endobj\n6 0 obj<</Length 46>>stream\nBT /F1 48 Tf 60 600 Td (The menu for May) Tj ET\nendstream endobj\ntrailer<</Root 1 0 R>>\n%%EOF` }, ['three.pdf', 'loose.pdf'], async (d) => {
    const b = await browser(); try { writeFileSync(join(d, 'p.html'), '<!doctype html><style>@page{size:297mm 210mm;margin:0}div{height:208mm;break-after:page;font:60px Verdana}div:last-child{break-after:auto}</style><div>One</div><div></div><div style="background:#124;color:#fff">Three</div>'); await b.send('Page.navigate', { url: pathToFileURL(join(d, 'p.html')).href }); await new Promise((ok) => setTimeout(ok, 600)); writeFileSync(join(d, 'three.pdf'), Buffer.from((await b.send('Page.printToPDF', { preferCSSPageSize: true, printBackground: true })).data, 'base64')); } finally { await b.close(); } });
  assert.match(r.text, /three\.pdf \(4 pages\)/, r.text); assert.deepEqual(r.found.filter((f) => f.rule === 'blank page').map((f) => f.text.match(/page (\d)/)[1]), ['2', '3'], r.text); /* the empty one, and one the page's own margin pushed out */ assert.ok(!r.found.some((f) => /page [14] is empty/.test(f.text)), r.text); assert.ok(r.found.some((f) => f.rule === 'font not inside' && /BrandSans/.test(f.text)), r.text); });

test('two pages with the same name in two folders keep their own pictures', async () => {
  const p = (t) => PAGE(`<section><h1>${t}</h1><p>Open every day.</p></section>`), r = await scan({ 'a/index.html': p('A'), 'b/index.html': p('B') }, ['a/index.html', 'b/index.html']);
  assert.equal(new Set(r.text.match(/\S+index-html\.jpg/g)).size, 2, r.text); assert.deepEqual(r.sheets, [true, true]); });

test('results written into a folder with somebody\'s own pictures leave those alone; its own old ones go', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'sp-re-')); try { const p = (n) => writeFileSync(join(dir, n), PAGE('<section><h1>A</h1><p>Open every day.</p></section>')); p('one.html'); p('two.html'); writeFileSync(join(dir, 'mine.jpg'), 'x'); writeFileSync(join(dir, 'data.json'), '{}');
    await node('rescan.mjs', ['one.html', '--out', '.'], dir); assert.ok(existsSync(join(dir, 'one-html.jpg'))); await node('rescan.mjs', ['two.html', '--out', '.'], dir);
    assert.deepEqual(['mine.jpg', 'data.json', 'one-html.jpg', 'two-html.jpg'].map((f) => existsSync(join(dir, f))), [true, true, false, true]); } finally { rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); } });

test('a live site and a file that is not there are refused', async () => {
  const live = await scan({}, ['https://example.com/']), gone = await scan({}, ['nothing.pdf']); assert.equal(live.code, 2); assert.match(live.text, /only an address on this computer/); assert.equal(gone.code, 2); assert.match(gone.text, /Not there/); });

test('on slides, letters past the margin and headlines that jump are named, a wide box with short words is not, and the headline is the real title', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'sp-re-')); try { copyFileSync(join(KIT, 'assets', 'deck.js'), join(dir, 'deck.js')); const one = (h, top, more = '') => `<section class="slide"><h1 style="left:90px;top:${top}px">${h}</h1><svg style="left:90px;top:300px" width="700" height="400"><circle cx="200" cy="200" r="150" fill="#e63"/></svg>${more}</section>`;
    writeFileSync(join(dir, 'index.html'), `<!doctype html><html lang="en"><meta charset="utf-8"><title>t</title><style>.slide{background:#16323a;color:#fff;font:36px Verdana}.slide *{position:absolute;margin:0;white-space:nowrap}h1{font-size:80px}</style><div class="deck">${one('One', 64)}${one('Two', 64, '<p style="left:1200px;top:400px;width:390px">Short</p>')}${one('Three', 56)}${one('Four', 64, '<p style="left:1240px;top:400px">Eighteen thousand</p>')}</div><script src="deck.js"></script></html>`);
    const r = await node('slides.mjs', ['index.html', 'o.pptx', '--no-film'], dir); assert.match(r.text, /headline jumps on slide 3: it sits 8 px higher/, r.text); assert.match(r.text, /past the margin on slide 4: "Eighteen/, r.text); assert.ok(!/slide 2/.test(r.text), r.text);
    const zip = readFileSync(join(dir, 'o.pptx')); let at = 0, titles = 0; const { inflateRawSync } = await import('node:zlib'); while ((at = zip.indexOf('PK\x03\x04', at, 'latin1')) >= 0) { const name = zip.toString('utf8', at + 30, at + 30 + zip.readUInt16LE(at + 26)), from = at + 30 + zip.readUInt16LE(at + 26) + zip.readUInt16LE(at + 28), size = zip.readUInt32LE(at + 18), how = zip.readUInt16LE(at + 8); if (/^ppt\/slides\/slide\d+\.xml$/.test(name)) { const xml = (how ? inflateRawSync(zip.subarray(from, from + size)) : zip.subarray(from, from + size)).toString(); assert.equal(xml.split('type="title"').length, 2, `${name}: one title`); assert.ok(!/<a:off x="-?\d+" y="-/.test(xml), `${name}: a title above the slide`); titles++; } at += 4; }
    assert.equal(titles, 4); const again = await node('rescan.mjs', ['o.pptx'], dir); assert.equal(again.code, 1, again.text); assert.match(again.text, /BROKEN headline jumps on slide 3/, again.text); assert.match(again.text, /BROKEN past the margin on slide 4/, again.text); } finally { rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); } });

test('on a slide, words across a busy picture are named, and the same words on a quiet part are not', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'sp-re-')); try { copyFileSync(join(KIT, 'assets', 'deck.js'), join(dir, 'deck.js'));
    writeFileSync(join(dir, 'index.html'), `<!doctype html><html lang="en"><meta charset="utf-8"><title>t</title><style>.slide{background:#16323a;color:#fff;font:36px Verdana}.slide *{position:absolute;margin:0;white-space:nowrap}.waves{left:0;top:500px;width:1600px;height:400px;background:repeating-linear-gradient(90deg,#16323a 0 9px,#4d6d72 9px 16px)}</style>
      <div class="deck"><section class="slide" data-shot="a"><h1 style="left:80px;top:80px">Ten months</h1><div class="waves"></div><p style="left:80px;top:600px">Nine hundred pounds to win one</p><p style="left:80px;top:300px">After two years it is ahead</p></section></div><script src="deck.js"></script></html>`);
    const r = await node('slides.mjs', ['index.html', 'o.pptx', '--no-film'], dir); assert.match(r.text, /words on detail on slide 1: "Nine hundred/, r.text); assert.ok(!/After two years/.test(r.text), r.text); } finally { rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); } });
});
