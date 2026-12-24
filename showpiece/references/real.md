# Real: live 3D, when the user has chosen it

**Only when they asked for 3D** (SKILL.md, step 0). It looks like a very good video game, not like a photograph; if they want it to look real, photographs or film do that.
Keep the scene under 600,000 triangles (`R.weight` tells you, the check fails it above 800,000): most laptops draw with the chip inside the processor, and there a heavy
scene runs at 5 frames a second however fast it is on yours. Much glass costs as much as many triangles.

`assets/real.js` gives you one object, `Real`: real light, real materials, a camera with a lens, physics, cloth, liquid, fur,
weather, soft bodies, breaking glass, animals that walk. Nothing to download; it works from a double-click. Everything is in **metres, at true size** (a mug is .09 tall, a
house 7), because light, blur and gravity depend on it. Load it before `page.js`, and wrap `page.js` in `{ ... }` so names such as
`top` or `name` don't clash with the browser's own.

```js
{ const { stage, mat, box, cyl, lathe, tube, plate, ball, ring, sculpt, panel, outline, shards, rock, land, hills, room, many, group, print, rng, T } = Real;
const R = stage('#scene', {               // #scene: any sized element; put headline and buttons inside it, above the canvas
  place: 'studio',                        // studio, dark, window (rooms) · day, golden, dusk, overcast, night (outdoors, with a sky) · underwater · space
  backdrop: '#e9c46a',                    // rooms only: comes out exactly this colour, so match the page's background to it
  size: 1.2,                              // metres across what must be lit and shadowed. Set it every time
  at: [.8, .5, 1.6], look: [0, .2, 0], fov: 28,   // camera. fov 20 to 30 for products (calm, expensive), 45 to 60 inside rooms
  shift: [.16, 0],                        // moves the picture right by 16% of the width (desktop only) and down by the second number, to leave room for words
  ground: 'gloss',                        // polished floor with a soft reflection: products · 'shadow': only a shadow (default) · 'water' · any material name · a colour · false
  calm: .6,                               // quiets the picture behind the words that stand on it, 0 to 1. Set it whenever words lie on the scene
  blur: .3, bloom: .18, exposure: 1 });   // lens blur away from `look` (0 to 1), glow of lamps, brightness
R.add(thing); }                           // group(a, b) joins things; .position.set(x, y, z), .rotation, .scale as in three.js (T)
```

## Materials: `mat('steel')`, or `mat('paint', {color: '#0a6', roughness: .3})`

Metal: steel (brushed) chrome aluminium brass gold copper iron. Made: paint (car lacquer) plastic rubber ceramic glass frosted
paper. Building: concrete plaster brick tile asphalt stone darkstone oak walnut planks darkplanks. Soft: fabric leather. Wet: liquid (give it a colour).
Light goes into these and glows out again: skin wax fruit dough jelly ice snow (`through: 0 to 1.5` on any material does it). Rough: rock.
`size` is the width of one repeat in metres and `bump` the depth of the relief; set `size` to suit small things.
`mat.light('#ffd9a0', 5)` glows. `mat.rooms({width: 3.2, height: 3.2, lit: .5})` is a glass wall with lit, furnished-looking rooms
behind each window (uv in metres); `.light(floor)` lights a floor, `.open(x0, x1, floor)` cuts a hole to fly through.
Anything else, say how high the surface is and its two colours:
`mat.own('orange', (u, v, k) => 1 - k.cells(40) * .6 + k.noise(9) * .3, {colors: ['#d9690f', '#ff9a2e'], bump: .8, size: .08, roughness: .45})`

## Hard things

`box(w, h, d, m, {round})` centred · `cyl(r, h, m, {top})` stands on 0 · `lathe([[radius, height], ...], m, {round})` anything turned:
bottles, cups, lamps, wheels, columns; go up the outside and down the inside for a hollow one · `tube([[x,y,z], ...], r, m)` pipes, wire,
handles, frames · `plate(svgPathOrPoints, depth, m, {width, bevel, holes})` anything cut from a sheet, letters, logos, gears ·
`ball(r, m)` · `ring(R, r, m)` · `rock(size, 'rock', {seed, faces, flat})` a boulder or a pebble, never the same twice · `many(one, 300, (o, i) => { o.position.set(...); return '#colour'; })`
copies of a mesh or a whole group (a chair, a turtle); never `clone()` more than five, each is drawn alone · `print(w, h, 'TEXT' or (c, W, H) => {...}, {font, color})` a
label, dial or screen to lay on a surface · `room({w, d, h, floor, wall, back})` with a glass front; pass what is inside to `R.indoors(room)`, then light it with
`R.spot(at, to, {power: 40})` and `R.lamp(at, colour, power)`.

## Living and soft things: `sculpt(parts, material, {blend, detail})`

Clay: parts melt into each other, so animals, people, hands, fruit, bread, shoes and rocks are all possible.

```js
const cat = sculpt([
  { limb: [[0,.2,-.15], [0,.21,0], [0,.2,.13]], r: [.07,.075,.065], color: '#777' },      // a chain with its thickness along the way
  { ball: [0,.29,.2], r: .055, stretch: [1,.92,.95], color: '#777' },                     // skull
  { limb: [[.03,.33,.2], [.045,.37,.19]], r: [.02,.004], mirror: true },                  // both ears; mirror: other side of x = 0
  { limb: [[.04,.18,.12], [.04,.09,.125], [.04,.015,.13]], r: [.03,.018,.017], mirror: true, color: '#fff' },
  { ball: [0,.27,.25], r: .02, cut: true } ], 'rubber', { blend: .04, detail: 110 });     // cut scoops out. block: [x,y,z], size, turn too
```

**Get it right in this order: proportions, then joints, then surface.** Write the real sizes down first (body length, leg length, head
as a share of the height). Legs have knees and hocks; feet are longer than they are wide; a neck leans. Later parts paint over earlier ones, with a
clean edge. Eyes are separate small dark glossy `ball`s with the lids or fur kept off them. `noise` and `noiseSize` roughen rock and crust.

- Smooth bodies (a tank, a car, a vase that isn't round, a shoe): two or three long limbs, not many balls, and a `blend` of half their thickness. Wheel arches, sockets
  and flat undersides are `cut` limbs and blocks with a `blend` near 0: their edges stay crisp. `detail` 100 takes about half a second, 190 two seconds.
- Coat, grass, bristles, moss, wheat: `R.grow(cat, {n: 90000, length: .012, width: .0009, lean: [0,-.5,-.6], messy: .12, colors, wind, where: (p, n) => 0 to 1})`.
  Short and dense looks real; keep it off eyes and nose with `where`. Without `colors` it takes the body's.
- Fish, snakes, tails, ribbons: `const s = R.sway(fish, {along: 'z', side: 'x', amount: .1, waves: .7, speed: 6})`, tail at +z.
- Walking: build each leg as `group(upper, lower)` standing at its place, then
  `const w = R.walk(body, [{leg, lower, hip: [x,y,z], knee: [x,y,z], phase: 0}, ...], {speed: .8, stride: .34, path: [[x,0,z], ...]}); w.stop(); w.go(.4)`. The body faces +z; its head, legs
  and body are one group. Dogs and cats: phases 0, .5, .5, 0 (opposite corners together); people and birds: 0, .5; insects: 0, .5, 0 / .5, 0, .5.
- `R.breathe(body)` for anything alive and still. `R.watch(head, {neck: [x,y,z]})`: the head follows the pointer, and looks about by itself when nobody moves it.
- Many: `R.flock('birds' | 'fish' | 'butterflies' | 'bees', 40, {at, area: [8,2,6], size, color, speed})`: they keep together, turn together and never collide. `.to([x,y,z])` calls them somewhere.
- A model file the client gave, or one with a licence that allows it: `R.model('bike.glb', {height: 1})`.

## Made things: cut panels on a smooth shape

What separates a product from a toy is that it is **made of pieces**. Sculpt or turn one plain smooth body, then cut the pieces from its own surface:

```js
const L = mat('leather', { color: '#e8481c', size: .05 }), S = { color: '#fff6e6', length: .0026, in: .0024 };      // metres
const toe  = panel(upper, outline([[.15,.02], [.15,.1], [.09,.1], [.095,.03]], 'side'), L, { lift: .0014, stitch: S });   // drawn on the side view as [z, y]
const line = panel(sole, (p, n) => .0016 - Math.abs(p.y - .0235), mat('rubber', { color: '#e8481c' }), { lift: .0005 });  // or say how far inside a point is
```

`panel` fits the curve, has a clean raised edge and stitches if asked. Views: side (both sides), left, right, front, back `[x, y]`, top, under `[x, z]`. Use it for
shoes, bags, balls, car windows, helmets, sofas, labels round a bottle, the keys on a remote; a later panel lies on top of an earlier one. Plates with corners
(a turtle's shell, a football) take `outline(points, view, {sharp: true})` and a gap between them. Gaps round doors, lids and bonnets are a thin dark line along an outline:
`panel(body, (p, n) => .004 - Math.abs(door(p, n)), mat('rubber', { color: '#081418' }), { lift: .0006 })`. Never paint such things with `color` parts in `sculpt`; that gives soft, smudged borders and is only for skin and fur.

## Photographs for the rest of the page

The big scene is one `stage`. Everything else you show (the jars, the three rooms, the tools) is a `photo`: built the same way, lit the same way, shot
once, so it costs nothing afterwards. It steps back until the whole thing is in the picture (`fit: false` stops that). Without a `backdrop` it comes out cut out, with its shadow, ready to sit on any colour.

```js
const jar = (tone) => (R) => { R.add(lathe([...], 'glass')); R.add(lathe([...], mat('liquid', { color: tone }))); };
Real.photo('#clover', jar('#d98a1c'), { at: [0, .16, .6], look: [0, .06, 0], fov: 22, size: .3, alt: 'A jar of summer clover honey' });
```

## Physics

```js
const w = R.physics({ bounce: .2, grip: .5 });           // floor at 0 unless floor: null
w.add(crate, { mass: 4 });                               // shape 'box', 'ball', 'cylinder', or 'parts' (a group, piece by piece); fixed: true
w.push(crate, [1, 3, 0], [0, 2, 0]);                     // speed, spin      w.settle(3) lets a pile come to rest before the page shows
w.hinge(door, { at: [0, 1, 0], axis: [0, 1, 0], motor: 0 }); w.ball(lamp, { at: [0, 3, 0] }); w.spring(seat, { at: [0, 1, 0], length: .3 });
R.drag([crate], { start: (m) => ..., move: (p) => w.hold(crate, p), end: ... });   // flat: true slides along the ground
```

- **Soft things:** `const j = R.soft(mesh, {stiff: 0 to 1, damp, floor})`: jelly, dough, cushions, fruit, balloons, a tyre. `j.grab(p) .pull(p) .drop()`, `j.push([0,2,0], at)`, `j.press(.06)` squashes
  it under a plate at that height, `j.press()` lets go. Jelly .25, dough .1 with damp 2, a football .9.
- **Breaking:** `const g = shards(2, 1.2, .01, 'glass', {at: [.2,.1], pieces: 40})` is a pane already cracked from `at`, or `shards(vase, {pieces: 26})` cuts any thin thing along its cracks. Show it whole
  (the cracks are hidden until it moves), then `w.burst(g, {at: [x,y,z], power: 2})`.
- **Floating:** `const sea = w.float(0, {waves: .1, length: 3})` with `physics({floor: null})` and `ground: 'water'`: boats, buoys, ice and ducks bob, tip and right themselves. Tall things: `w.add(boat, {mass: 30, of: hull})`.
- `R.cloth(w, h, 'fabric', {pin: 'left' | 'top' | 'corners' | 'hooks' | 'none', wind: [30, 1, 6], balls: [{at: head, r: .1}], floor: 0})`: flags, curtains, dresses, sheets. `.grab(p) .pull(p) .drop() .wind([..])`
- `R.rope(a, b, 'rubber', {r, slack: 1.1})` between points or things that move.
- `const tea = R.liquid(insideProfile, mat('liquid', {color: '#7a3b10'}), {level: .4})`; put it in the cup's group; it slops when the cup moves. `tea.level = .9` fills it, `tea.stir(.4)`.
- `const s = R.pour(() => spoutPosition, material, {r: .005, push: [.1, 0, 0], until: () => tea.top().y}); s.on(); s.off();`
- `R.air('steam' | 'smoke' | 'fire' | 'sparks' | 'bubbles', {at, scale})` rises from a point; `'snow' | 'rain' | 'dust' | 'petals' | 'leaves', {at, area: [6,4,6]}` fills a space. Real causes only: steam from hot things, dust in a beam.
- `land(60, (x, z) => hills(9)(x, z) * 4, 'plaster', {color: (y, up) => up > .8 ? '#6b7f3a' : '#77706a'})`: hills, dunes, snow, seabed. `up` is 1 on the flat.
  Hills need features at least three times bigger than `size / 220`, or they turn to spikes: `hills(40)` for a 400 m field.
- `R.tree('round' | 'tall' | 'pine' | 'palm' | 'bush' | 'bare', {height: 6, leaf: ['#3f6a2a', '#7fa044'], seed: 3})`: a real forked tree with
  thousands of leaves that move in the wind; pink `leaf` is blossom, orange is autumn. Place it and `R.add` it. A wood:
  `R.add(R.forest('pine', 80, (o, i) => { o.position.set(x, H(x, z), z); o.scale.setScalar(.8 + i % 5 / 9); }, {height: 9}))`.
  **Never a ball on a stick.** Grass: `R.grow` on a small flat `land` near the camera, 60000 blades, not on the whole field.

## The camera is the storyteller

```js
R.shot('door', { at: [0, 1.6, 4], look: [0, 1.4, 0], fov: 40, via: [[2, 3, 6]] });   // name the places; via: points to pass through
R.fly('door', { time: 2.6 });                                                       // on a tap: starts and lands softly
const go = R.track(['start', 'door', 'inside']); Show.scroll('#story', go, { pin: true });   // or tied to scrolling
R.pick([tower], { over: (m, i, p) => ..., tap: (m, i, p) => ... });                  // p: where on it; i: which one of `many`
Show.handle('#dial', { change: (v) => { lid.rotation.x = -v; R.wake(); } });         // the page's own controls move real things
R.shot('evening', { at, look, hour: 'dusk' });   // the day passes on the way there: the sun travels, shadows swing, sky and reflections change (day, golden, dusk, night, overcast)
R.shot('facts', { at, look, shift: [.2, 0], calm: .7 });   // first the thing beside the words, then quiet behind them: out of focus and a little darker or lighter, following the words as they come and go
R.world('reef', { place: 'underwater', size: 4 }, (R) => {   // another place for the same camera, with its own light and things
  R.add(...); R.shot('reef', { at, look, leave: [0, .3, 2], from: [2, 3, 5] }); });
```

**One shot through several places.** `R.fly('reef')`, or `reef` in a `track`, travels there: on to `leave` in the old place (down to the water, up into the sky, up to a door or a screen), melting into the new one
from `from`. A harbour, the seabed, then orbit, without a cut. Use it for the sections of a page and the chapters of a deck, two or three worlds; never a second `stage`.

- `underwater`: nets of sunlight on everything, shafts, haze, drifting specks, the bright surface overhead. Give it a `land` in sand-coloured plaster, rocks and a `flock('fish')`. `haze: .05` sees further, `caustics: 3` is deeper.
- `space`: stars and one hard sun, no ground. `R.planet('earth' | 'mars' | 'moon' | 'rock' | 'ice' | 'gas' | 'cold' | 'lava' | 'sun', { r: 1, at, seed, spin, tilt, ring: [1.3, 2.3], clouds, colors: [five, low to high] })`
  stays sharp all the way down to its surface. `sky: { sun: [x, y, z] }` puts the sun where you want it, here or outdoors: from the side for relief, from behind for a glowing edge.

**Where a flight lands matters as much as the way there.** Put something near the lens at the end (a rail, a sill, a table edge, a hand's
work), aim at one thing, and leave a calm dark or light area where the words for that place appear. No clutter of buttons: the first screen has a
headline, a line, one button and one control over the scene.

**Every page has at least one flight,** tied to a tap or to scrolling, that shows something you could not see from where you started. Moves people remember: fly from far away right into the thing; take it apart and hang the pieces in order; go through a wall; go from
a hand's width to a mile; one long shot from start to finish. Pin one scene and change shots; don't build five scenes. **Call
`R.wake()` after changing anything outside `R.tick`.** A tick that returns `false` is over for good: give it to `R.tick` again when the thing moves
again. Flights are straight lines, so look at the frames between the stops too and put `via` points round whatever is in the way. A scroll-driven story still needs its words as real text in the page.

## Making it look real, not like a game

1. **Bevel and wear.** Nothing has knife edges. Turn repeated things a few degrees, vary size and tone 5 to 10%.
2. **The small parts sell it:** screws, seams, a stitched panel, eyelets, a label, the rim of a cup, a cable. Ten small true details beat a finer shape.
3. **It stands on something.** Contact with a table, floor or wall, with its shadow. Nothing floats without a reason.
4. **Three materials at most on one object,** one dark, one light, one that shines. Real colours are duller than you think.
5. **One main light.** Pick the `place` that suits it: metal and glass want `dark` or `studio`, food and wood `window`, buildings `dusk`, animals `golden`.
6. **Close and low.** Fill the frame, cut the edge, a long lens and a little blur.
7. **Let it rest.** When nothing moves for a moment the picture settles by itself: soft shadows, clean edges, true lens blur. So don't keep something always turning; move, then stop.

Never: glass balls, blobs, floating cubes, neon rims, particle fields, a spinning logo, wireframes.

## Look at it before you build the page

`node KIT/scripts/check.mjs index.html --object` takes seconds and shows the object from six sides in `check/object.jpg`. Do this as
soon as the object exists, and again after each fix, until a stranger would name it from any side. If a face or a hand still looks wrong after three
goes, change the shot: from behind, the back of the hand, the shadow, or the thing just used.

`R.still({width, height, shot, clear: true})` returns a PNG of the object alone, for a slide or a poster.
