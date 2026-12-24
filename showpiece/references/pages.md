# A site with several pages

## Plan the pages, not only the front one

One line for each before any code: `page: the question it answers: what stands on its first screen`.

- **The front page has the idea.** The object, the place, the headline and the opening are there, once.
- **An inner page answers one question,** and people came straight to it. Its first screen holds the answer: the fee table, the next three dates, the phone number, the list of
  people. The headline is one line of 40 to 64px on the page itself. No coloured band with a headline and a button that only scrolls down: that is a door in front of a door.
- **Each is built for its job.** Prices: a table and a sum they can change. People: a list that filters. Dates: the next one large, the rest below. Contact: number, hours, map link
  and form together. If two inner pages could swap their contents without anyone noticing, one of them has the wrong layout.
- **They are one house.** Same header, footer, type and colours, and the object comes back small: one part of it, its line, its label. A different part on each page, never the whole
  first scene again.

## Build

- Header and footer are written once. In plain HTML make a small `build.mjs` that holds them and writes every page, and tell the client about it in the hand-over.
- Facts live in one place too (`const FEES = ...`), so the price on the front page is the price in the table.
- The header lists every page in the same order everywhere and marks the present one with `aria-current="page"`. On a phone: two rows at most, or one button that opens the list.
- Every page has its own `<title>` that begins with its own name, and links between pages are plain relative ones (`fees.html`).
- Opening a page is quick: nothing flies in on inner pages. The browser itself can cross-fade between them:
  `@media (prefers-reduced-motion:no-preference){@view-transition{navigation:auto}}` in the shared styles.

## Check and pack

```
node KIT/scripts/check.mjs index.html --all      the front page and every page it leads to; inner ones by the rules for inner pages. A minute for three pages: run it in the background
node KIT/scripts/check.mjs fees.html contact.html --inner     after a fix, only the pages that failed; the whole site once more at the end
node KIT/scripts/pack.mjs index.html --all       writes the folder standalone/ with every page complete in itself, links included
```

Packing ends with the rescan (SKILL.md, step 8), by itself: every packed page, used in six window sizes. Two minutes for ten pages, so pack in the background.

Look at each page's own `sheet.jpg` (`check/fees/sheet.jpg`), then put the first screens side by side in your mind: one house, and each room for its own purpose? In the hand-over,
send the whole `standalone` folder: one page of it alone has dead links.
