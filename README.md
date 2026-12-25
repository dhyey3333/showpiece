# Showpiece

**A skill for Claude that designs websites, slide decks and posters around one real thing from your own world. Then it opens the finished files and fixes what is wrong.**

![First screens of six websites made by Showpiece: a lake hotel, a ramen counter, an app for landlords, a school, a courier dashboard and a budgeting app](pictures/websites.jpg)

AI pages look alike because they start from the same parts: a big headline, three cards, a purple gradient. Showpiece starts from the subject. A school site becomes a corridor of classroom doors you walk a child along. A budgeting app becomes a coin tray. The six above are its own work; the businesses in them are made up.

## Install

You need [Claude Code](https://code.claude.com/docs) (terminal or desktop app), [Node.js](https://nodejs.org) 22 or newer, and Chrome, Edge or Chromium.

```
npx skills add dhyey3333/showpiece --global --agent claude-code
```

Or by hand: download this repository and copy the folder `showpiece` into `.claude/skills` in your home folder.

Then start a new chat and ask for something:

```
/showpiece a website for my bakery in Pune
/showpiece a 12-slide pitch for my delivery startup, as a PowerPoint
/showpiece an A3 poster for our chess club, Thursdays at 7
/showpiece a site for a glassblowing studio. The molten glass glows and bends where you touch it.
```

## What it makes

- **Websites,** from one page to many: landing pages, shops, hotels, schools, portfolios. You get plain HTML, CSS and JavaScript, plus one packed file you can send to anyone.
- **Effects that answer your hand,** when you describe one: molten glass that bends, water that lights up, smoke, ink, fire, sand, petals, wet paint. They run live in the browser, and can sit behind a whole page.
- **Dashboards and app screens,** by themselves or inside a React project you already have.
- **Slide decks,** as HTML and as a real PowerPoint file.
- **Posters, flyers and social posts:** a PDF for the printer, with the extra edge it needs for cutting, and a PNG to send.

![Three posters made by Showpiece: candles in eight colours, a DJ night, and saving water in the shower](pictures/posters.jpg)

## How it works

1. **It asks first:** normal animation or 3D, your own photographs or found ones, and what you love or can't stand.
2. **It writes down one idea** that only fits you, before any code.
3. **It finds real photographs** you are free to use, and moves them gently: water runs, mist drifts, the camera leans in. 3D and flowing, glowing effects only when you ask for them.
4. **It checks the page in a real browser,** on a desktop and a phone, and names what is broken and what looks machine-made.
5. **It rescans the finished files by itself:** the website at several window sizes with its buttons pressed, the slides as PowerPoint draws them, each page of the PDF. It fixes what it finds and looks again.

## Good to know

- **It takes a while.** A full website can take the better part of an hour and uses a fair amount of your Claude plan. The rescan adds a few minutes.
- **It still misses things.** The checks find what can be measured. Look at the result yourself before you publish it.
- **It adds one check to your chat.** Once the skill is in use, Claude Code runs `showpiece/scripts/last.mjs` whenever Claude finishes a reply. If a finished file was never opened, or still has faults, Claude is sent back to it.
- **What leaves your computer:** the words used to search for photographs go to Wikimedia Commons. AI pictures, made when you ask or when a poster needs one, come from free public tools on Hugging Face, which receive the description and any picture they start from. Finished pages load their fonts from Google Fonts. The checks run on your computer.
- **Photographs it finds are stand-ins.** They are public domain, CC0 or CC BY, and the credits go on the page. Swap in your own when you have them.
- **The effects are drawn, not filmed.** They can be any stuff that flows, burns or scatters, but not a believable face or animal; those are photographs. They were tested on one laptop with a fast and a slow graphics chip and at phone sizes, not yet on a real phone.
- **Tested on Windows 11** with Claude Code, plain websites and one React project. Mac, Linux, Next.js, Vue and Svelte are untested. Rescanning a `.pptx` needs PowerPoint or LibreOffice.

## The old version

Version 1 was a Python tool that built slides, posters and app screens from a JSON file. It is still on PyPI (`pip install showpiece`), and its code is under the tag [`v1.4.1`](https://github.com/dhyey3333/showpiece/tree/v1.4.1). The folder `gallery` is only here for its PyPI page.

## Tests

```
node --test tests/last.test.mjs tests/rescan.test.mjs tests/poster.test.mjs
node --test tests/live.test.mjs
node --test tests/check.test.mjs
```

They open real browsers, so give them some minutes, and run `check.test.mjs` with no other browser tests beside it. `src` holds the source of the two bundled scripts, `real.js` (3D) and `film.js`.

## Licence and credits

MIT, see [LICENSE](LICENSE). `real.js` contains [three.js](https://github.com/mrdoob/three.js) and [cannon-es](https://github.com/pmndrs/cannon-es), both MIT; their licences are in `showpiece/assets/LICENSES.txt`.

Photographs above, cropped: [Aleš Krivec](https://commons.wikimedia.org/wiki/File:Lake_Bohinj_2015.jpg), [Andy Li](https://commons.wikimedia.org/wiki/File:Tonkotsu_Ramen_-_Goemon_Ramen_Bar_2023-06-06.jpg), [Mutney](https://commons.wikimedia.org/wiki/File:Colourful_terraced_houses,_Station_Road,_St_Blazey,_Cornwall_-_February_2024.jpg) and [Robjersey](https://commons.wikimedia.org/wiki/File:A_full_plate_Assame_Food_Thali.jpg) (all CC0), [Evan-Amos](https://commons.wikimedia.org/wiki/File:12in-Vinyl-LP-Record-Angle.jpg) (public domain). The candles and the buckets were made with AI.
