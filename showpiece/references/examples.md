# Bad and good, side by side

The habits a generated page falls back on, and what to write in their place. The names in brackets are the check's own.
The good ones show the size of the step, for one invented client each: never paste them, find your client's version.

## Words

| Never | Instead | Why |
|---|---|---|
| `Lift more. Guess less.` [two-beat slogan] | `Load the bar, we do the sum` | one true sentence, with the client's own verb |
| `Elevate your morning with artisan bakes` [stock words] | `Out of the oven at 6.40` | a rival cannot say it |
| `Get started` / `Learn more` | `Book Saturday's class` / `See the October dates` | says what happens next |
| `Loved by 10,000+ happy customers` [is it true?] | `Two of us, one kiln, since March` | nobody is invented |
| `No results.` | `No cars under £9,000 today. [Show all 14]` | says what is so, and gives the way back |

## Layout

**Three matching cards** [row of equal boxes]

```html
<!-- never -->
<div class="grid-3"><div class="card"><i>✨</i><h3>Fast</h3><p>…</p></div> … </div>
<!-- instead: the thing itself large, the rest as a plain list -->
<img src="sill.webp" alt="New steel let into the sill"><ul class="rows"><li><b>Sills cut out and replaced</b> <span>two days, £640</span></li> … </ul>
```

**A small label above every heading** [little spaced capitals]

```html
<p class="eyebrow">OUR PROCESS</p><h2>How it works</h2>            <!-- never -->
<h2>Four firings, five weeks, one bowl</h2>                         <!-- instead: the heading does the work -->
```

**A timid first screen** [timid headline, small words, nothing to look at]

```css
h1{font-size:48px} .hero p{font-size:16px;color:#777}               /* never */
h1{font-size:var(--t-hero)} .hero p{font-size:var(--t-lead)}        /* instead: 120 beside 26 */
```

## Pictures

```html
<!-- never: a box round the words, a drawing that stands in for a photograph -->
<div style="background:rgba(0,0,0,.6);border-radius:16px;padding:32px">…</div>
<!-- instead: a real photograph, the words where it is quiet, the kit's shade that fades without an edge -->
<img src="yard.webp" alt="Two old Land Rovers in a wet yard at dusk"><i class="shade" data-on></i><h1>…</h1>
```

## Motion

```js
gsap.utils.toArray('section').forEach(s => fadeUp(s));               // never: every section floats up the same way
Show.number('#cars', v => Math.round(v), 0).to(312);                 // never: a fact that counts up is false for a second [counts up]
Show.flip('.car', () => list.append(...sorted));                     // instead: the list rearranges because someone sorted it
```

```css
.hero-photo{animation:fade 1s .5s backwards}                         /* never: a blank page first [starts empty] */
```
Instead `Show.enter('.hero-photo', 'uncover')`: the picture is there and settles; only the words arrive.

## For everyone, and with real content

**Something only a mouse can press** [mouse only]

```html
<div class="tile" onclick="open(3)">Glazed bowl</div>                <!-- never -->
<button class="tile" data-item="3">Glazed bowl</button>              <!-- instead; a link when it goes to a page -->
```

**A field that names itself only while it is empty** [no label]

```html
<input placeholder="Your email">                                     <!-- never -->
<label for="mail">Your email</label><input id="mail" type="email" autocomplete="email">
```

**A picture nobody described** [no description]

```html
<img src="IMG_2041.jpg">    <img src="bowl.webp" alt="image">        <!-- never -->
<img src="bowl.webp" alt="A blue bowl with a thumb-print in the glaze">     <!-- what is in it, a few words -->
<img src="grain.webp" alt="">                                        <!-- only decoration: empty, but there -->
```

**The outline taken away** [no focus mark]

```css
:focus{outline:none}                                                 /* never */
.tile:focus-visible{outline:3px solid var(--ink);outline-offset:4px} /* instead, or leave base.css alone */
```

**A box the size of the sample name** [long names]

```css
.row{display:flex;height:48px;white-space:nowrap}                    /* never */
.row{display:flex;gap:16px;min-height:48px} .row>*{min-width:0}      /* instead: a long name takes a second line */
```

**A list that goes blank** [empty list]

```js
list.replaceChildren(...found.map(row));                             // never on its own
none.hidden = found.length > 0;                                      // instead: say so, and offer the button that clears the search
```

**Half a dark mode** [contrast … in dark mode]

```css
@media (prefers-color-scheme:dark){body{background:#14181a}}         /* never: the ink is still dark */
@media (prefers-color-scheme:dark){:root{--page:#14181a;--ink:#eef2f3}}     /* instead: page and ink together, then look at it */
```
Only when they ask for one, or their product has one. A page built on a place has its own light.
