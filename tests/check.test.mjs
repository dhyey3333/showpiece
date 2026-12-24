// node --test next/tests   small pages with one known fault each, opened by the real check
import { describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { closeSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, openSync, readFileSync, readdirSync, rmSync, utimesSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
/* what a finished file does by itself has tests of its own (last.test.mjs); here it would only take time */ process.env.SHOWPIECE_RESCAN = 'off'; delete process.env.CLAUDE_CODE_SESSION_ID;

const KIT = join(dirname(fileURLToPath(import.meta.url)), '..', 'showpiece');
const GOOD = {
  css: '',
  hero: `<section style="background:#0f5c46;color:#fff"><div class="wrap"><h1>The kiln opens<br>at seven</h1><p><a class="btn" href="#book" style="background:#fff;color:#111">Book a firing</a></p>
    <svg id="obj" viewBox="0 0 1200 420" aria-hidden="true" style="width:100%"><rect id="r" x="20" y="60" width="700" height="300" fill="#f5bd16"/></svg>
    <div id="knob" style="width:100%;height:56px;background:#f5bd16;color:#111"></div></div></section>`,
  rest: `<section><div class="wrap"><h2>Forty bowls a day</h2><p>Each one is thrown, trimmed and glazed in the same room.</p></div></section>`,
  js: `const s = Show.spring(20, x => document.getElementById('r').setAttribute('x', x)); setTimeout(() => s.to(400), 300);
    Show.enter('h1', 'words'); Show.handle('#knob', {min: 0, max: 10, step: 1, value: 2, label: 'Heat', change: v => s.to(v * 45)});`,
};
const run = (over = {}, flags = []) => new Promise((done) => {
  const p = { ...GOOD, ...over }, dir = mkdtempSync(join(tmpdir(), 'sp-test-'));
  for (const f of ['base.css', 'motion.js']) copyFileSync(join(KIT, 'assets', f), join(dir, f));
  writeFileSync(join(dir, 'index.html'), `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>t</title>
    <link rel="stylesheet" href="base.css"><style>@font-face{font-family:Kiln;src:local("Arial Black"),local("Arial Bold"),local("Arial")} :root{--display:Kiln;--text:Verdana} ${p.css}</style>
    <main>${p.hero}${p.rest}</main><script src="motion.js"></script><script>${p.js}</script></html>`);
  execFile(process.execPath, [join(KIT, 'scripts', 'check.mjs'), join(dir, 'index.html'), '--out', join(dir, 'check'), ...flags], (err, stdout, stderr) => {
    const f = join(dir, 'check', 'check.json'), found = existsSync(f) ? JSON.parse(readFileSync(f, 'utf8')).findings : null, sheet = existsSync(join(dir, 'check', 'sheet.jpg'));
    rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); done({ code: err?.code ?? 0, rules: found?.map((x) => x.rule), sheet, text: stdout + stderr });
  });
});
const has = (name, rule, over, flags) => test(name, async () => { const r = await run(over, flags); assert.ok(r.rules?.includes(rule), r.text); });

/* on its own, before the others start browsers of their own */
test('the check leaves no browser folder behind, and clears up what an interrupted run left', async () => {
  const mine = () => readdirSync(tmpdir()).filter((d) => /^showpiece-[A-Za-z0-9]{6}$/.test(d)), old = join(tmpdir(), 'showpiece-0oLd0x'); mkdirSync(old, { recursive: true }); writeFileSync(join(old, 'x'), 'x'); utimesSync(old, 1, 1); const before = new Set(mine());
  const r = await run(); assert.equal(r.code, 0, r.text); assert.deepEqual(mine().filter((d) => !before.has(d)), []); assert.ok(!existsSync(old), 'the old folder is still there');
});
test('a folder left some minutes ago goes at the next run, and one that is in use stays whole', { skip: process.platform !== 'win32' && 'elsewhere only the hour counts' }, async () => {
  const made = (n) => { const d = join(tmpdir(), n); mkdirSync(join(d, 'Default'), { recursive: true }); writeFileSync(join(d, 'a'), 'x'); writeFileSync(join(d, 'Default', 'b'), 'x'); const t = Date.now() / 1000 - 200; utimesSync(d, t, t); return d; }, left = made('showpiece-L3ft01'), used = made('showpiece-Us3d01'), h = openSync(join(used, 'Default', 'b'), 'r+');
  try { const r = await run(); assert.equal(r.code, 0, r.text); assert.ok(!existsSync(left) && !existsSync(left + '.old'), 'the one left behind is still there'); assert.ok(existsSync(join(used, 'a')) && existsSync(join(used, 'Default', 'b')), 'the one in use was touched'); } finally { closeSync(h); rmSync(used, { recursive: true, force: true }); }
});
test('a page that hangs for good is given up after a second try, and leaves no folder either', async () => {
  const mine = () => readdirSync(tmpdir()).filter((d) => /^showpiece-[A-Za-z0-9]{6}$/.test(d)), before = new Set(mine()), dir = mkdtempSync(join(tmpdir(), 'sp-hang-')), page = join(dir, 'index.html'); writeFileSync(page, '<!doctype html><title>x</title><h1>Hang</h1><script>addEventListener("load", () => setTimeout(() => { for (;;); }, 900));</script>');
  const r = await new Promise((ok) => execFile(process.execPath, [join(KIT, 'scripts', 'check.mjs'), page, '--out', join(dir, 'c')], { env: { ...process.env, SHOWPIECE_PATIENCE: '5000' } }, (e, so, se) => ok({ code: e?.code ?? 0, text: so + se }))); rmSync(dir, { recursive: true, force: true });
  assert.equal(r.code, 2, r.text); assert.match(r.text, /trying once more[\s\S]*Stopped while/); assert.deepEqual(mine().filter((d) => !before.has(d)), []);
});
describe('check', { concurrency: 3 }, () => {
test('one packed file needs nothing beside it', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'sp-pack-')), w = (f, t) => writeFileSync(join(dir, f), t);
  w('a.css', 'body{background:url(dot.png)} .x::after{content:"$& $1"}'); w('dot.png', Buffer.from('89504e470d0a1a0a', 'hex')); w('a.js', 'window.a = "</script>$&";'); w('b.js', 'window.b = 1;');
  w('index.html', '<!doctype html><link rel="preconnect" href="https://fonts.gstatic.com"><link rel="stylesheet" href="a.css"><img src="dot.png" srcset="dot.png 500w, dot.png 900w" sizes="50vw" alt=""><picture><source srcset="dot.png 1x, dot.png 2x"></picture><script src="a.js"></script><script src="b.js" defer></script><a href="#x">x</a>');
  const r = await new Promise((ok) => execFile(process.execPath, [join(KIT, 'scripts', 'pack.mjs'), join(dir, 'index.html')], (e, so, se) => ok({ code: e?.code ?? 0, text: so + se }))), t = readFileSync(join(dir, 'standalone.html'), 'utf8');
  rmSync(dir, { recursive: true, force: true }); assert.equal(r.code, 0, r.text);
  assert.ok(!/(src|href|srcset)="(?!data:|https:|#)/.test(t), t); assert.ok(t.includes('"$& $1"') && t.includes('window.a = "<\\/script>$&"') && t.includes('DOMContentLoaded') && t.includes('https://fonts.gstatic.com'), t);
});
test('a sound page passes and gets a sheet', async () => { const r = await run(); assert.equal(r.code, 0, r.text); assert.ok(r.sheet); });
test('the motion kit behaves', async () => {
  const r = await run({ js: `${GOOD.js}
    const must = (ok, what) => { if (!ok) throw new Error('KIT ' + what); }, later = (ms) => new Promise(r => setTimeout(r, ms)), until = async (f) => { for (let i = 0; i < 200 && !f(); i++) await later(50); };
    (async () => {
      let seen = []; const a = Show.spring(0, v => seen.push(v), {stiffness: 160, damping: 8}); a.to(100); await until(() => Math.max(...seen) > 105);
      must(Math.max(...seen) > 105, 'a loose spring overshoots'); await until(() => a.value === 100); must(a.value === 100, 'a spring ends exactly on its goal');
      const d = document.createElement('div'); document.body.append(d); let got; const h = Show.handle(d, {min: 20, max: 200, step: 2.5, value: 100, label: 'x', say: v => v + ' kg', change: v => got = v});
      must(got === 100, 'change runs at the start'); const key = k => d.dispatchEvent(new KeyboardEvent('keydown', {key: k})); key('ArrowRight'); must(got === 102.5, 'arrow keys step');
      key('End'); key('ArrowRight'); must(got === 200, 'the end is the end'); must(d.getAttribute('aria-valuetext') === '200 kg' && d.getAttribute('role') === 'slider', 'screen readers hear it');
      must(Show.map(.2, 0, .4, 0, 90) === 45 && Show.map(9, 0, .4, 0, 90) === 90 && Show.map(.1, 0, .4, 90, 0) === 67.5, 'map'); d.remove();
      const t = document.querySelector('h1').innerText.replace(/\\s+/g, ' ').trim(); must(t === 'The kiln opens at seven', 'splitting words keeps the text: ' + t);
    })();` }); assert.equal(r.code, 0, r.text);
});
test('the camera over a photograph, the gliding list and the growing picture', async () => {
  const pic = "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' width='1600' height='1200'><rect width='1600' height='1200' fill='%2387a'/><circle cx='1200' cy='300' r='60' fill='%23c42'/></svg>";
  const r = await run({ rest: GOOD.rest.replace('</div></section>', '') + `<div style="height:0;overflow:hidden"><div id="v" style="position:relative;width:800px;height:450px;overflow:clip"><img src="${pic}" width="1600" height="1200" alt=""><i data-at=".75 .25"></i></div><ul id="l" style="display:flex;gap:10px"><li>One</li><li>Two</li><li>Three</li></ul><p id="here">Here</p></div></div></section>`, js: `${GOOD.js}
    const must = (ok, what) => { if (!ok) throw new Error('KIT ' + what); }, near = (a, b, e = 1.5) => Math.abs(a - b) < e, later = (ms) => new Promise(r => setTimeout(r, ms));
    (async () => { const v = document.querySelector('#v'), img = v.querySelector('img'), pin = v.querySelector('i'), box = () => { const a = v.getBoundingClientRect(), b = img.getBoundingClientRect(); return { l: b.left - a.left, t: b.top - a.top, r: b.right - a.right, b: b.bottom - a.bottom, w: b.width }; }, mark = () => { const a = v.getBoundingClientRect(), b = pin.getBoundingClientRect(); return [b.left - a.left, b.top - a.top]; }, full = (b) => b.l < .6 && b.t < .6 && b.r > -.6 && b.b > -.6;
      const seen = []; const cam = Show.look(v, { hold: [.6, .5], spots: { whole: [.5, .5, 1], dot: [.75, .25, 3], edge: [1, 1, 2] }, change: n => seen.push(n) }); await later(120); let b = box(); must(near(b.w, 800) && full(b), 'at 1 the picture just fills the box: ' + JSON.stringify(b));
      let whole = true, t = setInterval(() => { whole &&= full(box()); }, 20); await cam.to('dot'); clearInterval(t); b = box(); must(near(b.w, 2400, 3), 'three times as close: ' + b.w); must(near(mark()[0], 480, 2) && near(mark()[1], 225, 2), 'the spot rests where hold says, and its mark is on it: ' + mark()); must(whole, 'no edge is ever seen on the way');
      await cam.to('edge'); must(full(box()), 'a spot in the corner stops at the edge'); cam.at(0); must(near(box().w, 800), 'the start of the way'); cam.at(.5); must(near(box().w, 2400, 3) && cam.spot === 'dot', 'half way it rests at the second spot'); cam.at(1); must(near(box().w, 1600, 3), 'the end of the way'); must(seen.includes('dot') && seen.includes('edge'), 'change tells the names');
      const w = document.createElement('div'); w.style.cssText = 'position:relative;width:800px;height:450px;overflow:clip'; w.append(img.cloneNode(), img.cloneNode()); w.querySelectorAll('img').forEach(e => e.removeAttribute('style')); v.after(w); const two = Show.look(w, { spots: { a: [.5, .5, 1], b: [.3, .3, 2, 1] } }), [one, other] = w.querySelectorAll('img'), see = e => getComputedStyle(e).visibility === 'visible' ? +getComputedStyle(e).opacity : 0; await later(100);
      must(see(one) === 1 && see(other) === 0, 'only the first picture at the start'); two.at(.5); must(see(one) === 1 && see(other) > .3 && see(other) < .7, 'both while one dissolves into the other: ' + see(other)); two.at(1); must(see(one) === 0 && see(other) === 1 && near(other.getBoundingClientRect().width, 1600, 3), 'only the second at the end, as close as asked'); await two.to('a'); must(see(one) === 1 && see(other) === 0, 'and back again'); w.remove();
      const li = [...document.querySelectorAll('#l li')], x0 = li[2].getBoundingClientRect().left; const was = scrollY; li[0].parentElement.parentElement.style.height = 'auto'; li[0].scrollIntoView({ block: 'center', behavior: 'instant' }); Show.flip(li, () => { li[0].style.display = 'none'; }); must(near(li[2].getBoundingClientRect().left, x0, 3), 'what stays starts from where it was'); li[0].parentElement.parentElement.style.height = 0; scrollTo({ top: was, behavior: 'instant' }); await later(700); must(li[2].getBoundingClientRect().left < x0 - 10, 'and ends in its new place'); must(!document.querySelector('body > li'), 'nothing is left behind'); document.querySelector('#l').parentElement.scrollTop = 0;
      let changed = 0; await Show.turn(() => { changed++; }, '#v', () => '#here'); must(changed === 1, 'the change is made once'); must(!v.style.viewTransitionName && !document.querySelector('#here').style.viewTransitionName, 'the names are taken off again'); document.title = 'KITDONE';
      ['#v', '#l', '#here'].forEach((q) => document.querySelector(q).remove());
    })();` }); assert.ok(!/KIT /.test(r.text), r.text); assert.equal(r.code, 0, r.text);
});
test('a card that is one big link is a big target', async () => { const r = await run({ rest: '<section><div class="wrap" style="position:relative"><h2>Hours</h2><h3 style="font-size:18px"><a href="#x">Open from seven</a></h3><p>Until four.</p></div></section>', css: 'h3 a::after{content:"";position:absolute;inset:0}' }); assert.ok(!r.rules.includes('small target'), r.text); });
test('a headline too wide for its place is made to fit, and one that fits is left alone', async () => {
  const r = await run({ rest: GOOD.rest.replace('</div></section>', '<div style="height:0;overflow:hidden"><div style="width:600px"><h3 id="w" style="font-size:90px;white-space:nowrap">Dinner is at the next hut</h3></div><div style="width:600px"><h3 id="s" style="font-size:20px;white-space:nowrap">Dinner</h3></div></div></div></section>'), js: `${GOOD.js} const w = document.querySelector('#w'), s = document.querySelector('#s'); Show.fit('#w'); Show.fit('#s'); const g = document.createRange(); g.selectNodeContents(w); const wide = g.getBoundingClientRect().width; if (wide > 601 || wide < 590) throw new Error('KIT fit ' + wide); if (s.style.fontSize) throw new Error('KIT fit changed a headline that fitted');` }); assert.ok(!/KIT /.test(r.text), r.text);
});
has('a fact that counts up from nothing', 'counts up', { rest: GOOD.rest.replace('</div></section>', '<p style="font-size:40px"><b id="n">72</b>% come back</p></div></section>'), js: `${GOOD.js} Show.when('#n', () => Show.number('#n', v => Math.round(v), 0).to(72));` });
test('a figure the visitor changes, and one that only settles, are no count-up', async () => { const r = await run({ rest: GOOD.rest.replace('</div></section>', '<p style="font-size:40px"><b id="n">60</b> kg</p></div></section>'), js: `${GOOD.js} Show.when('#n', () => Show.number('#n', v => Math.round(v), 60).to(72));` }); assert.ok(!r.rules.includes('counts up'), r.text); });
has('a link too small for a finger', 'small target', { rest: '<section><div class="wrap"><h2>Hours</h2><h3 style="font-size:18px"><a href="#x">Open from seven</a></h3><p>Until four.</p></div></section>' });
test('a picture cropped by its frame does not reach into the next section', async () => { const r = await run({ rest: '<section style="padding:0"><div style="height:500px;overflow:hidden"><svg viewBox="0 0 10 10" style="width:100%;height:900px" aria-hidden="true"><rect width="10" height="10" fill="#27586b"/></svg></div></section><section><div class="wrap"><h2>Forty bowls a day</h2><p>Each one is thrown, trimmed and glazed in the same room.</p></div></section>' }); assert.ok(!r.rules.includes('no air'), r.text); });
has('a script error', 'script error', { js: GOOD.js + ';nope();' });
has('faint text', 'contrast', { rest: '<section><div class="wrap"><h2>Hours</h2><p style="color:#aaa">Open from seven until four.</p></div></section>' });
has('a page wider than a phone', 'sideways scroll', { css: 'body{overflow-x:visible}', rest: '<section><div class="wrap"><h2>Hours</h2><div style="width:700px;height:80px;background:#1b4fa0"></div></div></section>' });
has('text on text', 'overlap', { rest: '<section><div class="wrap"><h2>Hours</h2><p style="margin-top:-60px;font-size:40px">Open from seven</p></div></section>' });
has('text that never appears', 'never appears', { rest: '<section><div class="wrap"><h2>Hours</h2><p style="opacity:0">Open from seven</p></div></section>' });
has('brackets left in', 'unfinished', { rest: '<section><div class="wrap"><h2>Hours</h2><p>[Your address]</p></div></section>' });
has('a dead control', 'does nothing', { js: `const s = Show.spring(20, x => document.getElementById('r').setAttribute('x', x)); setTimeout(() => s.to(400), 300); Show.handle('#knob', {min: 0, max: 10, value: 2, label: 'Heat', change() {}});` });
has('a purple button', 'purple', { rest: '<section><div class="wrap"><h2>Hours</h2><button style="background:#6d4aff;color:#fff;height:52px">Book</button></div></section>' });
has('this skill’s own habit', 'blue and yellow', { css: 'body{background:#2246c8;color:#fff}', rest: '<section style="background:#f8dc4a;color:#111"><div class="wrap"><h2>Hours</h2><p>Open from seven.</p></div></section>' });
has('a big picture that is hidden when the page opens is caught', 'starts empty', { css: '@keyframes in{from{opacity:0}} #obj{animation:in 1.6s .3s backwards}' });
test('Show.enter never hides the big first picture, and still opens a frame lower down', async () => { const r = await run({ hero: GOOD.hero.replace('<svg', '<div id="big" style="height:420px;overflow:clip"><svg').replace('</svg>', '</svg></div>'), js: `${GOOD.js} Show.enter('#big', 'uncover', { delay: 500 }); Show.enter('#big', 'rise', { delay: 500 });
    const at = document.querySelector('#big').getAnimations().map((a) => a.effect.getKeyframes()[0]); if (at.some((k) => (k.opacity !== undefined && +k.opacity < 1) || (k.clipPath && k.clipPath !== 'none'))) throw new Error('KIT the first picture is hidden');
    const low = document.querySelector('main section:last-child'); low.style.marginTop = '900px'; Show.enter(low, 'uncover'); if (!low.getAnimations().some((a) => /100%/.test(a.effect.getKeyframes()[0].clipPath))) throw new Error('KIT a picture lower down no longer opens');` }); assert.equal(r.code, 0, r.text); });
has('a footnote beside a giant headline is caught', 'small words', { hero: GOOD.hero.replace('<p><a', '<p style="font-size:16px">Three firings a week in our own studio, from forty pounds.</p><p><a') });
test('small print far from the headline is left alone', async () => { const r = await run({ hero: GOOD.hero.replace('</div></section>', '<p style="font-size:16px">Prices are for one shelf and include the glaze.</p></div></section>') }); assert.ok(!r.rules?.includes('small words'), r.text); });
const PIN = `<section><div class="wrap"><h2>Shelf hire</h2><div><div id="pin" style="position:sticky;top:20px;height:300px;background:#f5bd16"></div>${'<p style="margin:60px 0">One shelf for one month costs twelve pounds.</p>'.repeat(12)}</div></div></section>`;
has('something pinned over the text on a phone is caught', 'covers the page', { rest: PIN });
test('a pinned thing that lets go on a phone is fine', async () => { const r = await run({ rest: PIN, css: '@media (max-width:700px){#pin{position:static!important}}' }); assert.ok(!r.rules?.includes('covers the page'), r.text); });
/* the faults blind judges named on 24 December */
const PIC = (inner, w = 1600, h = 1000) => `data:image/svg+xml;base64,${Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">${inner}</svg>`).toString('base64')}`;
const FLAT = (c) => PIC(`<rect width="1600" height="1000" fill="${c}"/>`), BARS = PIC('<rect width="1600" height="1000" fill="#111"/><path d="M0 0H1600" stroke="#666" stroke-width="2000" stroke-dasharray="14 14"/>');
const LONG = (n) => Array.from({ length: n }, (_, i) => `<section id="s${i}" style="background:${i % 2 ? '#fff' : '#d5e3ee'}"><div class="wrap" style="min-height:760px"><h2>Part ${'abcdefg'[i]} of the day</h2><p>What happens in the workshop then.</p></div></section>`).join('');
const TOP = (links) => `<header style="position:absolute;top:0;left:0;right:0;z-index:9;display:flex;gap:24px;padding:20px"><a href="#top" style="background:#fff;color:#111">Kiln</a>${links.map((l, i) => `<a href="#s${i}" style="background:#fff;color:#111">${l}</a>`).join('')}</header>`;
const OVER = (src) => `<section style="padding:0;position:relative;height:900px"><img src="${src}" width="1600" height="1000" alt="A wall" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover"><div style="position:relative;padding:300px 60px;color:#fff;max-width:640px"><h2>Fired twice</h2><p style="font-size:22px">Every bowl goes through the big kiln two times over.</p></div></section>`;
const PRICES = '<section style="background:#fff"><div class="wrap"><h2>What it costs</h2><p>Small bowl £14</p><p>Large bowl £22</p></div></section>';
const STOPS = (n, src) => `<section class="look" style="--stops:${n}"><div class="view"><img src="${src}" width="1600" height="1000" alt="A wall" style="width:100%;height:100%">${['a', 'b', 'c', 'd'].slice(0, n).map((s, i) => `<div class="words" data-spot="${s}" ${i ? '' : 'data-on'}><h2>Shelf ${s}</h2></div>`).join('')}</div></section>`;
const FADE = (sky, ground) => `<section style="background:${ground};padding:0;height:900px"><img src="${FLAT(sky)}" width="1600" height="1000" alt="Sky" style="width:100%;height:100%;object-fit:cover;-webkit-mask-image:linear-gradient(transparent,#000 30%);mask-image:linear-gradient(transparent,#000 30%)"></section>`;
test('no menu, late prices, one photograph again and again, words on bars and a melted edge are all named', async () => { const r = await run({ rest: STOPS(4, FLAT('#321')) + OVER(BARS) + FADE('#8899aa', '#f5bd16') + OVER(BARS) + PRICES });
  for (const rule of ['no menu', 'late price', 'same photograph', 'words on detail', 'faded edge']) assert.ok(r.rules.includes(rule), `${rule} is missing: ${r.text}`); assert.match(r.text, /used large in 2 sections/); assert.match(r.text, /stops 4 times on one photograph/); });
test('links that hide further down, prices three screens in, a photograph each, words on a calm wall and sky into the same sky are left alone', async () => {
  const r = await run({ hero: TOP(['Bowls', 'Prices', 'Visit']) + GOOD.hero, rest: STOPS(3, FLAT('#321')) + PRICES + OVER(FLAT('#234')) + FADE('#8899aa', '#8899aa') + LONG(1), js: GOOD.js + ";addEventListener('scroll',()=>{document.querySelector('header').style.visibility=scrollY>50?'hidden':'visible'})" });
  for (const rule of ['no menu', 'late price', 'same photograph', 'words on detail', 'faded edge', 'long hold', 'still photographs', 'split screen', 'background photograph', 'cream page']) assert.ok(!r.rules.includes(rule), `${rule} should not be there: ${r.text}`); });
test('a half-and-half first screen, a photograph as a CSS background and a cream section are named', async () => {
  const jpg = join(mkdtempSync(join(tmpdir(), 'sp-bg-')), 'wall.png'); writeFileSync(jpg, Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==', 'base64'));
  const r = await run({ hero: `<section style="background:#0f5c46;color:#fff;padding:0;display:grid;grid-template-columns:1fr 1fr;height:900px"><div style="padding:200px 60px"><h1 style="font-size:84px">The kiln opens at seven</h1><p><a class="btn" href="#book" style="background:#fff;color:#111">Book a firing</a></p></div><img src="${FLAT('#234')}" width="1600" height="1000" alt="A wall" style="width:100%;height:100%;object-fit:cover"></section>`,
    rest: `<section style="background:#f7f2e7;height:1100px"><div class="wrap"><h2>Forty bowls a day</h2></div></section><section style="background:#fff"><div class="wrap"><h2>The wall</h2><div style="height:420px;background-image:url('${pathToFileURL(jpg)}')"></div></div></section>`, js: "Show.enter('h1','words');" });
  rmSync(dirname(jpg), { recursive: true, force: true }); for (const rule of ['split screen', 'background photograph', 'cream page']) assert.ok(r.rules.includes(rule), `${rule} is missing: ${r.text}`); });
test('a button that opens the list is a menu too, and photographs that all stand still are named', async () => { const r = await run({ hero: '<header style="position:absolute;top:10px;right:10px;z-index:9"><button aria-expanded="false" style="background:#fff;color:#111">Menu</button></header>' + GOOD.hero, rest: OVER(FLAT('#234')) + LONG(3) + OVER(FLAT('#432')) }); assert.ok(!r.rules.includes('no menu'), r.text); assert.ok(r.rules.includes('still photographs'), r.text); });
test('the kit unpacks later photographs beside the page and leaves the first screen alone', async () => { const js = `document.title=[...document.images].map(i=>i.decoding).join(' ');if(document.title!=='auto async')console.error('decoding is '+document.title)`;
  const r = await run({ hero: GOOD.hero.replace('<svg', `<img src="${FLAT('#345')}" width="40" height="40" alt="Kiln"><svg`), rest: LONG(1) + OVER(FLAT('#234')), js: GOOD.js + `;addEventListener('load',()=>{${js}})` }); assert.ok(!r.rules.includes('script error'), r.text); });
has('one scene held for too long is mentioned', 'long hold', { rest: '<section style="height:520vh;padding:0"><div style="position:sticky;top:0;height:100vh"><h2>Day one</h2></div></section>' });
test('an empty basket is not a leftover', async () => { const r = await run({ rest: '<section><div class="wrap"><h2>Your bag</h2><p>Total £0.00</p></div></section>' }); assert.equal(r.code, 0, r.text); });
test('a control at its end is pulled the other way', async () => { const r = await run({ js: GOOD.js.replace('value: 2', 'value: 10').replace('setTimeout(() => s.to(400), 300);', '') }); assert.ok(!r.rules.includes('does nothing'), r.text); });
has('no button on the first screen', 'no way to act', { hero: GOOD.hero.replace(/<p><a.*?<\/p>/, '') });
test('a pinned first screen is judged from the top', async () => { const r = await run({ hero: `<div style="height:260vh"><div style="position:sticky;top:0;height:100vh;overflow:hidden">${GOOD.hero}</div></div>` }); assert.ok(!r.rules.some((x) => /way to act|look at/.test(x)), r.text); });
test('a control and a line that a pinned scene puts away again are not faults', async () => { const r = await run({ hero: `<div style="height:260vh"><div style="position:sticky;top:0;height:100vh;overflow:hidden">${GOOD.hero.replace('</p>', '</p><p id="hint" style="color:#fff;font-size:20px">Slide to heat it</p>')}</div></div>`, js: GOOD.js + `const away = () => ['knob', 'hint'].forEach((i) => { const e = document.getElementById(i), on = scrollY < innerHeight * .4; e.style.opacity = on ? 1 : 0; e.style.pointerEvents = on ? '' : 'none'; }); addEventListener('scroll', away, { passive: true }); away();` }); assert.ok(!r.rules.some((x) => /does nothing|never appears/.test(x)), r.text); });
has('a control too small to notice', 'small control', { hero: GOOD.hero.replace('width:100%;height:56px', 'width:44px;height:44px') });
has('cream paper', 'cream page', { css: 'body{background:#fbf6ec}' });
has('three matching cards', 'row of equal boxes', { rest: `<section><div class="wrap"><h2>Work</h2><div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:20px">${['Bowls', 'Plates', 'Cups'].map((x) => `<div style="border:1px solid #999;padding:20px"><h3>${x}</h3><p>Made to order.</p></div>`).join('')}</div></div></section>` });
has('a two-beat slogan', 'two-beat slogan', { hero: GOOD.hero.replace('The kiln opens<br>at seven', 'Throw more. Break less.') });
has('a still first screen', 'nothing arrives', { js: `Show.handle('#knob', {min: 0, max: 10, step: 1, value: 2, label: 'Heat', change: v => document.getElementById('r').setAttribute('x', v * 45)});` });
/* for everyone, and with content that is not the sample */
const PART = (x) => ({ rest: `<section><div class="wrap"><h2>Shelf hire</h2>${x}</div></section>` }), DOT = "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' width='300' height='200'><rect width='300' height='200' fill='%2387a'/></svg>";
const CLEAN = /no description|not described|no label|no name|mouse only|no focus mark|keyboard trap|out of sight|long names|empty list/;
has('a picture without alt text', 'no description', PART(`<img src="${DOT}">`));
has('a file name for alt text', 'no description', PART(`<img src="${DOT}" alt="IMG_2041.jpg">`));
has('a field with only a placeholder', 'no label', PART('<input name="mail" placeholder="Your email" style="height:48px">'));
has('a button that is only a drawing', 'no name', PART('<button style="height:48px;width:48px"><svg viewBox="0 0 9 9" aria-hidden="true"><path d="M1 1 8 8"/></svg></button>'));
has('a div that only a mouse can press', 'mouse only', { ...PART('<div id="go" style="cursor:pointer;height:60px">Glazed bowl, twelve pounds</div>'), js: GOOD.js + ';document.getElementById("go").onclick = () => {};' });
has('a slider that ignores the arrow keys', 'mouse only', { hero: GOOD.hero.replace('<div id="knob"', '<div id="knob" role="slider" tabindex="0" aria-label="Heat" aria-valuemin="0" aria-valuemax="9" aria-valuenow="2"'), js: "Show.enter('h1', 'words');" });
has('a link whose outline was taken away', 'no focus mark', { ...PART('<p>See <a id="bare" href="#x">the October dates</a> for the next firing.</p>'), css: '#bare:focus-visible{outline:none}' });
has('a field that will not let Tab go on', 'keyboard trap', { ...PART('<label>Glaze <input id="t" style="height:48px"></label>'), js: GOOD.js + ';document.getElementById("t").addEventListener("keydown", (e) => { if (e.key === "Tab") e.preventDefault(); });' });
has('names that cannot wrap', 'long names', PART(`<ul style="width:300px">${['Bowl', 'Plate', 'Jug'].map((x) => `<li style="white-space:nowrap;overflow:hidden">${x} in blue</li>`).join('')}</ul>`));
has('a row of a fixed height', 'long names', PART(`<ul style="width:260px">${['Bowl', 'Plate', 'Jug'].map((x) => `<li style="height:34px;margin-bottom:8px">${x} in blue</li>`).join('')}</ul>`));
has('the rows on show of a long list whose rest is folded away', 'long names', PART(`<ul style="width:260px">${Array.from({ length: 20 }, (_, i) => `<li ${i > 3 ? 'hidden' : ''} style="height:34px;margin-bottom:8px">Bowl in blue</li>`).join('')}</ul>`));
test('a row that is swiped on a phone, and a sentence that asks for a name, are no faults', async () => { const r = await run(PART(`<p>Tell me your name and the day you will come.</p><div style="overflow-x:auto;display:flex;gap:12px">${['Thinking, Fast and Slow', 'Train to Pakistan', 'Malgudi Days', 'The Guide', 'A Suitable Boy'].map((x) => `<p style="flex:none;width:150px;font-size:20px">${x}</p>`).join('')}</div>`)); assert.ok(!r.rules.some((x) => /cut off|unfinished/.test(x)), r.text); });
has('a name nobody filled in', 'unfinished', PART('<p>Your Company Name, 12 High Street</p>'));
const FIND = (none) => ({ ...PART(`<label>Search the shelf <input type="search" id="q" style="height:48px"></label><ul id="all">${['Bowl', 'Plate', 'Jug', 'Mug'].map((x) => `<li style="padding:20px 0">${x} in blue</li>`).join('')}</ul><p id="none" hidden>Nothing on the shelf fits that. Try a colour.</p>`), js: GOOD.js + `;const q = document.getElementById('q'); q.oninput = () => { let n = 0; document.querySelectorAll('#all li').forEach((l) => { const on = l.textContent.toLowerCase().includes(q.value.toLowerCase()); l.hidden = !on; n += on; }); ${none ? "document.getElementById('none').hidden = n > 0;" : ''} };` });
has('a search that finds nothing and says nothing', 'empty list', FIND(false));
const DARK = (ink) => ({ ...PART('<p>Open from seven until four, every day but Monday.</p>'), css: `body{background:#fff;color:#111} @media (prefers-color-scheme:dark){body{background:#14181a;color:${ink}}}` });
test('words that are lost only in dark mode', async () => { const r = await run(DARK('#30373a')); assert.match(r.text, /contrast: .*in dark mode/, r.text); });
test('a sound dark mode, a search that answers, described pictures, long names that wrap and other ways to show focus are left alone', async () => {
  const f = FIND(true), r = await run({ rest: f.rest.replace('</div></section>', `<img src="${DOT}" alt="Four bowls on the drying shelf"><p><a id="line" href="#y">October dates</a></p><label style="display:block;padding:12px"><input type="checkbox"> Keep my shelf</label><div role="tablist"><button role="tab" style="height:48px;background:#fff;color:#111">Bowls</button><button role="tab" tabindex="-1" style="height:48px;background:#fff;color:#111">Plates</button></div>
    <dl style="display:grid;grid-template-columns:repeat(3,1fr)">${['5 h 30 min', '12 August 2027', '£14.50 each'].map((x) => `<div style="white-space:nowrap;overflow:hidden"><dt>Next</dt><dd style="font-size:22px">${x}</dd></div>`).join('')}</dl></div></section>`), css: DARK('#eef2f3').css + ' #line:focus-visible{outline:none;box-shadow:0 0 0 4px #1b4fa0}', js: f.js });
  assert.ok(!r.rules.some((x) => CLEAN.test(x)), r.text); assert.ok(!/dark mode/.test(r.text), r.text); assert.equal(r.code, 0, r.text); });
test('--app leaves out the rules for sites', async () => { const r = await run({ hero: '<section><div class="wrap"><h1 style="font-size:24px">Orders</h1><label><input type="range" id="k"></label></div></section>', js: 'k.oninput = () => document.body.style.background = "#dfe8f5"' }, ['--app']); assert.ok(!r.rules.some((x) => /headline|look at|arrives/.test(x)), r.text); });
});

describe('projects that run, rows, and sites with several pages', { concurrency: 3 }, () => {
/* a React, Vue or Svelte project: the page is drawn by a script, and only a running server has it */
const serve = async (script, use) => {
  const html = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>t</title><link rel="stylesheet" href="/base.css"><link rel="stylesheet" href="/own.css"><div id="root"></div><script src="/motion.js"></script><script type="module">${script}</script></html>`;
  const own = '@font-face{font-family:Kiln;src:local("Arial Black"),local("Arial Bold"),local("Arial")} :root{--display:Kiln;--text:Verdana} @media (prefers-color-scheme:dark){section h2+p{color:#30373a;background:#111}}';
  const s = createServer((q, r) => { const f = { '/base.css': 'text/css', '/motion.js': 'text/javascript' }[q.url]; if (f) { r.setHeader('content-type', f); return r.end(readFileSync(join(KIT, 'assets', q.url))); } if (q.url === '/own.css') { r.setHeader('content-type', 'text/css'); return r.end(own); } if (q.url !== '/') { r.statusCode = 404; return r.end(); } r.setHeader('content-type', 'text/html'); r.end(html); });
  await new Promise((ok) => s.listen(0, '127.0.0.1', ok)); try { return await use(`http://127.0.0.1:${s.address().port}/`); } finally { s.closeAllConnections(); s.close(); }
};
const checked = (address) => new Promise((done) => { const dir = mkdtempSync(join(tmpdir(), 'sp-test-')); execFile(process.execPath, [join(KIT, 'scripts', 'check.mjs'), address, '--out', dir], (err, stdout, stderr) => { const sheet = existsSync(join(dir, 'sheet.jpg')); rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); done({ code: err?.code ?? 0, text: stdout + stderr, sheet }); }); });
test('a running project is checked at its address, also behind a #, dark mode included', async () => {
  const script = `if (location.hash !== '#/kiln') throw new Error('wrong screen ' + location.hash); document.getElementById('root').outerHTML = ${JSON.stringify(`<main>${GOOD.hero}${GOOD.rest}</main>`)}; ${GOOD.js}`;
  const r = await serve(script, (at) => checked(at + '#/kiln')); assert.ok(r.sheet, r.text); assert.match(r.text, /contrast: .*in dark mode/, r.text); assert.match(r.text, /RESULT: FIX \(1 to fix\)/, r.text); assert.doesNotMatch(r.text, /favicon|script error/);
});
test('a page that draws nothing is called blank, and nothing else is said about it', async () => {
  const r = await run({ hero: '', rest: '', js: '' }); assert.deepEqual(r.rules, ['blank page'], r.text); assert.match(r.text, /npm run dev/); const s = await serve('', checked); assert.match(s.text, /blank page: nothing is drawn at this address/, s.text);
});
test('only this computer is checked, and a project that is not running is said to be so', async () => {
  for (const at of ['https://example.com/', 'http://localhost.example.com/', 'http://']) { const r = await checked(at); assert.equal(r.code, 2); assert.match(r.text, /Only an address on this computer/, r.text); }
  const gone = await serve('', async (at) => at), r = await checked(gone); assert.equal(r.code, 2); assert.match(r.text, /nothing answers at .*Start the project first/, r.text);
});
test('the motion kit can be imported on a server, and a scroll scene can be stopped', async () => {
  const code = readFileSync(join(KIT, 'assets', 'motion.js'), 'utf8'), Show = (await import('data:text/javascript,' + encodeURIComponent(code + '\nexport default Show;'))).default; assert.equal(Show.calm, true);
  const r = await run({ js: GOOD.js + `; let n = 0; const stop = Show.scroll('#r', () => n++); requestAnimationFrame(() => { stop(); const was = n; dispatchEvent(new Event('scroll')); dispatchEvent(new Event('resize')); setTimeout(() => { if (n !== was || was < 1) console.error('still running ' + was + ' ' + n); }, 200); });` }); assert.equal(r.code, 0, r.text);
});
test('a bold headline is not called missing because the regular weight was never needed', async () => {
  const two = '@font-face{font-family:Kiln;font-weight:400;src:local("Arial")} @font-face{font-family:Kiln;font-weight:800;src:local("Arial Black"),local("Arial Bold"),local("Arial")} h1{font-weight:800!important}';
  const r = await run({ css: two }); assert.equal(r.code, 0, r.text); const gone = await run({ css: '@font-face{font-family:Lost;src:url("lost.woff2")} h1{font-family:Lost!important}' }); assert.ok(gone.rules.includes('font missing'), gone.text);
});
const ROWS = (row, css) => ({ css, rest: `<section><div class="wrap"><h2>Late today</h2><ul class="late">${[['51 Chapel Walk', 'Marcus Bell', 'Copy'], ['56 Tanner Street', 'Priya Nair', 'Give to Aisha, there 14:58'], ['68 Cobden Road', 'Tom Okafor', 'Give to Tom'], ['71 Orchard Close', 'Dan Whitlock', 'Give to Sofia, there 15:00'], ['73 Mill Lane', 'Lewis Grant', 'Copy']].map(row).join('')}</ul></div></section>` });
const CELLS = ([a, b, c]) => `<li><b>${a}</b><span class="who">${b}</span><span class="act">${c}</span></li>`;
test('columns that start somewhere else on every row', async () => { const r = await run(ROWS(CELLS, '.late li{display:grid;grid-template-columns:1.6fr 1fr auto;gap:8px 24px;padding:14px 0}')); assert.match(r.text, /ragged columns: <span\.who> "Marcus Bell"/, r.text); });
test('columns that line up, a last one that ends at the edge, tags, and figures at the end of their bars are no ragged columns', async () => {
  const sub = await run(ROWS(CELLS, '.late{display:grid;grid-template-columns:1.6fr 1fr auto;column-gap:24px} .late li{grid-column:1/-1;display:grid;grid-template-columns:subgrid;padding:14px 0}')), ends = await run(ROWS(([a, b, c]) => `<li><b>${a}</b><span class="who">${b}</span><span class="act">${c}</span></li>`, '.late li{display:flex;padding:14px 0} .late b{width:300px} .late .who{width:300px} .late .act{margin-left:auto}'));
  const bars = await run(ROWS(([a, b], i) => `<li><b>${a}</b><i style="width:${(i * 37 % 60) + 8}%;height:20px;background:#111"></i><span class="n">${b}</span></li>`, '.late li{display:flex;gap:12px;align-items:center;padding:14px 0} .late b{width:260px}')), tags = await run(ROWS(([a, b, c]) => `<li><span class="tag">${a}</span><span class="tag">${b}</span><span class="tag">${c}</span></li>`, '.late li{display:flex;gap:12px;padding:14px 0}'));
  for (const r of [sub, ends, bars, tags]) assert.ok(!r.rules.includes('ragged columns'), r.text);
});
/* a site with several pages */
const site = async (pages, use) => { const dir = mkdtempSync(join(tmpdir(), 'sp-test-')); for (const f of ['base.css', 'motion.js']) copyFileSync(join(KIT, 'assets', f), join(dir, f)); for (const [f, body, title] of pages) { mkdirSync(dirname(join(dir, f)), { recursive: true }); const up = '../'.repeat(f.split('/').length - 1); writeFileSync(join(dir, f), `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${title}</title><link rel="stylesheet" href="${up}base.css"><style>@font-face{font-family:Kiln;src:local("Arial Black"),local("Arial Bold"),local("Arial")} :root{--display:Kiln;--text:Verdana} nav a{display:inline-block;padding:12px 14px} nav [aria-current]{font-weight:700}</style>${body}</html>`); }
  try { return await use(dir); } finally { rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); } };
const script = (name, dir, ...a) => new Promise((done) => execFile(process.execPath, [join(KIT, 'scripts', name), ...a], { cwd: dir }, (err, stdout, stderr) => done({ code: err?.code ?? 0, text: stdout + stderr })));
const NAV = (here) => `<header><nav aria-label="Pages">${[['index.html', 'Home'], ['fees.html', 'Fees'], ['dates.html', 'Dates']].map(([h, t]) => `<a href="${h}"${h === here ? ' aria-current="page"' : ''}>${t}</a>`).join('')}</nav></header>`;
const FRONT = `${NAV('index.html')}<main>${GOOD.hero}${GOOD.rest}</main><script src="motion.js"></script><script>${GOOD.js}</script>`;
const FEES = (head = '') => `${NAV('fees.html')}<main><section>${head || '<div class="wrap"><h1 style="font-size:52px">Fees for the year</h1></div>'}<div class="wrap"><table><tr><th scope="col">Class</th><th scope="col">Each month</th></tr><tr><td>Throwing</td><td>₹1,200</td></tr><tr><td>Glazing</td><td>₹900</td></tr></table></div></section></main>`;
const DATES = `${NAV('dates.html')}<main><section style="background:#0f5c46;color:#fff;padding-block:200px"><div class="wrap"><h1 style="font-size:120px">Dates</h1><p>When we fire.</p><p><a class="btn" href="#all" style="background:#fff;color:#111">See the dates</a></p></div></section><section id="all"><div class="wrap"><ul><li>9 January, first firing</li><li>16 January, glazing day</li></ul></div></section></main>`;
test('several pages are checked together: the front page as a front page, the inner ones for having their answer first', async () => {
  await site([['index.html', FRONT, 'Kiln'], ['fees.html', FEES(), 'Fees'], ['dates.html', DATES, 'Fees']], async (dir) => {
    const r = await script('check.mjs', dir, 'index.html', '--all'); assert.equal(r.code, 1, r.text); const part = Object.fromEntries(r.text.split(/^== /m).slice(1).map((t) => [t.split('\n')[0].trim(), t]));
    assert.match(part['index.html'], /RESULT: PASS/, r.text); assert.match(part['fees.html'], /RESULT: PASS/, r.text); assert.match(part['dates.html'], /slow start: the first \d+px/, r.text); assert.match(r.text, /same title: fees\.html, dates\.html/, r.text); assert.match(r.text, /ALL 3 PAGES: FIX \(dates\.html\)/, r.text); assert.match(r.text, /check only what failed: node check\.mjs dates\.html --inner\./, r.text); assert.ok(existsSync(join(dir, 'check', 'fees', 'sheet.jpg')) && existsSync(join(dir, 'check', 'sheet.jpg')));
  }); });
test('a link to a page that is not there, and a menu that does not say where you are', async () => {
  await site([['fees.html', FEES().replace(' aria-current="page"', ''), 'Fees'], ['index.html', FRONT, 'Kiln']], async (dir) => { const r = await script('check.mjs', dir, 'fees.html', '--inner'); assert.match(r.text, /dead link: a link goes to dates\.html/, r.text); assert.match(r.text, /where am I/, r.text); assert.ok(existsSync(join(dir, 'check', 'fees', 'sheet.jpg')) && !existsSync(join(dir, 'check', 'sheet.jpg')), 'an inner page keeps its own folder'); assert.doesNotMatch(r.text, /goes to index|nothing to look at|nothing to use/, r.text); });
});
test('a choice that is already made is not the one to try', async () => {
  const pick = (first) => ({ hero: GOOD.hero.replace(/<div id="knob"[^>]*><\/div>/, `<p><button type="button" style="height:56px;padding:0 24px" aria-pressed="${first}">Low</button> <button type="button" style="height:56px;padding:0 24px" aria-pressed="false">High</button></p>`), js: `const s = Show.spring(20, x => document.getElementById('r').setAttribute('x', x)); setTimeout(() => s.to(400), 300); Show.enter('h1', 'words'); document.querySelectorAll('.hero button,p button').forEach((b, i) => b.onclick = () => { if (i) s.to(40); });` });
  const r = await run(pick(true)); assert.ok(!r.rules.includes('does nothing'), r.text); const dead = await run(pick(false)); assert.ok(dead.rules.includes('does nothing'), dead.text);
});
test('a whole site is packed into a folder whose links still work, with what it offers to download', async () => {
  await site([['index.html', FRONT.replace('</main>', '<a href="more/kiln.html">The kiln</a> <a href="list.pdf">Prices</a> <a href="https://example.com/x.html">Elsewhere</a></main>'), 'Kiln'], ['fees.html', FEES(), 'Fees'], ['more/kiln.html', '<main><h1>Kiln</h1><a href="../index.html">Back</a></main>', 'The kiln']], async (dir) => {
    writeFileSync(join(dir, 'list.pdf'), 'pdf'); const r = await script('pack.mjs', dir, 'index.html', '--all'); assert.equal(r.code, 0, r.text); assert.match(r.text, /3 pages and 1 file to download/); for (const f of ['index.html', 'fees.html', 'more/kiln.html', 'list.pdf']) assert.ok(existsSync(join(dir, 'standalone', f)), f);
    for (const f of ['index.html', 'more/kiln.html']) { const h = readFileSync(join(dir, 'standalone', f), 'utf8'); assert.ok(!/<link rel="stylesheet"|<script src/.test(h) && h.includes('--t-hero'), f + ' still needs its files'); }
    const alone = await script('pack.mjs', dir, 'index.html'); assert.match(alone.text, /leads to 2 other pages/, alone.text);
  }); });
});
