# Slides: a deck that people watch

A deck is one place seen from several sides. Usually that is one set of large photographs or film (`film.md`: pictures alone dissolve with a slow push,
flights fly between them), one for each point; a 3D scene for the whole talk (`real.md`) only if they chose 3D. It runs in a browser, and `slides.mjs` turns it
into a real PowerPoint file. In the example the scene is 3D; with pictures, `#film` takes its place.

```html
<div class="deck"><div id="scene"></div>
  <section class="slide" data-shot="start"><h1>Coffee is mostly waiting</h1><aside>What the speaker says.</aside></section>
  <section class="slide" data-shot="cup"><p class="figure">3:40</p><p data-build>first drop to last</p></section>
  <section class="slide" data-shot="beans"><h2>Grind decides the clock</h2><p data-build="click">So buy the grinder first.</p></section>
</div>
<script src="real.js"></script><script src="page.js"></script><script src="deck.js"></script>
```

- With pictures or film: `#film` (`film.md`) in place of `#scene`, `film.js` in place of `real.js`, and `data-shot` names a picture in it.
- The canvas is always 1600 x 900 px; write CSS in px for that size. `deck.js` comes last.
- `data-shot`: a place named with `R.shot`. The same shot twice: only the words change. `data-time`: seconds for the flight (2.2).
- `data-build`: comes in after the flight. `data-build="click"`: waits for the speaker. `<aside>`: speaker notes.
- `data-key="crate"` on a picture (`img`, `svg`): the same key on the next slide glides there and changes size (Morph in PowerPoint).
- `Deck.change = (i, slide) => ...` runs on every slide: start the pour, open the lid, knock over the first domino.

`node KIT/scripts/slides.mjs index.html talk.pptx` writes the file and `slides.png`, and lists faults. Open the sheet and judge every slide.
Text stays editable; headlines in a web font become pictures (add `--editable` to keep them as text in that font). Flights are short films on slides
of their own that move on by themselves, so the file plays on any computer with PowerPoint 2019 or 365.

**Then the finished file,** `SKILL.md` step 8. When `slides.mjs` finds no fault, the rescan of the PowerPoint starts by itself. A PDF, or a PowerPoint that your own script has added charts to, needs it by hand:
`node KIT/scripts/rescan.mjs talk.pptx talk.pdf` (let `slides.mjs` write its half-finished file into `check/`: nothing there is rescanned). `slides.png` shows the browser's slides; PowerPoint breaks lines in other places, and a PDF is a file
of its own. It has PowerPoint draw them (or LibreOffice), measures where every line really landed, and shows every page large. Chart labels, dates and small print go wrong first: they sit on the photograph, on a line of the chart, or longer than the bar they name.

## What makes a talk good

1. **Write the titles first, as one story.** Read them in order: they should make the argument alone. A title says the point, not the topic.
2. **One point a slide, under 30 words.** The figure 200 to 400px, body 32px or more. The speaker says the rest: put it in `<aside>`.
3. **Shoot for the words.** Plan where the calm part of each shot is and put the words there: dark table, plain wall, sky. Use `shift` and
   `look` to move the object to the other side. Give every shot with words on it `calm: .7`; never lay a box behind text.
   Chapters can be other places and other hours: `R.world` and `hour` in `real.md`.
   **The scene carries the dull slides too.** How it works: the camera follows the box through the three places. The plan: three villages light up one
   after another. The money: the coins, crates or fuel cans it buys, counted out. At most one slide in the whole talk is type on a plain colour.
4. **Evidence is an object too.** Stack 1,200 cups, fill a glass to 62%, stand five towers as tall as five years. A plain chart is an SVG with
   the one bar that matters in colour. Never change a figure the user gave, and never invent one.
5. **Vary the distance:** wide, close, inside, from above, wide again at the end. Two slides in a row never have the same picture unless they are one step.
6. First slide: a picture people photograph. Last slide: the one thing to do next, not "Thank you".
7. **One set of edges.** The same margin left and right on every slide, and the headline in the same place at the same size: people see 8 px of jump when they click on. A slide that differs does so clearly, for a reason.
