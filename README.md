# Showpiece

**Slide decks, posters and app screens that look designed, measured in a real browser before you see them.**
Describe the pages in a small JSON spec. Showpiece lays them out on a grid, writes an editable PowerPoint file, a
matching HTML deck, print-ready posters or responsive app screens, and then checks every page for text that
overflows, overlaps, is too small or too faint.

![Three slides (a photo cover of mountain ridges, a bold-colour number, a black keynote statement), an A3 lecture poster, a landing page and a phone dashboard, all made by Showpiece](https://raw.githubusercontent.com/dhyey3333/showpiece/main/gallery/hero.png)

<sub>Every image on this page is Showpiece's own output, unedited. Photos from Unsplash by Wladislaw Sokolowskij, Brian
Erickson, Hardial Aujla and Joel & Jasmin Førestbird.</sub>

## Install

```
pip install showpiece
```

Python 3.10 or newer. It brings `python-pptx` and `Pillow` with it. Chrome, Edge or Chromium runs the check and
makes the PDFs and PNGs; without one, decks and screens still build, unchecked, and it says so. `showpiece doctor`
checks all of this.

## Quick start

Save this as `hello.json`:

```json
{
  "name": "hello",
  "theme": {"palette": "paper", "type": "modern"},
  "slides": [
    {"layout": "cover", "title": "Support in spring", "subtitle": "Quarterly update"},
    {"layout": "statement", "text": "We answered **9 in 10** tickets within an hour."},
    {"layout": "number", "value": "4.8", "label": "average rating out of 5, from 1,200 customers"},
    {"layout": "closing", "title": "Thank you"}
  ]
}
```

```
showpiece build hello.json
```

```
built: out\hello.pptx (31 KB), out\hello.html (15 KB); 4 slides
check: 0 FAIL, 0 WARN
look at: out\contact-sheet.png
RESULT: PASS
```

`out/` now holds the PowerPoint file, the HTML deck (arrow keys to move, F for full screen), a contact sheet of
every slide and `check.json` with the result.

## What you get

| The spec has | You get |
|---|---|
| `"slides"` | a native `.pptx`: real text, real charts with their data inside, Morph transitions and click builds, editable like any deck; plus the same deck as one HTML file that plays in a browser |
| `"poster"` | A4, A3, A2, Instagram post and story versions from one spec, each re-composed for its page: PDF with vector text for the printer, PNG for posting, PPTX to edit |
| `"ui"` | dashboards, tables, detail pages, forms, settings, empty states, onboarding, sign-in, pricing and landing pages as responsive HTML, with PNGs at 1440 px and 390 px |

Every build ends with a check in headless Chrome (or Edge, or Chromium) and a contact sheet of every page. It
reports, slide by slide and size by size:

- text that runs out of its box or past the page, and text that lies on other text;
- contrast under WCAG AA, type under 12 px, tap targets under 44 px on a phone;
- slides with too many words, three slides in a row with the same layout, more than one accent on a slide, a chart
  whose title doesn't say which part it is about.

The engine never shrinks text to make it fit: it says how many words to cut.

## Gallery

Three decks in three looks: an editorial annual review (`newsprint`, `literary`), a photo-led season review
(`mono`, `editorial`) and a dark seed deck (`ink`):

![Three slides from each of three decks: a library annual review in serif type on white, a mountain hut season review with full-bleed photos, and a seed deck on bright blue and near-black](https://raw.githubusercontent.com/dhyey3333/showpiece/main/gallery/deck.png)

Charts: the bar or slice the title is about in the accent and the rest one grey; a line labelled at its end:

![Four chart slides: a column chart with one green bar, a red line chart with a note, a white bar on black, and a donut with one green slice](https://raw.githubusercontent.com/dhyey3333/showpiece/main/gallery/charts.png)

Posters in four looks: a serif lecture listing, a bold-colour number, a trail race photo with its headline in the
sky, and a condensed headline. Each spec also makes the Instagram post and story, re-composed for the phone:

![Four A3 posters: a serif lecture listing on white, a big yellow 48 on blue, a runner on a ridge with the headline in the sky, and a condensed headline for a night market on black](https://raw.githubusercontent.com/dhyey3333/showpiece/main/gallery/posters.png)

App and website screens at 1440 px and 390 px: a mountain hut network's landing page, a solar co-op's dashboard and a booking app:

![A landing page and a dashboard at desktop width, and two phone screens](https://raw.githubusercontent.com/dhyey3333/showpiece/main/gallery/screens.png)

## Why it looks designed

The engine makes the decisions that make generated slides look generated, so they come out right every time:

- **One accent, on the point.** A chart highlights the bar its title is about and leaves the rest one flat grey.
  Stats, cards and timelines mark one item. Lines are labelled at their ends, not in a legend.
- **Compositions, not a template.** 22 slide layouts, 16 of them with two or three compositions, chosen from the
  content and varied so no two neighbours look alike. A lone figure is set at keynote size, not 132 pt in a corner.
- **Type set by size.** One body size across the deck, the largest that fits every slide. Headings tighten as they
  grow and break into balanced lines; a poster headline never strands a word on a line of its own.
- **Eleven palettes with one accent each**, from a newsprint white with signal red to a full cobalt field, and six type
  pairings. A brand colour is darkened or lightened wherever text needs the contrast, so even a pale yellow works.
- **Motion with restraint.** One ease-out curve in PowerPoint and the browser; a figure that repeats grows from one
  slide into the next; headlines rise word by word; an app page's blocks enter once, in reading order, while its
  figures stay still. Nothing bounces, spins or flies in letter by letter.
- **Screens without the template tells.** No letter-in-a-square logo, no four identical KPI cards, no gradient
  under the chart, no fake browser bar. Pricing plans line up on shared rows whatever their words.

## Commands

| Command | Does |
|---|---|
| `showpiece build SPEC.json` | builds what the spec describes, checks it, writes a contact sheet |
| `showpiece build SPEC.json --out DIR` | writes to DIR instead of `out/` next to the spec |
| `showpiece build SPEC.json --formats pptx,html` | only some formats (posters also `pdf,png`; screens `html,png`) |
| `showpiece build SPEC.json --shots 2,5` | also saves slides 2 and 5 at full size |
| `showpiece build SPEC.json --no-browser` | skips the browser: no PNG or PDF, nothing measured |
| `showpiece layouts`, `posters`, `screens` | every slide, poster and screen layout with its fields, poster sizes and icon names |
| `showpiece themes` | the palettes and type pairings |
| `showpiece doctor` | checks Python, the packages and the browser |

`python -m showpiece ...` does the same. Exit codes: 0 the check passed, 1 the check failed (the files are
written), 2 a wrong command line, 3 the spec has a problem (nothing is written; the message names the field), 4
`doctor` found a problem. `check.json` has `result`, `fails`, `warns` and every finding with its slide, so a script
or an agent can act on it.

## With an AI agent

The engine is made to be driven by an agent: JSON in; files, a contact sheet to look at and a check result out.
Point your agent at `showpiece layouts` and it can write specs on its own.

The **Showpiece skill** (paid, on Agensi) is the other half. It teaches an agent to go from a brief to a finished
file: one point per slide and titles that state it, only the figures you gave, the palette and layout for the
content, presented or read motion, then reading the check and the contact sheet and fixing what they show. It has a
reference with an example of every layout and three worked examples from brief to spec.

## How it works

```
JSON spec ──> layout on a 960 x 540 pt, 12-column grid (posters and screens on their own pages)
          ──> .pptx through python-pptx (native text, charts, Morph and build timing in the slide XML)
          ──> .html for the browser (and PDF/PNG for posters, PNG for screens)
          ──> headless browser measures every box against its frame and the others, and computes contrast
          ──> contact sheet + check.json
```

Morph and click builds play in PowerPoint 2019 and Microsoft 365. Keynote and Google Slides open the file but drop
the animation. The HTML deck plays everywhere.

## Privacy

The engine makes no network calls and reads only the spec and the pictures it names. A web address in a spec is an
error, so nothing is fetched. The HTML files load their fonts from Google Fonts when opened, and the browser check
opens them, so the check needs to be online for exact measurements.

## Development

```
git clone https://github.com/dhyey3333/showpiece.git
cd showpiece
python -m pip install "python-pptx>=1.0,<2" "Pillow>=10" pytest
python -m pytest
```

`dev/` holds the test fixtures and the tools that measure fonts and compare renders.

## Licence

MIT. See [LICENSE](https://github.com/dhyey3333/showpiece/blob/main/LICENSE).
