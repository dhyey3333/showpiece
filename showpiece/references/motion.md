# Motion: the object moves by its own physics

Copy `assets/base.css` and `assets/motion.js` next to the page. Load `base.css` before your CSS; load `motion.js` before
`page.js`, both at the end of `<body>`. `motion.js` gives you one object, `Show`. Without it, and with reduced motion on,
everything is still visible and in its end state; keep it that way (never hide something in CSS and rely on a script to
show it).

## What to move

1. **The opening,** once: the picture is there from the first frame, the headline arrives, the object sets itself up as it would in life. Done in 2 s.
2. **The object in the visitor's hand.** It follows the finger exactly while held and settles with weight when let go.
3. **One scene tied to scrolling,** where the object does something along the page.
4. **Small answers:** a button gives when pressed, a figure rolls to its new value when the visitor changes it. A fact never counts up from zero: for a second it is false.
5. **Changes of place:** a list that is filtered rearranges itself, and a picture that is clicked grows into its own page, so nobody loses the thread.
6. **What is alive in a photograph** (`Show.alive`): fire, water, mist, leaves, a lamp. The only thing that may move without end, because it does in life.

Nothing else. No fading every section up, no floating, pulsing or spinning for ever, no cursor followers, no
parallax for its own sake. If you can't finish "it moves because...", it stays still.

**Weight is the difference between cheap and expensive motion.** Heavy things start slowly, overshoot little and
stop dead (`stiffness 90, damping 20`). Light or hanging things swing (`stiffness 160, damping 8`). Sprung or clicked
things snap (`stiffness 420, damping 26`). Things that belong together follow each other 30 to 80 ms apart, the one
nearest the hand first.

## The kit

```js
Show.enter('h1', 'words');                         // words rise from behind their line
Show.enter('.plate', 'rise', {delay: 400, gap: 70});   // also 'grow' (from its base), 'wipe' (from the left), 'draw' (SVG path)

const arm = Show.spring(0, a => el.style.transform = `rotate(${a}deg)`, {stiffness: 160, damping: 8});
arm.to(35); arm.jump(0); arm.value; arm.goal;      // retarget at any time; speed carries over

const total = Show.number('#total', v => Math.round(v) + ' kg');  total.to(120);

Show.handle('#knob', {                             // mouse, finger, arrow keys and screen readers
  min: 20, max: 200, step: 2.5, value: 100,
  axis: 'x',                                       // 'x', 'y' (up is more) or 'turn' (a dial)
  travel: 600,                                     // pixels (or degrees) for the whole range
  label: 'Weight on the bar', say: v => v + ' kilograms',
  change: v => draw(v),                            // also called once at the start
});

const cam = Show.look('#view', {                   // a camera over large photographs: see "Photographs" below
  spots: { whole: [.5, 0, 1], lamp: [.53, .56, 2.7], inside: [.4, .5, 1.2, 1] },   // across, down, how close, and which <img> (0 is the first)
  hold: [.66, .5],                                 // where on the screen a spot rests, so the words have room
  tall: { hold: [.5, .32], spots: { ... } },       // an upright screen: its own spots
  change: name => ...,                             // optional. What has data-spot="lamp" gets data-on at that spot by itself
});
cam.to('lamp'); cam.to([.2, .7, 3]);               // fly there, returns a promise
Show.scroll('#look', cam.at, {pin: true});         // or let scrolling go through all spots, resting at each
Show.flip('.yard .photo, .yard .say', () => filter());   // what stays glides to its new place, what goes fades, what comes appears
await Show.turn(() => openPage(), clickedPicture, () => pictureOnThatPage);   // one picture grows into the next page
Show.fit('h1');                                    // a headline that fills the width still fits when the web font is blocked. Before Show.enter
Show.enter('.photo', 'uncover');                   // the frame opens from the top while the picture settles inside it; on the first screen it only settles

Show.scroll('#route', p => line.style.strokeDashoffset = 1 - p);   // p goes 0 to 1 as it crosses the screen
Show.scroll('#scene', p => ..., {pin: true});      // tall section, sticky child: 0 at the top, 1 at the end
Show.film('#clip', '#story');                      // one clip of the client's own, played by scrolling. For places and flights use Film (film.md)
Show.when('#chart', () => Show.enter('#chart .bar', 'grow'));      // once, when it comes on screen
Show.map(p, 0, .4, 0, 90);                         // p from 0 to .4 becomes 0 to 90, clamped
Show.calm                                          // true with reduced motion
```

`Show.handle` turns the element into a slider for everyone: don't add another role, and don't put it on a wrapper full
of links. Move SVG parts with `setAttribute('transform', ...)` or `style.transform`; don't mix the two on one element.

## Photographs

This is what separates a professional site from a slideshow. The picture is real; the camera, and what lives in it, make it more than a picture.

- **Theirs first. Otherwise find them:** real photographs that are free for a business to use, from Wikimedia Commons, no account needed.

  ```
  node KIT/scripts/photos.mjs "pizza oven fire" "hands stretching dough" "wood stacked against wall"      three to six phrases; look at check/photos.jpg
  node KIT/scripts/photos.mjs --take 22=hero 18=fire 26=cook                                               makes photos/*.webp and the line for the footer
  ```

  Two or three plain words a phrase (`"rowing boat lake"`, not `"wooden rowing boats at a misty jetty"`): the thing, the hand, the tool, the place, the material. A real place name finds many of one spot. No feelings, no firm. Nothing good? Other words for the same thing,
  then other things from the same world. **Choose like a picture editor:** sharp, one strong subject, light you can feel, room for words, and all of them as if taken on one day; five to eight carry a page,
  and each large one is seen in one section only: a crop of the same picture further down looks as if the page ran out. Leave out: another firm's sign or logo, a rival's own room, dish or shop (its title says so), a photographer's mark, a flash in the room, a date in the corner, parked cars, bins, wires and signs in front of the thing, children, and faces the
  page would seem to call its staff or customers. Hands, backs and work say the same. The footer names the photographers (the check looks for it).
- **Their own come as they are:** 2400 px or more (3200 for one you go close into), as WebP near quality 75, width and height on every `<img>`.
- **Look at each one at full size before you write a word.** Note what is really there and where (as fractions of the picture), then write the page about that.
- **Prepare them** if they need it, with a small script (Python and Pillow, or `sharp`): blank strangers' number plates, open up black shadows where words or a close-up go, bring
  the odd one into the same light. Never change what a client's own product looks like.
- **Words go where the picture is quiet:** sky, wall, floor. A pale picture (mist, snow, a white wall) takes dark words and no shade at all; a dark one takes light words. A headline in the sky ends above the peaks and roofs; a line that runs into them looks like a mistake, even where it can be read. Set the headline's size and place from the picture (`left: 45%; font-size: calc(9.6vw - 42px)`), and
  look at 1280, 1440 and 1920 wide. On a phone the headline goes in the sky and the rest at the foot, light on dark.
- **Going close:** 2 to 3 times is plenty, and the whole and two places on each picture; from the third place on it looks like the same screen again. Four stops in all. `data-at=".53 .56"` keeps a mark on its place in the picture (a third number names the picture).
- **Several photographs, one journey:** three or four pictures of one day, one house, one meal, in the order it happens. The camera leans in and one dissolves into the next.
  Give each picture one short thing to say, on the side where nothing is going on.
- **Need a chart, a map or a hill?** Cut the shape out of a photograph of the real stuff (`clip-path: polygon(...)` on a picture) before you draw it in flat colour.
- **Before and after** is one place from one spot. Two different streets, rooms or faces are no comparison: show them side by side and say what each is.
- **A handle never leaves the screen:** keep room for half of it at both ends of its way.
- **Use the same camera again** on each item's own page: a list of points beside the photograph, and each one takes the camera there.

```html
<section id="day" class="look" style="--stops:3"><div class="view" data-object>      <!-- base.css has .look, .words, .shade and their phone forms -->
  <img src="car.webp" width="3200" height="2403" alt="..." fetchpriority="high"> <img src="cab.webp" width="2400" height="1600" alt="...">
  <div class="shade" data-spot="lamp" style="--from:90deg"></div>      <!-- a shadow on the side of the words; --shade: its colour, a very dark one from the picture; --deep and --wide only if the check asks -->
  <div class="words full" data-spot="whole" data-on><h1>...</h1><a class="btn">...</a></div>   <!-- .full: you place what is in it -->
  <div class="words right" data-spot="lamp"><h2>...</h2><p>...</p></div>
</div></section>
```
```js
const cam = Show.look('#day .view', { hold: [.66, .56], spots: { ... } });  Show.scroll('#day', cam.at, { pin: true });
```

**A living photograph.** What moves in life moves in the picture; everything else stands as still as it was. This is what makes people stop: not a slide, not a cartoon, the real thing, alive.

```js
Show.alive('#day img:first-of-type', { fire: [.56, .3, .19, .26], glow: [.62, .72, .3, .28], steam: [.55, .33, .24, .34] });   // [across, down, width, height]: the middle and size of the place, as fractions of the picture
Show.alive('.harbour img', { water: [[.3, .8, .6, .3], [.8, .85, .4, .2, 180]], clouds: [.5, .12, 1, .24] }, { strength: .7 });  // several of a kind; a fifth number turns it: 0 right, -90 up
```

| | for | place it |
|---|---|---|
| `fire` | flames in the picture: oven, stove, candle, torch, forge | round the flames with room above; only what glows moves |
| `water` | sea, river, lake, pool, a pour, wet streets with lights in them | inside the shore; turn it the way it runs |
| `mist` | fog, smoke, dust in light | over everything it passes in front of |
| `clouds` | sky | sky only, ending above roofs and trees |
| `sway` | grass, leaves, flowers, hair, cloth, flags, hanging things | the free end moves, the other holds; `-90` hangs from below, `90` from above |
| `glow` | lamps, candles, embers, neon, light on a wall near a fire | over the light and what it lights |
| `steam` | cups, pans, bread, tarmac after rain: thin steam that is added | starts on the hot thing, twice as tall as wide |

Look for it when you choose the picture: a kitchen with a flame beats one without. One or two living places in a picture, true to it: no steam on a salad, no wind indoors. Things of metal, stone and wood stay still, and so do people. It works with
`Show.look` (the living part travels with the camera) and on any `<img>`, stops off screen, and costs little. Opened as a loose file (`index.html` by double click) Chrome keeps the picture still; in `standalone.html` and on a host it lives.

**Pages inside one file:** give each item an address (`#/blue-one`), listen to `hashchange`, hide `main`, fill the item's page, and pass the change to
`Show.turn`. Keep `scrollY` when leaving and return to it; set `history.scrollRestoration = 'manual'` on the click that
leaves, or the browser puts the page somewhere else after you. Write the stock in the HTML itself, not in a script, so it is packed, printed and found.

**Speed.** Move only `transform`, `scale`, `translate`, `opacity` and `clip-path`. Change colours at once: a fading `background-color` makes Chrome stand still for
a moment the first time. No blur filters on anything large. A page like this runs at the screen's full rate on a plain office laptop; if yours
doesn't, something other than these is moving.

## Recipes

**Things that load, stack or line up.** One spring per item; the target says whether it is on or off.

```js
const items = [...document.querySelectorAll('.crate')].map((el, i) =>
  Show.spring(-900, y => el.setAttribute('transform', `translate(0 ${y})`), {stiffness: 90 + i * 6, damping: 17}));
const fill = n => items.forEach((s, i) => setTimeout(() => s.to(i < n ? 0 : -900), Math.abs(i - last) * 45));
```

**A strip that pulls, tears or prints.** A `clipPath` rectangle or a `translateY`, driven by a handle and then by a spring:
follow the finger with `.jump(v)`, and when it passes the threshold `.to(end)`.

**Something that hangs or tips.** `transform-origin` at the hinge, a low-damping spring, and a push:
`swing.to(18); setTimeout(() => swing.to(0), 120)`.

**A line that draws itself down the page.** `pathLength="1"`, `stroke-dasharray: 1`, and `Show.scroll` setting the offset.
Things along the path switch on when `p` passes them.

**A pinned scene.**

```html
<section id="scene" style="height:320vh; padding:0"><div style="position:sticky; top:0; height:100svh">...</div></section>
```
```js
Show.scroll('#scene', p => {
  lid.style.transform = `rotate(${Show.map(p, 0, .3, 0, -110)}deg)`;
  steps.forEach((s, i) => s.toggleAttribute('data-on', Math.min(2, Math.floor(p * 3)) === i));
}, {pin: true});
```
Something new every half screen, and four screens at most: nobody scrolls through one picture for longer.
Style `.step` as readable by default and only dim it with `[data-live] .step:not([data-on])`, set by the script.

**Rules of the hand.** While held, no delay and no easing. On release, a spring. If it can be dragged it also works with the
arrow keys (the kit does this). Say what to do in plain words beside it: "Drag the bar".
