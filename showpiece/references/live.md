# Live: matter that moves by itself and answers the hand

**Only when they asked for it**: something that flows, glows, burns, drifts, melts, scatters, lights up where it is touched, "like that site where the water reacts".
Never as a bonus on a bakery page. Photographs still show what is sold; Live is the place it happens in.

It can be any stuff that has no fixed shape: water, smoke, steam, perfume, ink, paint, fire, hot metal, fog on glass, light, sound, sand, snow, dust, petals, sparks, stars, honey.
It cannot be a face, a hand, a dog or a chair: photograph those (a photograph can lie *inside* the effect, below) or, if they chose 3D, `real.md`.

`assets/live.js` gives one function, `Live`. Three things run on the graphics card, and you say how they look:

- **a flow**: a real fluid, with swirls. The hand, scrolling, your own forces and a boat push it.
- **dye**: four channels the flow carries along, `d.x d.y d.z d.w`. They mean what you want: light, heat, three inks, how far a window is wiped.
- **grains**: up to 100,000 bits that the flow blows about, that fall, bounce, burn out, or gather into a word or a picture.

## Before the code, five answers

1. **What is the stuff, really?** Look at photographs of it (`photos.mjs`) before writing a line: where is it bright, where dark, how sharp are its edges, what is behind it?
   Smoke is lit from one side and thin; ink takes light *away* from white; paint mirrors a window; embers are dull red long before they are yellow.
2. **What does the hand do to it, that is true of the product?** Wipes the window and sees the view they will wake up to. Stirs the tin. Heats the steel.
3. **What is it doing when nobody touches it?** Something slow and sure, that already looks finished: a thread of smoke, a boat that goes about, drops that run down. A still, black, empty first screen is the usual failure.
4. **Where do the words stand?** The stuff thins out round them by itself (`words`); give them a side of the screen and the stuff the other.
5. **What colour is the place?** Not always black. Ink on white, sand on steel in a pale green workshop, petals on a washed blue cloth, fog over a valley. Black with one neon colour is the costume
   of this kind of page: use it only for what really is a light in the dark, and then let another part of the page be flooded with that light.

## The call

```js
const L = Live('#room', {           // an element of any size, or document.body for a layer behind the whole page. Its content stays on top
  words: '.words',                  // what must stay readable (up to 6): the stuff thins out there. hush: .85 how much; shade: .6 also darkens towards the element's background colour, for photographs
  flow: { swirl: 1,                 // curls: 0 stiff, 1 water, 2 ink and smoke
          drag: .75,                // how soon it stops: .4 air, .75 water, 2.6 paint, 3 glass
          fade: [.7, .3],           // how soon each dye goes: 3 a flash, .7 a glow, .15 ink, 0 for ever
          lift: 0 },                // d.x rises (smoke, fire 1) or sinks (below 0)
  hand: { push: 1, size: .024, dye: [.9, .6, 0, 0], burst: { n: 400, speed: .5 } },   // false: it doesn't answer. burst: grains fly off a tap
  idle: true,                       // nobody there: an unseen hand goes about, away from the words. false, or (time, aspect) => [x, y]
  wash: 0,                          // 1: scrolling stirs it too
  force: `f.y += ...;`,             // GLSL: f is added to the flow. You have p, uv, v (the flow here), d (dye), time
  matter: `d.x += ...;`,            // GLSL: change the dye at every place, every moment: a source, a cooling, a limit. dt, and c = how hard it swirls here
  look: `vec3 look(vec2 p, vec2 uv){ return ...; }`,   // GLSL: the picture. All the beauty is here
  glow: .8, exposure: 1.6,          // light bleeds; brightness beyond 1 rolls off softly. For fire and lamps; leave both out on light grounds
  values: { tip: [1.1, .3], tone: '#c4122f' },         // your own uniforms: L.v.tip = [...] at once, L.to({ tip: [...] }, 700) gliding
  scenes: { price: '#price' },      // sections: price is 0 to 1 as it fills the screen, priceAt how far through it is, priceBox its lower and upper edge
  photos: { view: '#view' },        // <img id="view"> of the page: vec3 view(uv) fills the screen with it, viewSoft(uv, 6.) out of focus
  bodies: { boat: { size: .2, speed: .34, wake: { dye: [2, 1.4, 0, 0] } } },   // goes after the hand and leaves a wake. In the look: boat = x, y, heading, speed
  shared: `float ring(vec2 q){ ... }`,                 // GLSL functions for all of the above
  grains: { ... } });               // below
```

`p` is the place in heights of the canvas (x from 0 to `aspect`, y up), `uv` from 0 to 1. For the page: `L.stir([x, y], [x2, y2], { push: [0, -.4], dye, size })`, `L.drop(x, y)`, `L.brush.dye = [...]` (what the hand
leaves from now on), `L.each((dt, time) => ...)`, `L.ok`, `L.aspect`. `L.write('h1', { dye: [5, 0, 0, 0], dur: 1.2 })` pours the headline in, exactly where it stands: `.live h1 { color: transparent }`. `L.wall('h1')` keeps it there as solid letters
that the flow goes round, and that the look can read with `letters(uv)`. Give both words, a selector, an `<img>` or `(g, w, h) => ...` (draw in white).

**In every piece of GLSL:** `dye(uv)` `dyeSoft(uv, 4.)` (blurred: glow, haze) `flow(uv)` `slope(uv)` (the ripples' tilt) `fbm(p)` `ns(p)` (noise) `curl(p)` `rot(a)` `ramp(t, c0, c1, c2, c3)` `glints(p, 34., lit, .24)` (single sparks that twinkle where it is lit)
`quiet(uv)` (1 at the words) `inside(priceBox, uv, wave)` `h1 h2 rnd` (chance) `tall` (1 on a phone). Colours run past 1 only with `exposure`.

## Grains

```js
grains: { n: 14000, size: '.002+.004*r.y',     // a radius. r is four chances, always the same for one grain
  life: [.4, 1.5],                             // seconds; leave out: for ever. In the look, age runs 0 to 1
  fall: 1.5, drag: .9, wander: .2, wrap: true, // gravity; how much the flow carries it (9: at once); drifting; comes back on the other side
  spin: 1.2,                                   // tumbles (petals, leaves, snow). Without it a grain points where it flies (sparks, rain)
  over: true,                                  // covers what is behind it (sand, petals, paper). Without it: adds light (sparks, stars)
  colors: ['#e2196b', '#ff8a1e'],
  born: `pos = tip; v = vec2(0., .4);`,        // where a new one starts
  move: `if (pos.y < 0.) v.y *= -.4;`,         // your own physics: pos, v, r, k (its number), dt
  look: `float a = smoothstep(1., .2, length(q)); c = vec4(tint, a * fadeInOut);` }   // q runs -1 to 1 over one grain; speed, age, tint
```

`L.grains.form('h1')` gathers them into the headline, `form(img, { width: .5, x: .7 })` into a picture or an SVG, in its own colours; `.free()` lets go; `.burst(x, y, { n, speed, up })`; `.colors([...])`.
A grain shaped like the thing (a petal with a vein, a flake with six arms) is what makes it look real; round dots are nobody's product.

## Four that work, to learn from

**Smoke from a stick of incense** (dark; one warm light; the smoke is lit from the left by comparing its two sides)
```js
flow: { lift: 1.1, swirl: 1.5, fade: .2, drag: .55 }, hand: { push: 1.5, size: .05, dye: [0,0,0,0] }, idle: false, exposure: 1.5, values: { tip: [1.1, .3] },
force: `f.x += .5*(ns(vec2(p.y*5.-time*.9, time*.35))-.5)*smoothstep(tip.y, tip.y+.35, p.y)*min(1., d.x*3.);`,      // rises straight, then wavers
matter: `d.x += dt*34.*exp(-pow(length((p-tip)/vec2(1.,1.6))/.0055, 2.));`,                                           // the source: small, strong, always on
look: `vec3 look(vec2 p, vec2 uv){ vec3 c = mix(vec3(.012,.022,.019), vec3(.03,.052,.045), fbm(p*1.3)); float s = dye(uv).x, e = .0035, side = dye(uv+vec2(e/aspect,0.)).x-dye(uv-vec2(e/aspect,0.)).x;
  vec3 lit = vec3(.55,.66,.68)*(.35+.65*clamp(.5-side*2.2, 0., 1.3)) + vec3(.9,.45,.15)*exp(-length(p-tip)*9.)*.6; return mix(c, lit, (1.-exp(-s*2.4))*.86); }`
```
**Ink in water** (white; each dye is one ink; ink *takes away* light, so colours darken each other)
```js
flow: { swirl: 2.2, fade: .16, drag: .35 }, hand: { push: .55, size: .017, dye: [1.5,0,0,0] }, idle: false, force: `f.y -= .42*min(1.6, d.x+d.y+d.z);`,
look: `vec3 look(vec2 p, vec2 uv){ vec3 paper = mix(vec3(.905,.925,.94), vec3(.955,.966,.974), uv.y); vec4 d = dye(uv); return paper*exp(-1.5*(vec3(3.6,1.75,.34)*d.x + vec3(.34,3.3,2.1)*d.y + vec3(3.4,.72,1.55)*d.z)); }`
```
**A fogged window** (a photograph behind it; d.x is how far it is wiped; glass doesn't flow, so the dye is put back where it was)
```js
flow: { swirl: .2, drag: 3, fade: .035 }, hand: { push: .04, size: .085, dye: [6,0,0,0] }, photos: { view: '#view' }, matter: `d.x = min(textureLod(dye_t, uv, 0.).x*exp(-dt*.035), 1.25);`,
look: `vec3 look(vec2 p, vec2 uv){ float w = smoothstep(.12, .62, dye(uv).x+.16*(fbm(p*9.)-.5)); return mix(mix(viewSoft(uv, 6.2), vec3(.86,.91,.93), .62), view(uv), w); }`   // then add drops: small lenses that shift the uv
```
**Wet paint** (thick; never mixes; a height made from the dye, and a window mirrored in it)
```js
flow: { swirl: .15, fade: 0, drag: 2.6, fine: 5e5 }, hand: { push: 1.5, size: .085, dye: [0,0,1.4,0] }, hush: 1,
matter: `if (time < .1) { vec2 q = p*1.7; q += 1.1*vec2(fbm(q+1.7), fbm(q+9.2)); d = vec4(smoothstep(.5,.53,fbm(q)), smoothstep(.62,.64,fbm(q*1.2+20.)), 0., 0.); } d.z *= exp(-dt*.7);`,
look: `float high(vec2 q){ vec4 d = dye(q); return .1*d.x+.06*d.y-.1*min(1.2, d.z); }
vec3 look(vec2 p, vec2 uv){ vec4 d = dye(uv); float e = .004; vec3 n = normalize(vec3(-.55*vec2(high(uv+vec2(e/aspect,0.))-high(uv-vec2(e/aspect,0.)), high(uv+vec2(0.,e))-high(uv-vec2(0.,e)))/(2.*e), 1.));
  vec3 c = mix(mix(vec3(.02,.4,.52), vec3(.96), smoothstep(.35,.65,d.x)), vec3(1.,.2,.36), smoothstep(.35,.65,d.y))*(.62+.5*clamp(dot(n, normalize(vec3(-.4,.7,.6))), 0., 1.));
  vec3 r = reflect(vec3(0.,0.,-1.), n); return c + .55*smoothstep(.12,.15,r.y)*smoothstep(.62,.55,r.y)*smoothstep(.4,.36,abs(r.x+.16)); }`     // a mirrored window is what makes anything look wet: chrome, honey, lacquer too
```

Directions for others. **Glowing water**: light where it is stirred (`matter`: `d.x += dt*2.6*smoothstep(3.,18.,c)*d.x`), colour by `ramp`, `glints` in it, swell from `ns`. **Fire, hot metal**: d.x is heat, cooling slowly; `ramp` from black through dull red
and orange to pale yellow, `glow`, sparks that fall. **Perfume, steam**: smoke in the bottle's colour on a pale ground. **Music, voice**: feed `L.each` with the loudness; it becomes push and dye. **Sand, sugar, salt**: grains with `over`, high `drag`, your own `move`. **Snow, leaves, confetti**: `spin`, `wrap`, a slow
`fall`. **Stars, cities at night**: grains without `over`, twinkling by `r`. **Silk, flags**: `slope(uv)` and `flow` as folds, lit from one side. **Honey, chocolate, metal**: wet paint with one colour and a sharper mirror.

## Look, then again

```
node KIT/scripts/live.mjs index.html        films it: alone, under a hand, after it, down the page, on a phone → check/live.jpg
```

Run this before the usual check, and open the picture every time. **It is not finished when it moves; it is finished when a still of it is a good photograph.** Usual faults, in the order they show:

- **Nothing there at rest.** Start the source stronger, let it run before the words arrive, give the ground a light of its own.
- **Flat neon stripes.** One colour at one strength is a marker pen. Use three or four steps of colour, dark at the edge; grain or sparks inside; light on what is near.
- **A blob, not matter.** Edges too soft or too even: more `swirl`, a smaller `size`, noise in the look at two scales, one of them fine.
- **It fills up until it is a mess.** Fade sooner when much is lit: `float all = dyeSoft(vec2(.5), 12.).x; d *= exp(-dt*4.*smoothstep(.1,.4,all));`
- **The hand does nothing you can see**, or the whole screen flashes. Both are in the script's answer.
- **Words fight it.** `words` first; then move them. The check measures them against what is really drawn there.

Rules that hold here too: one Live on a page. The headline, the price and the button are ordinary HTML on top. `html` gets the class `live` when it runs: without it (no graphics card) the page must look finished with its plain CSS: set the element's
background to the colour of the place, put a photograph of the stuff where the effect would be (`.live .instead { display: none }`), and hide "drag it", "touch it" (`html:not(.live) .hint { display: none }`). The last row of the film shows it. With reduced motion it stands still until it is touched; it does that itself. It lowers its own sharpness on slow computers; `live.mjs` tells you the speed. Names of values can't be words of the shader language or of Live
(`time`, `p`, `c`...): it says so. Tell the user in the hand-over that it is a drawn effect, not footage, and what to touch.
