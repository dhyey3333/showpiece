/* The part of the check that asks: does the page work for everyone, and with content that is not the sample?
   Pictures described, fields and buttons named, everything reachable with the keyboard, longer names, empty lists, dark mode.
   check.mjs runs INSIDE in the page (after its own tools, window.__sp) and keyboard() from outside, with real key presses. */

export const INSIDE = () => {
  const { shown, name, block, texts } = __sp.tools, nap = (ms) => new Promise((r) => setTimeout(r, ms)), css = getComputedStyle;
  const off = (e) => e.closest('[aria-hidden=true],[inert],[hidden]'), laid = (e) => e.getClientRects().length > 0;
  const reach = (e) => !e.disabled && e.tabIndex >= 0 && e.matches('a[href],button,input,select,textarea,summary,iframe,audio,video,[tabindex],[contenteditable]');
  const by = (e) => (e.getAttribute('aria-labelledby') || '').split(/\s+/).map((i) => i && document.getElementById(i)?.textContent).join(' ');
  /* textContent, not innerText: words in a scene that is not on now still name their button */
  const said = (e) => [e.getAttribute('aria-label'), by(e), e.title, e.textContent, ...[...e.querySelectorAll('img[alt],[aria-label]')].map((x) => x.alt || x.getAttribute('aria-label'))].some((t) => t?.trim());

  /* ---- what a screen reader hears ---- */
  __sp.names = () => {
    const res = [], say = (...a) => res.push(a), all = (q) => [...document.querySelectorAll(q)].filter((e) => laid(e) && !off(e));
    const file = (e) => { const s = e.currentSrc || e.src || ''; return s && !s.startsWith('data:') ? ` (${decodeURIComponent(s.split(/[?#]/)[0].split('/').pop()).slice(0, 40)})` : ''; }, pics = all('img').filter((e) => e.getBoundingClientRect().width > 2 && !/^(none|presentation)$/.test(e.getAttribute('role') || ''));
    for (const e of pics) {
      const alt = e.getAttribute('alt'), other = e.getAttribute('aria-label') || by(e).trim();
      if (alt === null && !other) say('BROKEN', 'no description', `${name(e)}${file(e)} has no alt text; say what is in the picture in a few words, or alt="" when it is only decoration`);
      else if (alt && /\.(jpe?g|png|webp|avif|gif|svg)$|^(img|dsc|image|photo|picture|untitled)[\s_-]*\d*$/i.test(alt.trim())) say('BROKEN', 'no description', `the alt text of ${name(e)} is "${alt.slice(0, 40)}"; say what is in the picture`);
    }
    for (const e of all('[role=img]')) if (e.tagName !== 'IMG' && !e.getAttribute('aria-label')?.trim() && !by(e).trim() && !e.querySelector('title')) say('BROKEN', 'no description', `${name(e)} is marked as a picture but has no aria-label saying what it shows`);
    const large = pics.filter((e) => { const b = e.getBoundingClientRect(); return b.width * b.height > .12 * innerWidth * innerHeight; }); if (large.length && !pics.some((e) => e.alt.trim() || e.getAttribute('aria-label'))) say('WEAK', 'pictures not described', `all ${pics.length} pictures have empty alt text; the ones that show something people came for need a description`);
    for (const e of all('input,select,textarea')) if (!/^(hidden|submit|button|reset|image)$/.test(e.type) && ![...(e.labels || [])].some((l) => l.textContent.trim()) && !e.getAttribute('aria-label')?.trim() && !by(e).trim() && !e.title) say('BROKEN', 'no label', `<${e.tagName.toLowerCase()}${e.name || e.id ? ' ' + (e.name || e.id) : ''}> has no label${e.placeholder ? `; "${e.placeholder.slice(0, 30)}" is only a placeholder and vanishes when people type` : ''}. Put a <label> above it`);
    for (const e of all('a[href],button,summary,[role=button],[role=link],[role=slider],[role=switch],[role=tab],[role=checkbox]')) if (!e.matches('input') && !said(e)) say('BROKEN', 'no name', `${name(e)}${e.id ? ' #' + e.id : ''} has no words a screen reader can say; add an aria-label that says what it does`);
    return res;
  };

  /* ---- things only a mouse can work ---- */
  __sp.mouse = () => {
    const res = [], group = '[role=tablist],[role=radiogroup],[role=listbox],[role=menu],[role=menubar],[role=toolbar],[role=grid]';
    for (const e of document.querySelectorAll('body *')) {
      if (/^(CANVAS|OPTION|IFRAME)$/.test(e.tagName) || !shown(e) || !laid(e) || off(e) || e.closest('label,[disabled],[aria-disabled=true]')) continue;
      const hand = css(e).cursor === 'pointer' && css(e.parentElement).cursor !== 'pointer'; if (!hand && !e.matches('button,[role=button],[role=link],[role=slider],[role=switch],[role=checkbox]')) continue;
      let up = e; while (up && !reach(up)) up = up.parentElement; if (up || [...e.querySelectorAll('*')].some(reach)) continue;
      const g = e.closest(group); if (g && [g, ...g.querySelectorAll('*')].some(reach)) continue; /* arrow keys move inside a group: one stop for all of it is right */
      res.push(['BROKEN', 'mouse only', `${name(e)} can be clicked but the Tab key never reaches it; make it a <button> or a link. If a button nearby does the same, give this one aria-hidden="true"`]);
    }
    return res;
  };

  /* ---- one press of Tab: where are we, and can people see it? ---- */
  const LOOK = ['outlineStyle', 'outlineWidth', 'outlineColor', 'boxShadow', 'borderTopColor', 'borderTopWidth', 'borderBottomColor', 'backgroundColor', 'backgroundSize', 'color', 'fill', 'stroke', 'textDecorationLine', 'transform', 'scale', 'translate', 'opacity', 'filter'];
  const look = (e) => { const near = [e, e.parentElement, e.parentElement?.parentElement, e.nextElementSibling, ...(e.labels || []), ...[...e.querySelectorAll('*')].slice(0, 8)].filter(Boolean); return near.flatMap((x) => [undefined, '::before', '::after'].map((p) => { const s = css(x, p); return LOOK.map((k) => s[k]).join(); })).join('|'); };
  const ring = (e) => { const s = css(e); return s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0 && !/, 0\)$|^transparent$/.test(s.outlineColor); };
  const insight = (e) => [e, ...(e.labels || [])].some((x) => { const b = x.getBoundingClientRect(); return shown(x) && b.width > 1 && b.height > 1 && b.bottom > 0 && b.right > 0 && b.top < innerHeight && b.left < innerWidth; });
  const met = new Set(); let before = null, stay = 0;
  __sp.focus = async () => {
    const e = document.activeElement; if (!e || e === document.body || e === document.documentElement) return { end: true };
    stay = e === before ? stay + 1 : 0; before = e; if (stay > 2 && !/^(IFRAME|VIDEO|AUDIO)$/.test(e.tagName) && !/^(date|time|month|week|datetime-local)$/.test(e.type)) return { end: true, f: ['BROKEN', 'keyboard trap', `Tab gets stuck on ${name(e)}; people without a mouse cannot go on from there`] };
    if (stay) return {}; if (met.has(e)) return { end: true }; met.add(e);
    if (!insight(e)) { await nap(900); if (!insight(e)) return { f: ['WEAK', 'focus out of sight', `Tab goes to ${name(e)} while it is hidden or off the screen; hide it with visibility: hidden until its scene is on, or bring the scene there when it gets the focus`] }; }
    if (ring(e)) return {};
    await nap(260); const on = look(e); e.blur(); await nap(260); const not = look(e); e.focus({ preventScroll: true });
    return on === not ? { f: ['BROKEN', 'no focus mark', `nothing shows when Tab reaches ${name(e)}; keep the outline from base.css, or give :focus-visible a mark of its own`] } : {};
  };
  __sp.slider = () => { const e = [...document.querySelectorAll('[role=slider]')].find((x) => x.tabIndex >= 0 && shown(x) && !x.matches('input')); if (!e) return null; if (document.activeElement !== e) e.focus(); return { n: name(e) === '<div>' ? `the slider "${e.getAttribute('aria-label') || ''}"` : name(e), v: `${e.getAttribute('aria-valuenow')}|${e.getAttribute('aria-valuetext')}` }; };

  /* ---- lists: rows and cards that hold a client's own content ---- */
  /* folded away: inside something that is closed, so nobody sees it now */
  const folded = (e) => { for (let a = e.parentElement; a && a !== document.body; a = a.parentElement) if (/hidden|clip/.test(css(a).overflowY) && a.getBoundingClientRect().height < 6) return true; return false; };
  const lists = () => [...document.querySelectorAll('main *, body > div *')].filter((p) => p.children.length > 2 && !p.matches('main,body,h1,h2,svg *') && !p.closest('nav,header,footer,[data-object],h1,h2,svg') && !off(p) && shown(p) && !folded(p)).map((p) => {
    const k = [...p.children].filter((c) => shown(c) && c.getBoundingClientRect().height > 8), like = k.filter((c) => c.tagName === k[0].tagName && c.classList[0] === k[0].classList[0] && /^(LI|TR|DIV|ARTICLE|A|FIGURE|DT)$/.test(c.tagName) && !c.querySelector('h1,h2') && c.textContent.trim().length > 2);
    return { p, k: like, all: k.length, tag: like[0]?.tagName, cls: like[0]?.classList[0] }; }).filter((l) => l.k.length > 2 && l.k.length >= .6 * l.all); /* of those on show: a long list often starts with its first few */

  /* a price, a time, a date or a distance does not turn into a long name */
  const figure = (t) => /\d/.test(t) && !/\p{L}{3}/u.test(t.replace(/\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|mon|tue|wed|thu|fri|sat|sun)[a-z]*\b|\b(mins?|minutes?|hrs?|hours?|days?|weeks?|months?|years?|secs?|miles?|each|per|from|left|gbp|usd|inr|lakh|crore)\b/gi, ''));

  /* ---- a client types a longer name than the sample ---- */
  __sp.stretch = async (phone) => {
    const res = [], W = document.documentElement.clientWidth, where = phone ? ' on a phone' : '', rolls = (e, p) => { for (let a = e; a && a !== document.body; a = a.parentElement) if (/auto|scroll/.test(css(a).overflowX) && a.scrollWidth > a.clientWidth) return true; return false; };
    const boxes = (e) => { const r = document.createRange(); r.selectNodeContents(e); return [...r.getClientRects()].filter((b) => b.width > 2 && b.height > 2); };
    const try1 = []; for (const l of lists()) for (const item of l.k.slice(0, 2)) { /* the name of a row: its largest line with letters in it */
      const leaf = [item, ...item.querySelectorAll('*')].filter((e) => shown(e) && !e.closest('svg,select,dt,th,[aria-hidden=true]') && [...e.childNodes].some((n) => n.nodeType === 3 && /\p{L}{3}/u.test(n.textContent)) && !figure(e.textContent)).sort((a, b) => parseFloat(css(b).fontSize) - parseFloat(css(a).fontSize))[0];
      if (leaf && !try1.some((t) => t.leaf === leaf)) try1.push({ l, item, leaf, n: name(leaf) }); }
    const faults = (t) => { /* each as [kind, by how much] */ const o = [], b = boxes(t.leaf); if (!b.length) return o; const right = Math.max(...b.map((x) => x.right)), low = Math.max(...b.map((x) => x.bottom)), i = t.item.getBoundingClientRect(), box = t.l.p.getBoundingClientRect(), free = rolls(t.item);
      if (!free && right > W + 2) o.push(['runs off the screen', right - W]); else if (!free && (right > i.right + 3 || i.right > box.right + 3)) o.push(['runs out of its box', Math.max(right - i.right, i.right - box.right)]); if (low > i.bottom + 4 && css(t.item).display !== 'inline') o.push(['runs out below its box', low - i.bottom]);
      for (let a = t.leaf; a && a !== t.l.p.parentElement; a = a.parentElement) { const s = css(a), r = a.getBoundingClientRect(); if (/hidden|clip/.test(s.overflowX + s.overflowY) && s.textOverflow !== 'ellipsis' && !(+s.webkitLineClamp > 0) && !a.querySelector('[data-object]') && (right > r.right + 3 || low > r.bottom + 4)) { o.push(['is cut off', Math.max(right - r.right, low - r.bottom)]); break; } }
      const mine = block(t.leaf); for (const q of texts()) { if (!t.l.p.contains(q.el) || t.leaf.contains(q.el) || block(q.el) === mine || mine.contains(q.el) || q.el.contains(t.leaf)) continue; if (b.some((x) => q.boxes.some((y) => Math.min(x.right, y.right) - Math.max(x.left, y.left) > 4 && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > .35 * Math.min(x.height, y.height)))) { o.push(['runs into the words beside it', 0]); break; } }
      return o; };
    for (const t of try1) t.was = faults(t).map((f) => f[0]);
    for (const t of try1) { const n = [...t.leaf.childNodes].find((n) => n.nodeType === 3 && /\p{L}{3}/u.test(n.textContent)), size = parseFloat(css(t.leaf).fontSize); n.textContent = n.textContent.trimEnd() + (size > 40 ? ' and a longer name' : ' from Thiruvananthapuram, second edition with a longer name '); }
    await nap(250); const told = new Set();
    for (const t of try1) { if (!t.leaf.isConnected || told.has(t.l.p)) continue; const f = faults(t).find((f) => !t.was.includes(f[0])); if (!f) continue; told.add(t.l.p);
      res.push(['BROKEN', 'long names', `with a longer name ${t.n} ${f[0]}${f[1] > 1 ? ` by ${Math.round(f[1])}px` : ''}${where}; let it wrap (min-width: 0 on grid and flex children, no fixed height, no nowrap) or end it with an ellipsis`]); }
    return res.slice(0, 4);
  };

  /* ---- nothing found: does the page say so? ---- */
  __sp.empties = async () => {
    const box = (l) => l.p.getBoundingClientRect(), start = lists().filter((l) => box(l).height > 100); if (!start.length) return [];
    const put = (e, v) => { Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e), 'value').set.call(e, v); for (const t of ['input', 'change']) e.dispatchEvent(new Event(t, { bubbles: true })); e.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true })); }, key = (e, k) => e.dispatchEvent(new KeyboardEvent('keydown', { key: k, bubbles: true }));
    const some = (q, n) => [...document.querySelectorAll(q)].filter((e) => shown(e) && !off(e) && !e.disabled).slice(0, n), called = (e) => [e.placeholder, e.getAttribute('aria-label'), e.name, e.id, ...[...(e.labels || [])].map((l) => l.textContent)].join(' ');
    const search = some('input[type=search],input[role=searchbox],input[type=text],input:not([type])', 40).filter((e) => e.type === 'search' || e.getAttribute('role') === 'searchbox' || /\b(search|find|filter)\b/i.test(called(e))).slice(0, 2), picks = some('select', 4).filter((e) => e.options.length > 1), slides = some('input[type=range]', 4);
    const steps = [...search.map((e) => ['BROKEN', `searching for something that is not there (${called(e).trim().slice(0, 30)})`, () => { const v = e.value; put(e, 'zzqxv'); return () => put(e, v); }]),
      ...slides.flatMap((e) => ['min', 'max'].map((m) => ['WEAK', `moving ${name(e)} to its ${m === 'min' ? 'lowest' : 'highest'}`, () => { const v = e.value; put(e, e[m] || (m === 'min' ? 0 : 100)); return () => put(e, v); }])),
      ...(picks.length + slides.length > 1 ? [['WEAK', 'choosing the narrowest of every filter at once', () => { const was = [...picks, ...slides].map((e) => [e, e.value]); picks.forEach((e) => put(e, [...e.options].at(-1).value)); slides.forEach((e) => put(e, e.min || 0)); return () => was.forEach(([e, v]) => put(e, v)); }]] : [])];
    for (const [level, what, go] of steps) {
      const words = new Set(texts().map((t) => t.t)), plain = new Set([...words].map((t) => t.replace(/\d/g, ''))), back = go(); await nap(750);
      const gone = start.find((l) => { const p = l.p.isConnected ? l.p : l.p.id ? document.getElementById(l.p.id) : null; return p ? ![...p.children].some((c) => c.tagName === l.tag && c.classList[0] === l.cls && shown(c)) : l.p.parentElement === null; });
      const fresh = texts().map((t) => t.t).filter((t) => !words.has(t) && /\p{L}{2}/u.test(t)), told = fresh.some((t) => !plain.has(t.replace(/\d/g, ''))); back(); await nap(300);
      if (gone && !told) return [[fresh.length ? 'WEAK' : level, 'empty list', `${what} empties the list and ${fresh.length ? `only "${fresh[0].slice(0, 30)}" changes` : 'leaves a blank space with no word about it'}; say that nothing fits and give a button that brings everything back`]];
    }
    return [];
  };

  /* ---- a dark mode people switch on themselves ---- */
  __sp.dark = async () => { const ground = () => css(document.body).backgroundColor + css(document.documentElement).backgroundColor, was = ground(), e = [...document.querySelectorAll('button,input[type=checkbox],[role=switch]')].find((x) => laid(x) && /\b(dark|night|light) (mode|theme)\b|\btheme\b/i.test([x.getAttribute('aria-label'), x.title, x.textContent, ...[...(x.labels || [])].map((l) => l.textContent)].join(' '))); if (!e) return false; e.click(); await nap(700); return ground() !== was; };
};

/* Tab through the page as someone without a mouse does, then work the slider with the arrows */
export const keyboard = async (send, run, add) => {
  const press = async (key, n) => { for (const type of ['rawKeyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, key, code: key, windowsVirtualKeyCode: n }); };
  await send('Emulation.setFocusEmulationEnabled', { enabled: true });
  await run("(() => { scrollTo({ top: 0, behavior: 'instant' }); const i = document.createElement('i'); i.tabIndex = -1; i.style.cssText = 'position:absolute;top:0;left:0;outline:0'; document.body.prepend(i); i.focus(); })()");
  for (let i = 0; i < 40; i++) { await press('Tab', 9); const r = await run('__sp.focus()'); if (r.f) add(...r.f); if (r.end) break; }
  const s = await run('__sp.slider()'); if (!s) return; let ok = false;
  for (const [k, n] of [['ArrowRight', 39], ['ArrowLeft', 37], ['ArrowUp', 38], ['ArrowDown', 40]]) { await press(k, n); await new Promise((r) => setTimeout(r, 120)); if ((await run('__sp.slider()'))?.v !== s.v) { ok = true; break; } }
  if (!ok) add('BROKEN', 'mouse only', `the arrow keys do nothing on ${s.n}; Show.handle answers them by itself, a slider of your own has to listen for them and set aria-valuenow`);
};
