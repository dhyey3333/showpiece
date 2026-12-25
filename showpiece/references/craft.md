# Craft: type, colour, layout, drawing, words

## Type

One display face with a character that belongs to the object, one quiet text face. Load them from Google Fonts with
only the weights you use and `display=swap`. Every face here exists there:

| The object is | Display | Text |
|---|---|---|
| heavy, metal, loaded, sport | Archivo (`wdth,wght@125,800`), Anybody, Dela Gothic One, Bowlby One | Archivo, Public Sans |
| tall, stacked, posters, shutters, freight | Big Shoulders, Saira Extra Condensed, Barlow Condensed | Barlow, Hanken Grotesk |
| soft, risen, rounded, for children | Gabarito, Lilita One, Caprasimo, Gluten | Figtree, Onest |
| stamped, printed, workshop, tickets | Alfa Slab One, Zilla Slab, Hepta Slab, Rubik Mono One | Zilla Slab, Schibsted Grotesk |
| precise, measured, technical | Familjen Grotesk, Martian Mono, Funnel Display, Host Grotesk | Host Grotesk, Spline Sans Mono |
| written, bookish, read slowly | Young Serif, Vollkorn, Literata, Newsreader, Petrona | Literata, Hanken Grotesk |
| dressed up, glossy, high contrast | Bodoni Moda, Gloock | Instrument Sans, Figtree |
| odd, warm, irregular | Bricolage Grotesque, Averia Serif Libre, Chivo | Bricolage Grotesque, Atkinson Hyperlegible Next |

- Set the headline at `--t-hero` or `--t-mega`, line height .86 to .98, letter-spacing -.02 to -.045em for wide faces
  and 0 for condensed ones. Break it by hand with `<br>` so each line is a phrase.
- Three sizes on a screen, no more, and far apart: 120 / 26 / 18, not 48 / 32 / 24 / 18 / 16. Beside a large headline text under 20px looks like a footnote.
- Text 18px or more, 45 to 65 characters a line. Nothing under 14px, on a phone either; text inside an SVG shrinks
  with it, so put labels in HTML over the drawing, or draw a second, phone-shaped viewBox.
- No tiny spaced-out capitals above headings. If the section needs a label, the heading isn't doing its job.

## Colour

- Take colours from the object and its place as they really are, then push them a little: wet slate and moss, tomato
  tins, a green baize table, oxidised copper, pink insulation foam, a hospital corridor, fired clay, carbon paper, a
  squash court, sea at 7 am, chalk line on red brick. Name the thing first, then pick the hex. Two pages for two clients
  should never share a palette.
- One colour owns the page. Give it whole sections, edge to edge, not only buttons. A second is for contrast. The ink is a
  very dark version of the main colour, not black. If the first screen is white or grey, the object must be enormous.
- Text on colour needs 4.5 to 1 (3 to 1 when large). Yellow, orange, pink and light blue take dark ink; only deep
  colours take white.
- Not used unless the client or the object owns them: royal blue with yellow (this skill's own habit), purple or indigo, cream, beige, sand, tan or kraft paper and brown (in no section, not even as
  "the beach" or "the wood": such a thing is photographed, its colour is never a field), black with one neon (but see live.md), gradient
  text, blurred glowing blobs, glass panels.

## Layout

Set the page on `.wrap` with 12 columns when you need them. Pick a different composition for each section:

- **Object across the full width,** headline above it hard left, one line of text hanging from the right.
- **Split off centre:** 5 columns to 7, the drawing cut by the edge of the screen.
- **A single giant thing** (a figure, a word, a part of the object at 5 times its size) with a caption at its foot.
- **The object as the grid:** shelves, pigeonholes, a street plan, tracks, a rack; content sits where it would really sit.
- **A plain list,** large type, hairlines between rows, something changing beside it as the visitor moves down.
- **Pinned scene:** the drawing stays while three short texts pass and change it (see motion.md).

A list with columns has one grid: put `grid-template-columns` on the list, and give each row `grid-column: 1 / -1; display: grid; grid-template-columns: subgrid`. With an
`auto` or `fr` column on every row by itself, nothing lines up.

A pattern (tiles, dots, squared paper, holes in a wall) stops or fades where words begin; behind small text it makes every letter harder to read.

Avoid: rows of three matching cards, everything centred, icons in little squares, a chip above the headline, two
buttons side by side when one will do, a footer with invented columns of links. Vary corner radius by what the thing is
made of; metal and paper are square. Leave `--room` above and below sections, and close any screen that is mostly bare.

## Drawing

For things that are flat in life, and for marks and diagrams. When the thing is solid, photograph it (motion.md).

Simple shapes, drawn accurately and large, beat ambitious illustration. That is how good flat drawing works:

- **Pick a view that is easy to draw:** straight from the side, straight from above, or the front. No perspective.
- **Get the proportions from the real thing.** Work out its real sizes in cm or mm and use them as SVG units. A 20 kg
  plate is 45 cm across on a 2.8 cm bar; a till roll is 80 mm wide. Wrong proportions are what reads as clip art.
- **Three tones per material:** base, a darker one on the side away from the light, a lighter edge. Light comes from the
  top left everywhere. No outlines, or one outline weight everywhere; never some of each. No blur, no gradients, except
  one soft gradient on something really round.
- **Add the three details an expert would miss first:** the collar on the bar, the perforation on the ticket, the notch
  in the key, the maker's mark, the scale marks. They cost a line each and make it convincing.
- **Repeat.** Forty simple loaves on a rack, 200 bolts, a wall of tickets: build them in a loop with small differences
  (`seed` them, so the page looks the same each time). Many simple things look designed; one looks unfinished.
- **Type can be the object:** letters that fold, stack, get cut, are poured or are made of parts.
- Paper, card, metal, fabric, water, light, wood, wire, tape and food seen from above are all flat shapes. Skip
  realistic faces and hands, and anything whose appeal is texture. When the trade is about someone (a dog groomer, a
  nursery, a stable), show them on the first screen, very simply: a silhouette, a nose over the edge, a tail, paw prints.
- Put what moves in its own `<g>` with `transform-box: fill-box; transform-origin: ...` so it turns about its real hinge.
- Decorative drawings get `aria-hidden="true"`; one that carries meaning gets `role="img"` and an `aria-label`.

## Words

- Write the way the owner talks across the counter. Say what it is, what it costs, where, when.
- The headline is one sentence with the client's own noun or verb in it. Not two short sentences in rhythm ("Lift
  more. Guess less."), not a slogan any rival could use, not "X, reimagined".
- Particular beats grand: "Out of the oven at 6.40" says more than "freshly baked every day".
- Buttons say what happens: "Order for Saturday", "See the October dates".
- Cut: seamless, effortless, elevate, unlock, empower, passionate, crafted with love, next level, game-changer.
