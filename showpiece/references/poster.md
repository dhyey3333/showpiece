# Posters, and anything else that is one sheet

Posters, flyers, covers, tickets, menus, social posts, for any subject. A website has a minute; a poster has two seconds and five metres. It carries **one idea, one
picture of that idea, few words**. This replaces steps 0 to 8 of SKILL.md. Read `craft.md` too, for type, colour and words.

```
- [ ] 1 Ask      three short questions, only what they have not said
- [ ] 2 Idea     five ideas in words, before any picture is looked for; keep one, write the plan
- [ ] 3 Picture  make or find the picture that shows that idea; look at it at full size
- [ ] 4 Build    cp KIT/assets/{poster.css,LICENSES.txt} .   then poster.html, with your file-writing tool
- [ ] 5 Check    node KIT/scripts/poster.mjs poster.html      then open check/poster.jpg and judge it (below); two rounds at least, four at most
- [ ] 6 Save     node KIT/scripts/poster.mjs poster.html --save     print PDF and pictures, in poster/; then by itself the rescan of those files
```

**Ask,** in one message: What is it for, and what must it say (name, date, place, price)? Where will people see it: on paper (A3 unless they say) or on a phone? Do you have a picture or a logo
that has to be on it, or anything you can't stand? Skip what they have said. If they don't know, choose, make up plausible details, and list those in the hand-over.

## The idea comes first, then its picture

Never start by searching for the product's name and laying words on what turns up: that is a stock photograph with a caption. Say in one sentence what people should *get*,
then find the sight that says it without words. Write five, each by a different way in:

- **Wrong size:** the thing as big as a house, or a town on the thing.
- **It does the verb:** the thing is caught doing what the headline says.
- **Two in one:** two things from the client's world share a shape, so one is seen as the other.
- **Letters are the thing:** they melt, stack, are cut, stitched, poured, spilled, hung out to dry; or the thing stands in for one letter that still reads.
- **One among many:** two hundred the same, and one that is not.
- **What is missing:** a hole, a shadow, an empty chair, the clean place where it stood.
- **The moment before or after:** the bite, the smoke, the wet footprints, the queue.
- **From straight above,** or from inside looking out.

Cross out the first one and any that a rival could hang up unchanged. Keep the one a child could describe after two seconds. The size of the step, for other clients (find your own):

- Chess club: a board from above, one square is an open door with light coming out. "There is a chair free on Thursdays"
- Umbrella repairs: rain falls on the whole sheet except in the shape of the letters.
- Library at night: a black tower block, one lit window, and it is the spine of a book.
- Swimming lessons: the headline stands in a pool; what is under the water line bends.

```
Costume:   what this trade's posters always look like. Not that.
Get:       the one thing they understand in two seconds
Sight:     what is on the sheet, in one sentence a painter could work from
Made as:   their photograph, letters and flat shapes, a made picture, or a found photograph (below)
Eye:       first, second, third: where it lands, where it goes, what it reads when it has come close
Headline:  2 to 7 words that finish the picture. Picture and words never say the same thing twice
What:      the plain words that say what this is ("DJ night", "hand-dipped candles", "save water"), readable from five metres. A clever headline does not do this job, and is never bent to do it
Facts:     what they must remember to come, buy or do, the one that matters most first and largest
Colours:   the ground, the ink, one more; each named after the thing it is from
Type:      one display face from craft.md, the least expected that suits; the small words in it too, or one quiet text face
```

## Made as

Whatever the idea needs; every subject can be made one of these ways, so "there was no photograph" is never a reason for a weaker idea.

- **Their own photograph,** when it is good. If it is dull, take one part of it, very large.
- **Letters and flat shapes,** drawn in SVG: talks, concerts, clubs, causes, sales, rules, anything without a thing to show, and any idea that lives in the letters. Simple outlines, true proportions,
  large, two or three colours. Repeats and patterns come from a small script on the page, with a fixed seed.
- **A made picture,** when a camera could take it but nobody has: their exact product in their colours, the wrong size, two in one. `film.mjs` makes it with free public generators; say so to them
  before you start and put "Picture made with AI" in the small print (the check asks for it). About three a day without an account, so get the words right first:
  ```json
  {
    "shape": "tall",
    "look": "Photograph, 85mm lens, soft daylight from the left, fine detail.",
    "spots": {
      "wall": "Seen straight on: <the thing, how many, which colours, of what>, standing on <what>, in the lower half of the picture; the upper half is nothing but <a plain wall of one colour>, no lettering"
    }
  }
  ```
  `node KIT/scripts/film.mjs poster.json --stills`, look at `wall.jpg` itself, `--again wall` for another try. Say where the thing stands and how much is left empty for the words: "the upper half is only wall". Count, colours and that empty part often come out
  wrong: check them. **Several of a thing are one picture** ("five red buckets, each a little different, standing on the floor in two rows"): one bucket pasted five times looks pasted. Too little room for a loud headline? `"from": "wall"` with "the same picture, the camera further back, twice as much bare wall above" is better than a small headline. It cannot write: all lettering is yours. If the limit is used up, build the same idea from found photographs laid together (a photographed record in a photographed plate: light from the same side, as sharp and as warm as each other, a shadow where one lies on the other; a flat drawing inside a photograph looks stuck on), or take the next best of the five, and tell them.
- **A found photograph** (`photos.mjs`, motion.md, "Photographs"): real places, food, animals, people, weather. Search for the *sight* in the plan, not for the product. Take 3200 px (`hero`). One that asks for a
  name gets it in the small print. Paper is darker than a screen: a dim picture turns to mud, so lift it (`filter:brightness() contrast() saturate()`) until its light parts are light, and take another if it still looks grey or brown.

Never a drawing of something solid that people know from life (a face, a dish, a car): make or find its picture.

## Building

```html
<link rel="stylesheet" href="poster.css"> …
<section class="sheet" data-size="a3">            a2 a3 a4 a5 letter tabloid a3-wide a4-wide · post square story wide · own
  <img class="ground" src="wall.jpg" alt="…">     fills the sheet and runs 3 mm past the cut
  <h1>…</h1> <p>…</p> <small>…</small>
</section>
```

- **Every size in `cqmin`** (1% of the short side), never px or mm. Headline 16 to 34, what it is 6 or more, the facts 4 to 7, small print 1.5. Few sizes and a wide gap between them.
- **Picture and words share the space.** Words sit in the picture's quiet part, or the thing stands in front of them, or they are the picture. A photograph above and a block of text below is every template there is.
- **In front of the letters:** the same picture twice, the second one over the `h1` and cut along the thing's outline: `clip-path:path(…)` or `polygon(…)`, round things with real curves (`ellipse()`, `C` in a path) or a point every 2% of the way round,
  then look at the cut at full size: corners on a round edge give it away. The letters stay readable.
- **Cut out,** to stand on any colour or in front of the letters: ask for the thing by itself (`"shape": "square"`) "on a pure white seamless background, whole, with room all round", then `node KIT/scripts/cutout.mjs bucket.jpg` writes `bucket-cut.webp`,
  see-through round the thing, its own shadow kept. Look at `check/cutout.jpg`. Never cut by hand with straight lines. Things stand on something: keep the shadow, one light for all. Flames, sparks and smoke: on pure black, laid on with `screen`.
- **Room for the words** can also come from the picture's own ground: make the `img` smaller than the sheet, let it run off three sides, and give the sheet exactly the colour of its fourth, when that side is one plain colour.
- **`.shade`** darkens a photograph under words (`--from:180deg` for the top). Never a box behind words, never a rounded button: nobody can press paper.
- **What it is** gets `data-what` on its words, 6cqmin or more, in a line of its own near the headline; in the headline only if they were there from the start. **Never change a good headline to fit them in:** "Which colour is tonight?" over eight candles
  became "Which candle is tonight?" and lost its point; "Hand-dipped candles in eight colours" under it was all it needed. From across the street a plate of food with "Now serving" is a restaurant, unless "DJ night" is there in large letters.
- **Facts in one place** with `data-facts`, 4 to 7cqmin: the day, the hour, the place, the price, or the one thing to do; the most important largest, in lines that break where the sense does, not as a row of icons. A web address people can remember; a QR code only when they give the address,
  made by a real tool and tested, 25 mm or more. No logos or partners nobody mentioned.
- **Air:** letters and things either overlap plainly or keep a clear gap, a third of the letters' height; the tail of a g on a rail looks like a mistake. The same at the sheet's edge: cut off by it, or well inside it, never just touching.
- **Edges:** let something large be cut off by the sheet. Headline letters cut on purpose get `data-cut`. Everything that touches the edge runs past it (`class="ground"`, or `inset:calc(var(--bleed)*-1)`).
- **A list** (menu, programme, prices) goes in an element with `data-list`, so the check does not count its words.
- **Another size is another layout:** a second `.sheet` on the same page with its own CSS. On a `story` the top 13% and the bottom 16% belong to the phone; a `wide` one puts beside what the tall one puts above.

## Looking

`check/poster.jpg` shows each sheet large, as a stamp, and out of focus in grey. Answer honestly before you change anything:

1. **The stamp:** can you read the headline, and does a stranger know what this is for (an event, a thing to buy, a request)? If not, bigger or fewer words.
2. **Out of focus:** one thing stands out, and it is the right one. Two or three equal spots: make one of them win.
3. **Cover the words.** Does the picture still say something, or is it only pretty? **Cover the picture.** Do the words now say everything? Then the picture is decoration; go back to the five ideas.
4. Could a rival hang it up with only the name changed? Has it been seen a hundred times? Then it is the costume.
5. Is the picture good at full size: the count, the colours, whole hands, nothing melted, sharp, no rough edges, no two things exactly alike, everything standing on something? That is what makes people say "AI".
6. Is anything there because there was room? Take it off. Empty space on purpose is strong; space left over is not.

Then every `BROKEN` and `SLOP` line. `SLOP` stays only if the user asked for that thing; tell them.

## Rescan

`--save` ends with it, by itself: the finished files are opened, not the page they came from (`SKILL.md`, step 8). Open what it lists and read every word aloud as printed: spelling, day and date belong together, price, place. Mend it in `poster.html`,
save again, which rescans again. The last thing you do is a rescan with nothing to mend.

## Hand over

The idea in one sentence, the files in `poster/` (the PDF is for the printer: 3 mm to cut off on each side, trim marked; colours are RGB, so blues and neon print a little duller; the PNG is for sending and home printers),
what you made up, whose photograph it is or that the picture is AI-made, the check's result, and what the rescan found and you mended.
