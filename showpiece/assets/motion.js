/* Showpiece motion kit: springs, a handle people can drag, scroll progress, entrances, and a camera over photographs. No dependencies.
   Everything is visible without it, and with reduced motion on it jumps straight to the end state. */
const Show = (() => {
  const calm = typeof matchMedia === 'function' ? matchMedia('(prefers-reduced-motion: reduce)') : { matches: true }; // no window on a server
  const all = (x) => typeof x === 'string' ? [...document.querySelectorAll(x)] : x instanceof Element ? [x] : [...x];
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const map = (v, a, b, c, d) => c + (clamp(v, Math.min(a, b), Math.max(a, b)) - a) / (b - a) * (d - c);

  /* const s = Show.spring(0, x => el.style.rotate = x + 'deg'); s.to(40)
     stiffness 170 / damping 22 settles calmly; damping 12 swings; stiffness 60 / damping 14 feels heavy */
  function spring(value, frame, { stiffness = 170, damping = 22, mass = 1 } = {}) {
    let x = value, v = 0, goal = value, last = 0, id = 0;
    const done = () => { x = goal; v = 0; id = 0; frame(x, 0); };
    const tick = (t) => {
      const dt = clamp((t - last) / 1000, .001, .034) / 4; last = t;
      for (let i = 0; i < 4; i++) { v += ((goal - x) * stiffness - v * damping) / mass * dt; x += v * dt; }
      const eps = Math.max(1, Math.abs(goal)) * .0008;
      if (Math.abs(goal - x) < eps && Math.abs(v) < eps * 8) return done();
      frame(x, v); id = requestAnimationFrame(tick);
    };
    frame(x, 0);
    return {
      to(g) { goal = g; if (calm.matches) return done(); if (!id) { last = performance.now(); id = requestAnimationFrame(tick); } },
      jump(g) { cancelAnimationFrame(id); goal = g; done(); },
      get value() { return x; }, get goal() { return goal; },
    };
  }

  /* Show.handle(el, {min, max, step, value, axis: 'x' | 'y' | 'turn', travel, label, say, change})
     Makes el draggable by mouse and finger, and a real slider for keyboards and screen readers.
     change(value) runs on every step, and once at the start. say(value) is what a screen reader hears. */
  function handle(el, o) {
    el = all(el)[0]; let v = o.value ?? o.min; const step = o.step ?? 1, axis = o.axis ?? 'x';
    const set = (n, quiet) => {
      n = clamp(Math.round((n - o.min) / step) * step + o.min, o.min, o.max); n = +n.toFixed(4);
      if (n === v && !quiet) return; v = n;
      el.setAttribute('aria-valuenow', v); if (o.say) el.setAttribute('aria-valuetext', o.say(v)); o.change(v);
    };
    Object.entries({ role: 'slider', tabindex: 0, 'aria-label': o.label, 'aria-valuemin': o.min, 'aria-valuemax': o.max })
      .forEach(([k, x]) => el.setAttribute(k, x));
    el.style.touchAction = axis === 'x' ? 'pan-y' : 'none'; el.style.cursor = 'grab'; el.style.userSelect = el.style.webkitUserSelect = 'none';
    let from = null; const box = () => el.getBoundingClientRect();
    const angle = (e) => { const b = box(); return Math.atan2(e.clientY - b.top - b.height / 2, e.clientX - b.left - b.width / 2) * 180 / Math.PI; };
    el.addEventListener('pointerdown', (e) => {
      el.setPointerCapture(e.pointerId); el.style.cursor = 'grabbing';
      from = { x: e.clientX, y: e.clientY, v, a: angle(e), turned: 0 };
    });
    el.addEventListener('pointermove', (e) => {
      if (!from) return; const range = o.max - o.min;
      if (axis === 'turn') {
        const a = angle(e); let d = a - from.a; d = d > 180 ? d - 360 : d < -180 ? d + 360 : d;
        from.a = a; from.turned += d; set(from.v + from.turned / (o.travel ?? 270) * range);
      } else {
        const d = axis === 'x' ? e.clientX - from.x : from.y - e.clientY;
        set(from.v + d / (o.travel ?? (axis === 'x' ? box().width : box().height)) * range);
      }
    });
    ['pointerup', 'pointercancel'].forEach((n) => el.addEventListener(n, () => { from = null; el.style.cursor = 'grab'; }));
    el.addEventListener('keydown', (e) => {
      const big = (o.max - o.min) / 5, k = { ArrowRight: step, ArrowUp: step, ArrowLeft: -step, ArrowDown: -step, PageUp: big, PageDown: -big }[e.key];
      if (k) { e.preventDefault(); set(v + k); } else if (e.key === 'Home') { e.preventDefault(); set(o.min); } else if (e.key === 'End') { e.preventDefault(); set(o.max); }
    });
    set(v, true); return { set, get value() { return v; } };
  }

  /* Show.scroll(section, p => ...): p runs 0 to 1 as the section crosses the screen, smoothed.
     {pin: true} for a tall section with a sticky child: 0 when its top reaches the top, 1 when its end arrives. Returns a function that stops it. */
  function scroll(el, frame, { pin = false, smooth = .14 } = {}) {
    el = all(el)[0]; let p = -1, id = 0;
    const goal = () => { const b = el.getBoundingClientRect(), h = innerHeight; return clamp(pin ? -b.top / Math.max(1, b.height - h) : (h - b.top) / (h + b.height), 0, 1); };
    const tick = () => { const g = goal(); p = p < 0 || calm.matches ? g : p + (g - p) * smooth; if (Math.abs(g - p) < .0005) { p = g; id = 0; } else id = requestAnimationFrame(tick); frame(p); };
    const wake = () => { if (!id) id = requestAnimationFrame(tick); };
    addEventListener('scroll', wake, { passive: true }); addEventListener('resize', wake); tick();
    return () => { removeEventListener('scroll', wake); removeEventListener('resize', wake); cancelAnimationFrame(id); };
  }

  /* Show.when(section, () => ...): once, when a quarter of it is on screen */
  function when(el, fn, amount = .25) {
    all(el).forEach((n) => { const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { io.disconnect(); fn(n); } }, { threshold: amount }); io.observe(n); });
  }

  /* const cam = Show.look('#view', { spots: { whole: [.5, .5, 1], wheel: [.41, .76, 2.6], inside: [.5, .4, 1, 1] } });
     A camera over the large photographs (<img>) in a box. A spot is [across, down, how close, which picture]: fractions of the picture, 1 = the
     picture just fills the box, pictures count from 0. cam.to('wheel') flies there; cam.at(p), p from 0 to 1, goes through all spots in order and
     rests at each: tie it to Show.scroll. Between two pictures it keeps moving in while one dissolves into the other. hold: where on the
     screen the spot sits, [.5, .5] is the middle. tall: other spots and hold for an upright box. Whatever in the box has data-at="across down picture"
     stays on that place. The picture never shows its edge. */
  function look(box, { spots, hold = [.5, .5], tall = {}, rest = .5, change } = {}) {
    box = all(box)[0]; const pics = [...box.querySelectorAll('img')].map((img) => ({ img, fit: 1, r: 1 })), names = Object.keys(spots), pins = [...box.querySelectorAll('[data-at]')].map((n) => [n, ...n.dataset.at.split(' ').map(Number)]);
    pins.forEach(([n]) => { const s = getComputedStyle(n); if (s.position === 'static') n.style.cssText += ';position:absolute;left:0;top:0'; }); if (getComputedStyle(box).position === 'static') box.style.position = 'relative';
    let W = 0, H = 0, v = null, id = 0, near = null, set = null, live = null, p = null;
    /* a view is [x, y, width, picture], in widths of its picture */
    const view = (n) => { const up = H > W, [x, y, z, k = 0] = Array.isArray(n) ? n : (up && tall.spots?.[n]) || spots[n], { fit, r } = pics[k], [hx, hy] = z <= 1.05 ? [.5, .5] : (up && tall.hold) || hold, w = W / (fit * z), h = H / (fit * z); return [clamp(x - (hx - .5) * w, w / 2, 1 - w / 2), clamp(y * r - (hy - .5) * h, h / 2, r - h / 2), w, k]; };
    /* the calmest way between two views: it draws back on a long way and leans in on a short one (van Wijk and Nuij, 2003) */
    const way = (a, b) => { const R = 1.3, dx = b[0] - a[0], dy = b[1] - a[1], d = Math.hypot(dx, dy), [w0, w1] = [a[2], b[2]];
      if (a[3] !== b[3]) { const near = (q, k) => [q[0], q[1], q[2] * k, q[3]], wide = near(b, Math.min(1.22, W / pics[b[3]].fit / b[2])), on = way(a, near(a, .8)), off = way(wide, b); return { length: 2.2, at: (t) => { const o = clamp((t - .25) / .5, 0, 1); return [...(o < 1 ? on.at(t) : off.at(t)), b[3], o * o * (3 - 2 * o), off.at(t), a[3]]; } }; }
      if (d < 1e-4) { const k = Math.log(w1 / w0); return { length: Math.abs(k) / R, at: (t) => [a[0] + dx * t, a[1] + dy * t, w0 * Math.exp(k * t), b[3]] }; }
      const e = (w, q) => (w1 * w1 - w0 * w0 + q * R ** 4 * d * d) / (2 * w * R * R * d), g = (b) => Math.log(Math.sqrt(b * b + 1) - b), r0 = g(e(w0, 1)), r1 = g(e(w1, -1)), S = (r1 - r0) / R;
      return { length: S, at: (t) => { const k = R * S * t + r0, u = w0 / (R * R * d) * (Math.cosh(r0) * Math.tanh(k) - Math.sinh(r0)); return [a[0] + dx * u, a[1] + dy * u, w0 * Math.cosh(r0) / Math.cosh(k), b[3]]; } }; };
    const put = (k, q) => { const { img, fit, r } = pics[k], s = W / q[2], w = W / s / 2, h = H / s / 2, x = clamp(q[0], w, 1 - w), y = clamp(q[1], h, r - h); img.style.transform = `translate(${W / 2 - x * s}px,${H / 2 - y * s}px) scale(${s / fit})`; img.__alive?.(); return [x, y, s]; };
    const show = (q) => { /* q: x, y, width, picture; while dissolving also how far, the coming view, the going picture */
      const mix = q.length > 4, going = mix ? q[q.length - 1] : q[3], coming = q[mix ? q.length - 4 : 3], o = mix ? q[q.length - 3] : 1; let on; if (mix && o < 1) on = put(going, q); if (!mix || o > 0) { const c = put(coming, mix ? q[q.length - 2] : q); if (!mix || o > .5) on = c; } const top = !mix || o > .5 ? coming : going; v = mix ? [...(o > .5 ? q[q.length - 2] : q).slice(0, 3), top] : q;
      if (pics.length > 1) pics.forEach(({ img }, k) => { const see = k === coming ? o : mix && k === going ? 1 : 0; img.style.visibility = see ? 'visible' : 'hidden'; img.style.opacity = see || 1; img.style.zIndex = k === coming ? 1 : 0; img.__alive?.(); });
      for (const [n, a, b, k = 0] of pins) { if (pics.length > 1) n.style.visibility = k === top ? '' : 'hidden'; if (k === top) n.style.transform = `translate(${W / 2 + (a - on[0]) * on[2]}px,${H / 2 + (b * pics[k].r - on[1]) * on[2]}px)`; } };
    const tell = (n) => { if (n !== near) { near = n; box.querySelectorAll('[data-spot]').forEach((e) => e.toggleAttribute('data-on', e.dataset.spot.split(' ').includes(n))); change?.(n); } };
    const along = () => { const n = names.length - 1, i = Math.min(n - 1, Math.floor(p * n)), u = clamp((p * n - i - rest / 2) / (1 - rest), 0, 1); tell(names[p * n - i < .5 ? i : i + 1]); show(u === 0 ? view(names[i]) : u === 1 ? view(names[i + 1]) : way(view(names[i]), view(names[i + 1])).at(u * u * (3 - 2 * u))); };
    const size = () => { W = box.clientWidth; H = box.clientHeight; if (!W || !H) return; for (const q of pics) { const { img } = q; q.r = (img.naturalHeight || +img.getAttribute('height') || 2) / (img.naturalWidth || +img.getAttribute('width') || 3); q.fit = Math.max(W, H / q.r); img.style.cssText += `;position:absolute;left:0;top:0;width:${q.fit}px;height:${q.fit * q.r}px;max-width:none;transform-origin:0 0;will-change:transform`; img.__alive?.(true); } if (live) return; if (p !== null) along(); else show(view(set ?? names[0])); };
    const cam = {
      to(n, time) { cancelAnimationFrame(id); live?.(); live = null; p = null; set = n; if (!Array.isArray(n)) tell(n); if (!v || calm.matches) { v ? show(view(n)) : size(); return Promise.resolve(); }
        const f = way(v, view(n)), D = time ?? clamp(420 + f.length * 420, 450, 1700); let t0; return new Promise((ok) => { live = ok; const go = (t) => { t0 ??= t; const k = Math.min(1, (t - t0) / D); if (k < 1) { show(f.at(k < .5 ? 4 * k ** 3 : 1 - (2 - 2 * k) ** 3 / 2)); id = requestAnimationFrame(go); } else { show(view(n)); live = null; ok(); } }; id = requestAnimationFrame(go); }); },
      at(q) { cancelAnimationFrame(id); live?.(); live = null; p = clamp(q, 0, 1); if (W) along(); }, get spot() { return near; }, size };
    new ResizeObserver(size).observe(box); pics.forEach(({ img }) => img.complete || img.addEventListener('load', size, { once: true })); size(); return cam;
  }

  /* Show.alive('#oven img', { fire: [.55, .3, .2, .24], steam: [.52, .4, .2, .3] }): the part of a photograph that moves in life, moves. The rest is untouched.
     A place is [across, down, width, height], its middle and size as fractions of the picture; several of a kind: [[...], [...]]; a fifth number turns the way it goes (degrees, 0 = right, -90 = up).
     fire: flames that are there · water: runs that way · clouds: sky only, nothing standing in it · mist: fog or smoke that passes in front of what stands there · sway: leaves, cloth, hair, hung from the side it does not point to ·
     glow: a lamp or candle that burns unevenly · steam: thin steam that is not in the picture, over something hot. strength: 1 is life, .6 calmer.
     Nothing moves off the screen, with reduced motion, or where the browser can't: the photograph is always underneath */
  const LIVES = { fire: [0, -90], water: [1, 0], clouds: [2, 0], sway: [3, -90], glow: [4, 0], steam: [5, -90], mist: [6, 0] };
  const SEE = 'attribute vec2 a;varying vec2 q;void main(){q=a;gl_Position=vec4(a*2.-1.,0.,1.);}', PAINT = `precision highp float;varying vec2 q;uniform sampler2D pic,soft;uniform vec2 way,size;uniform float t,kind,force;
float h(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*f*(f*(f*6.-15.)+10.);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float f4(vec2 p){float s=0.,a=.5;for(int i=0;i<4;i++){s+=a*n(p);p=p*2.03+vec2(17.1,9.2);a*=.5;}return s;}
vec3 at(vec2 p){return texture2D(pic,clamp(p,.002,.998)).rgb;} vec3 dim(vec2 p){return texture2D(soft,clamp(p,.02,.98)).rgb;}
float hot(vec3 c){return max(smoothstep(.42,.8,c.r)*smoothstep(.16,.42,c.r-c.b),smoothstep(.86,.98,min(c.g,c.r)));}
/* two copies carried along, each fading out before it has gone too far, so the stream never ends and never jumps */
vec3 run(vec2 p,vec2 v,float T){float a=fract(t/T),b=fract(a+.5);return mix(at(p-v*(a-.35)),at(p-v*(b-.35)),abs(1.-2.*a));}
void main(){vec2 p=vec2(q.x,1.-q.y),q0=p,c=(p-.5)*2.;float m=1.-smoothstep(.55,1.,length(c)),r=size.x/size.y;vec2 side=vec2(-way.y,way.x),s=vec2(p.x*r,p.y);vec3 k;float A=m;
if(kind<.5){float near=0.;for(int i=0;i<6;i++){near=max(near,hot(at(p-way*float(i)*.035*vec2(1./r,1.)*vec2(r>1.?1.:r,1.))));}float along=dot(p-.5,way)+.5,e=m*smoothstep(0.,.55,near)*force;
 vec2 u=s*5.-way*t*2.1;float w=(n(u)-.5)*1.3+(n(u*2.1+7.)-.5)*.7,z=n(s*3.-way*t*1.3+3.);p+=(side*w*(.035+.07*along)+way*(z-.5)*.09)*e/vec2(max(r,1.),1.);k=run(p,way*.085*e*(.5+z),.85);k*=1.+(n(vec2(t*5.,2.))-.5)*.22*e*hot(k);vec3 o=at(q0);float was=hot(o),now=hot(k);k=mix(k,o,was*(1.-now)*.8);A=m*smoothstep(.02,.3,max(now,was));}
else if(kind<1.5){if(abs(way.x)>.7){/* a surface seen lying down: ripples small and close at the far shore, wide at our feet, and light on their backs */
 float far=1./(p.y+.2),x=(p.x-.5)*r*far;vec2 u=vec2(x*5.-way.x*t*.5,far*19.+t*1.1);u+=(n(u*.31)-.5)*2.2;float w=n(u)-.5,y=n(u*vec2(2.1,1.7)+vec2(t*.8,-t*1.2))-.5,near=.3+p.y;
 p+=vec2(y*.012/max(r,1.),w*.017)*near*m*force;k=at(p);float line=pow(1.-abs(w+y*.6)*2.,7.),calmed=smoothstep(.3,.62,n(u*vec2(.13,.07)+t*.06));k*=1.+(w*.16+y*.08)*m*force*(.35+.65*calmed);k+=dim(q0)*line*.09*calmed*m*force;}
else{vec2 u=vec2(dot(s,side)*22.,dot(s,way)*6.);float w=n(u+vec2(0.,-t*1.4))-.5,y=n(u*2.3+vec2(t*.5,-t*2.))-.5;p+=(side*(w*.012+y*.005)+way*w*.008)*m*force;k=run(p,way*.09*m*force,2.);k*=1.+(w+y)*.12*m*force;}}
else if(kind<2.5){vec2 g=vec2(f4(s*2.2+t*.05),f4(s*2.2+9.-t*.04))-.5;p+=g*.05*m*force*sin(t*.35+.6);k=run(p,(way*.13+g*.05)*m*force,9.);vec3 o=at(q0),lie=dim(q0);const vec3 y=vec3(.3,.59,.11);float dark=dot(lie-o,y)*(1.-smoothstep(.02,.1,o.b-o.r));k=mix(k,lie,smoothstep(.05,.16,dot(lie-k,y)));k=mix(k,o,smoothstep(.03,.12,dark));}
else if(kind<3.5){float free=clamp(dot(p-.5,way)+.5,0.,1.),gust=.55+.45*sin(t*.5+s.x*1.5)*sin(t*.23+1.),w=sin(t*1.7+s.x*4.+s.y*3.)*.6+(n(s*3.+t*.6)-.5)*1.4;p+=side*w*gust*.022*free*m*force/vec2(max(r,1.),1.);k=at(p);}
else if(kind<4.5){k=at(p);float l=n(vec2(t*3.1,1.))*.6+n(vec2(t*9.,4.))*.4-.5,b=dot(k,vec3(.3,.59,.11));k+=k*l*.42*m*force*smoothstep(.1,.7,b);}
else if(kind>5.5){vec2 g=vec2(f4(s*1.4+t*.03),f4(s*1.4+7.-t*.025))-.5,u=s*vec2(1.5,2.6)-way*t*.06+g*.9;float w=smoothstep(.2,.86,f4(u)),a=fract(t/16.),b=fract(a+.5);vec2 v=(way*.2+g*.16)*m*force;vec3 lie=dim(p),go=mix(dim(p-v*(a-.35)),dim(p-v*(b-.35)),abs(1.-2.*a));k=at(p)+(go-lie)*.3*m;vec3 fog=go*1.12+.07;k=mix(k,fog,w*.46*m*force);k*=1.-(1.-w)*.1*m*force;}
else{float up=clamp(dot(p-.5,way)+.5,0.,1.),bend=(f4(vec2(up*2.-t*.22,3.))-.5)*.5*up;vec2 u=vec2((dot(p-.5,side)*r+bend)*3.2,up*1.9-t*.34);float w=f4(u+vec2(f4(u*1.4+t*.07),f4(u*1.4+5.-t*.1))*1.1),thin=smoothstep(.47,.86,w)*smoothstep(0.,.22,up)*(1.-smoothstep(.45,1.,up))*(1.-smoothstep(.22,.5,abs(dot(p-.5,side)+bend*.5)));A=thin*.5*force*m;k=vec3(1.,.985,.96);}
gl_FragColor=vec4(k*A,A);}`;
  /* one painter for the whole page: a browser allows only a few, and each is slow to get ready. It works off the screen, and every living part is given its picture from it.
     It gets ready while the page rests, one part after the other, so nothing stops while someone scrolls */
  const BIG = 900, rest = () => new Promise((r) => (window.requestIdleCallback ? requestIdleCallback(r, { timeout: 500 }) : setTimeout(r, 60))); let painter, line = Promise.resolve();
  const getPainter = () => (painter ??= (async () => { await rest(); const c = document.createElement('canvas'); c.width = c.height = BIG; const g = c.getContext('webgl', { premultipliedAlpha: true, antialias: false, powerPreference: 'low-power' }); if (!g) throw new Error('no WebGL');
    const pr = g.createProgram(); for (const [t, src] of [[g.VERTEX_SHADER, SEE], [g.FRAGMENT_SHADER, PAINT]]) { const o = g.createShader(t); g.shaderSource(o, src); g.compileShader(o); g.attachShader(pr, o); } g.bindAttribLocation(pr, 0, 'a'); g.linkProgram(pr);
    const later = g.getExtension('KHR_parallel_shader_compile'); while (later && !g.isContextLost() && !g.getProgramParameter(pr, later.COMPLETION_STATUS_KHR)) await new Promise((r) => setTimeout(r, 30));
    if (!g.getProgramParameter(pr, g.LINK_STATUS)) throw new Error('the painter did not start'); g.useProgram(pr); g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), g.STATIC_DRAW); g.enableVertexAttribArray(0); g.vertexAttribPointer(0, 2, g.FLOAT, false, 0, 0);
    const u = Object.fromEntries(['pic', 'soft', 'kind', 'way', 'size', 'force', 't'].map((n) => [n, g.getUniformLocation(pr, n)])); g.uniform1i(u.pic, 0); g.uniform1i(u.soft, 1);
    return { g, draw(l, t) { const { width: w, height: h } = l.c; l.tex.forEach((x, i) => { g.activeTexture(g.TEXTURE0 + i); g.bindTexture(g.TEXTURE_2D, x); }); g.viewport(0, 0, w, h); g.uniform1f(u.kind, l.kind); g.uniform2f(u.way, ...l.way); g.uniform2f(u.size, w, h); g.uniform1f(u.force, l.force); g.uniform1f(u.t, t / 1000 % 3600); g.drawArrays(g.TRIANGLE_STRIP, 0, 4); l.on.drawImage(c, 0, BIG - h, w, h, 0, 0, w, h); } }; })());
  function alive(pics, parts, { strength = 1 } = {}) {
    if (calm.matches) return () => {}; const stops = [];
    for (const img of all(pics)) { const box = img.parentElement, looks = [], list = Object.entries(parts).flatMap(([k, v]) => (Array.isArray(v[0]) ? v : [v]).map((r) => [k, r])); let id = 0, seen = false, last = 0, over = false, W = 0, H = 0;
      if (getComputedStyle(box).position === 'static') box.style.position = 'relative';
      for (const [k, [x, y, w, h, turn]] of list) { if (!LIVES[k]) throw new Error(`Show.alive: "${k}"? There is ${Object.keys(LIVES).join(', ')}`); const c = document.createElement('canvas'); c.setAttribute('aria-hidden', 'true'); c.dataset.alive = k; c.style.cssText = 'position:absolute;pointer-events:none;display:none;max-width:none'; img.after(c); looks.push({ c, k, x: x - w / 2, y: y - h / 2, w, h, turn }); }
      /* where the photograph is: carried by the camera, or simply standing in the page (cover and contain included) */
      const place = (sized) => { const s = getComputedStyle(img), carried = img.style.transformOrigin.startsWith('0'), bw = carried ? parseFloat(img.style.width) : img.offsetWidth, bh = carried ? parseFloat(img.style.height) : img.offsetHeight; if (sized || !W) { const nw = img.naturalWidth, nh = img.naturalHeight, f = s.objectFit, z = f === 'cover' ? Math.max(bw / nw, bh / nh) : f === 'contain' ? Math.min(bw / nw, bh / nh) : 0; W = z ? nw * z : bw; H = z ? nh * z : bh; const [px, py] = s.objectPosition.split(' ').map((v) => parseFloat(v) / 100), ox = (carried ? 0 : img.offsetLeft) + (bw - W) * (px || 0), oy = (carried ? 0 : img.offsetTop) + (bh - H) * (py || 0);
          for (const l of looks) { const L = ox + l.x * W, T = oy + l.y * H; l.c.style.left = L + 'px'; l.c.style.top = T + 'px'; l.c.style.width = l.w * W + 'px'; l.c.style.height = l.h * H + 'px'; l.c.style.transformOrigin = `${-L}px ${-T}px`; if (!carried && z) l.c.style.clipPath = `inset(${Math.max(0, img.offsetTop - T)}px ${Math.max(0, L + l.w * W - img.offsetLeft - bw)}px ${Math.max(0, T + l.h * H - img.offsetTop - bh)}px ${Math.max(0, img.offsetLeft - L)}px)`; } }
        for (const { c } of looks) { c.style.transform = carried ? img.style.transform : ''; c.style.opacity = img.style.opacity; c.style.visibility = img.style.visibility; c.style.zIndex = img.style.zIndex; } };
      const light = (P, l, pic) => { const { g } = P, nw = img.naturalWidth, nh = img.naturalHeight, k = Math.min(1, BIG / Math.max(l.w * nw, l.h * nh)), w = l.c.width = Math.max(2, Math.round(l.w * nw * k)), h = l.c.height = Math.max(2, Math.round(l.h * nh * k)), cut = document.createElement('canvas'); cut.width = w; cut.height = h; cut.getContext('2d').drawImage(pic, l.x * nw, l.y * nh, l.w * nw, l.h * nh, 0, 0, w, h);
        const small = document.createElement('canvas'), wide = document.createElement('canvas'); small.width = 26; small.height = Math.max(4, Math.round(26 * h / w)); small.getContext('2d').drawImage(cut, 0, 0, small.width, small.height); wide.width = 208; wide.height = small.height * 8; const wc = wide.getContext('2d'); wc.imageSmoothingQuality = 'high'; wc.drawImage(small, 0, 0, wide.width, wide.height);
        l.tex = []; for (const from of [cut, wide]) { const x = g.createTexture(); l.tex.push(x); g.activeTexture(g.TEXTURE0); g.bindTexture(g.TEXTURE_2D, x); g.texImage2D(g.TEXTURE_2D, 0, g.RGB, g.RGB, g.UNSIGNED_BYTE, from); for (const [n, v] of [[g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE], [g.TEXTURE_MIN_FILTER, g.LINEAR]]) g.texParameteri(g.TEXTURE_2D, n, v); }
        const [kind, deg] = LIVES[l.k], d = (l.turn ?? deg) * Math.PI / 180; l.kind = kind; l.way = [Math.cos(d), Math.sin(d)]; l.force = strength; l.on = l.c.getContext('2d'); l.on.globalCompositeOperation = 'copy'; P.draw(l, performance.now()); };
      let P; const tick = (t) => { if (!seen || over) { id = 0; return; } id = requestAnimationFrame(tick); if (t - last < 31 || img.style.visibility === 'hidden') return; last = t; for (const l of looks) P.draw(l, t); };
      const end = () => { over = true; cancelAnimationFrame(id); io.disconnect(); ro.disconnect(); looks.forEach((l) => { l.tex?.forEach((x) => P.g.deleteTexture(x)); l.c.remove(); }); delete img.__alive; };
      const io = new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen && !id) id = requestAnimationFrame(tick); }), ro = new ResizeObserver(() => place(true));
      const begin = () => { line = line.then(async () => { try { P = await getPainter(); await img.decode(); /* beside the page, not in its way */ for (const l of looks) { await rest(); if (over) return; light(P, l, img); } } catch (e) { return end(); } /* the page was opened as a file, or there is no WebGL: the photograph stands still */
        if (over) return end(); img.__alive = place; place(true); looks.forEach((l) => { l.c.style.display = 'block'; }); ro.observe(img); io.observe(box); }); };
      stops.push(end); img.complete && img.naturalWidth ? begin() : img.addEventListener('load', begin, { once: true }); }
    return () => stops.forEach((f) => f());
  }

  /* Show.flip(#cars .photo, #cars .say', () => { hide, show or reorder }): what stays glides to its new place, what comes fades in, what goes fades out.
     Pictures also grow or shrink on the way; words only travel, so they are never stretched. It may be called again before it has finished. */
  function flip(items, change, { time = 520 } = {}) {
    const els = all(items), box = (e) => { const b = e.getBoundingClientRect(); return b.width ? b : null; }, seen = (b) => b && b.bottom > -200 && b.top < innerHeight + 200, was = els.map(box), top = scrollY;
    els.forEach((e) => e.__flip?.cancel()); const gone = calm.matches ? [] : els.map((e, i) => { if (!seen(was[i])) return null; const c = e.cloneNode(true); c.removeAttribute('id'); c.style.cssText += `;position:absolute;left:${was[i].left + scrollX}px;top:${was[i].top + top}px;width:${was[i].width}px;height:${was[i].height}px;margin:0;pointer-events:none;z-index:1`; c.setAttribute('aria-hidden', 'true'); return c; });
    change(); if (calm.matches) return; let k = 0;
    els.forEach((e, i) => { const a = was[i], b = box(e); if (a && !b && gone[i]) { document.body.append(gone[i]); gone[i].animate([{ opacity: 1 }, { opacity: 0, transform: 'scale(.97)' }], { duration: 200, easing: 'ease-out' }).finished.then(() => gone[i].remove(), () => gone[i].remove()); return; } if (!b || (!seen(b) && !seen(a))) return;
      if (!a) { e.__flip = e.animate([{ opacity: 0, transform: 'scale(.96)' }, { opacity: 1, transform: 'none' }], { duration: time * .8, delay: 90 + 40 * k++, easing: EASE, fill: 'backwards' }); return; }
      const x = a.left - b.left, y = a.top - b.top, s = e.querySelector('img') ? a.width / b.width : 1; if (Math.abs(x) + Math.abs(y) < 1 && Math.abs(s - 1) < .004) return; e.__flip = e.animate([{ transform: `translate(${x}px,${y}px) scale(${s})`, transformOrigin: '0 0' }, { transform: 'none', transformOrigin: '0 0' }], { duration: time, easing: 'cubic-bezier(.3,.1,.1,1)' }); });
  }

  /* await Show.turn(() => { show the other page }, pictureClicked, () => pictureThere): one picture grows into its place on the next page
     while the rest changes behind it. Where the browser can't do that, the page simply changes. */
  async function turn(change, from, to) {
    const a = from && all(from)[0], name = (n, v) => { if (n) n.style.viewTransitionName = v; }; if (calm.matches || !document.startViewTransition) return void await change(); let b;
    name(a, 'show-picture'); const t = document.startViewTransition(async () => { name(a, ''); await change(); b = to?.(); b = b && all(b)[0]; name(b, 'show-picture'); }); try { await t.finished; } finally { name(a, ''); name(b, ''); }
  }

  /* Show.enter('h1', 'words'): words rise out of their line. Other kinds: 'rise', 'grow' (from its base),
     'wipe' (uncovered from the left), 'uncover' (a photograph's frame opens from the top while the picture settles), 'draw' (an SVG path is drawn). gap = ms between items, delay = ms before.
     What fills the first screen while the page opens is never hidden first: it is there at once and settles into place */
  const EASE = 'cubic-bezier(.16,1,.3,1)';
  function enter(el, kind = 'rise', { delay = 0, gap = 60, time } = {}) {
    if (calm.matches) return; let items = all(el);
    if (kind === 'words') items = items.flatMap(words);
    items.forEach((n, i) => {
      const at = { delay: delay + i * gap, fill: 'backwards', easing: EASE };
      if (kind === 'draw') { const L = n.getTotalLength(); n.animate([{ strokeDasharray: L, strokeDashoffset: L }, { strokeDasharray: L, strokeDashoffset: 0 }], { ...at, duration: time ?? 1200, easing: 'cubic-bezier(.65,0,.35,1)' }); return; }
      const k = { words: [{ transform: 'translateY(110%)' }, { transform: 'none' }], rise: [{ transform: 'translateY(28px)', opacity: 0 }, { transform: 'none', opacity: 1 }],
        uncover: [{ clipPath: 'inset(0 0 100% 0)' }, { clipPath: 'inset(0 0 0 0)' }],
        grow: [{ transform: 'scaleY(0)', transformOrigin: 'bottom' }, { transform: 'none', transformOrigin: 'bottom' }], wipe: [{ clipPath: 'inset(0 100% 0 0)' }, { clipPath: 'inset(0 0 0 0)' }] }[kind];
      const b = n.getBoundingClientRect(), T = time ?? { words: 800, uncover: 1000 }[kind] ?? 650, there = performance.now() < 4000 && b.top < innerHeight && b.width * b.height > .2 * innerWidth * innerHeight; if (there) { at.delay = 0; if (kind === 'rise') k[0] = { transform: 'translateY(4%)' }; }
      if (!there || kind !== 'uncover') n.animate(k, { ...at, duration: T });
      if (kind === 'uncover') n.querySelectorAll('img').forEach((m) => m.animate([{ scale: there ? 1.09 : 1.16 }, { scale: 1 }], { ...at, duration: T * 1.5 }));
    });
  }
  function words(h) {
    if (h.dataset.split) return [...h.querySelectorAll('[data-w]')]; h.dataset.split = 1;
    const out = [], walk = (n) => [...n.childNodes].forEach((c) => {
      if (c.nodeType === 1) return c.tagName === 'BR' ? 0 : walk(c); if (c.nodeType !== 3) return;
      const f = document.createDocumentFragment();
      c.textContent.split(/(\s+)/).forEach((w) => {
        if (!w.trim()) return f.append(w ? ' ' : '');
        const a = document.createElement('span'), b = document.createElement('span');
        a.style.cssText = 'display:inline-block;overflow:clip;overflow-clip-margin:.02em;padding:.08em .04em .16em;margin:-.08em -.04em -.16em;vertical-align:top';
        b.style.display = 'inline-block'; b.dataset.w = 1; b.textContent = w; a.append(b); f.append(a); out.push(b);
      }); c.replaceWith(f);
    }); walk(h); return out;
  }

  /* const n = Show.number(el, v => v.toFixed(0) + ' kg'); n.to(120): figures that roll to their new value */
  const number = (el, format = (v) => Math.round(v).toLocaleString(), from = 0) => { el = all(el)[0]; el.style.fontVariantNumeric = 'tabular-nums'; return spring(from, (v) => { el.textContent = format(v); }, { stiffness: 120, damping: 24 }); };

  /* Show.film(video, section): scrolling plays the video. The section is tall, the video sticky inside it. */
  function film(video, el, o) { const v = all(video)[0]; v.muted = true; v.playsInline = true; v.preload = 'auto'; v.pause(); let busy = false, want = 0; const go = () => { if (busy || !v.duration || Math.abs(v.currentTime - want) < .02) return; busy = true; v.currentTime = want; }; v.addEventListener('seeked', () => { busy = false; go(); }); v.addEventListener('loadedmetadata', go); return scroll(el, (p) => { want = p * ((v.duration || 0) - .05); go(); }, { pin: true, ...o }); }

  /* Show.fit('h1'): a headline sized to fill the width gets smaller when it does not fit, for instance when the web font never arrives */
  function fit(q) {
    for (const el of all(q)) { let was; const go = () => { el.style.fontSize = ''; const r = document.createRange(); r.selectNodeContents(el); const b = el.parentElement, s = getComputedStyle(el), left = el.getBoundingClientRect().left, room = Math.min(b.getBoundingClientRect().right, document.documentElement.clientWidth) - left - (parseFloat(s.left) || parseFloat(getComputedStyle(b).paddingRight) || 0), wide = Math.max(...[...r.getClientRects()].map((c) => c.right)) - left; if (wide > room + 1) el.style.fontSize = parseFloat(s.fontSize) * room / wide + 'px'; };
      go(); document.fonts?.ready.then(go); document.fonts?.addEventListener?.('loadingdone', go); new ResizeObserver(([e]) => { const w = Math.round(e.contentRect.width); if (w !== was) { was = w; go(); } }).observe(el.parentElement); }
  }

  /* a large photograph is unpacked beside the page, not in its way: without this a page stands still up to half a second when one first comes into view. What stands on the first screen is left alone, it must be there at once */
  if (typeof document !== 'undefined') { const beside = () => document.querySelectorAll('img:not([decoding]):not([fetchpriority=high])').forEach((i) => { if (i.getBoundingClientRect().top >= innerHeight || (i.closest('.look') && i.previousElementSibling?.tagName === 'IMG')) i.decoding = 'async'; }); beside(); if (document.readyState === 'loading') addEventListener('DOMContentLoaded', beside); }

  return { spring, handle, scroll, look, alive, flip, turn, film, when, enter, number, map, clamp, fit, get calm() { return calm.matches; } };
})();
