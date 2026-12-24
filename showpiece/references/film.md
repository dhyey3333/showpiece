# Film: real-looking footage of any subject

Only when they ask for film or AI pictures, or when a poster's idea needs a picture nobody has taken (`poster.md`, `"shape": "tall"`). Otherwise use real photographs and bring them to life (`motion.md`): no limit, no waiting, nothing invented.

For things people would photograph and no code can fake: food, faces, animals, streets, cars on a road, rooms with
people in them, forests, crowds. You write a shot list, `film.mjs` makes the pictures and the camera flights with free public
generators, and `film.js` lets the visitor move through them. **Pictures are places where the camera rests; flights are the way between.**

## 1. Shot list, then pictures, then flights

```json
{ "look": "Photograph, 35mm lens at f/4, blue hour, wet cobbles, fine detail.",
  "spots": {
    "street":  "A narrow green shopfront seen straight on from across the street, the lit window in the middle, a baker at work behind the glass, white wall either side, no lettering",
    "counter": { "from": "street", "say": "The camera now stands at the counter inside this same shop: same shelves, same baker in the same black shirt, same warm lamps. He folds dough towards us." } },
  "flights": {
    "street>counter": "The camera glides forward at walking pace, straight through the window, past the plates, and stops at the counter. He keeps kneading.",
    "counter>oven":   { "say": "The camera turns left and follows him to the open oven; its glow fills the picture.", "seconds": 5 } } }
```

```
node KIT/scripts/film.mjs film.json --stills    pictures only: open check/film.jpg, fix the words, --again NAME for another try
node KIT/scripts/film.mjs film.json             then the flights
```

- **A place** is made from words, from another place (`from`: the same room, person or car from elsewhere), or from the
  client's own photograph (`"file": "shop.jpg"`, always the best start).
- **A flight to a name with no place of its own** (`oven` above) makes that place: it rests on its last frame. It can never mismatch.
- **`"until": 3.1`** ends a flight early, before it goes wrong, without making it again. The script says when one jumps, and where.
- Three or four places and two or three flights carry a whole page. Finished pieces are kept in the folder; only what you reword is made again.

**The free limit.** The generators are public machines with a daily allowance: roughly three pieces a day without an account, about
five minutes of machine time with a free Hugging Face account (a picture takes about 10 seconds, a flight 20 or more). So settle the
pictures first and make each flight once. When the limit is reached the script keeps what it
has, lists what is left with its exact words, and any other tool can make those pieces: saved under the listed names they are used as they are.
Two places with no flight between them dissolve with a slow push, so the page can always be finished. The user sets the token
(`HF_TOKEN`) in their own terminal; never ask for it in the chat.

## 2. Writing shots

- **Say what a camera would see,** in this order: subject and what it is doing, where the camera stands, what is behind, the light and hour,
  the weather. Then `look`: the lens and film feel, the same for every picture. Materials beat adjectives: "flour on dark slate", not "beautiful".
- **Leave room for words:** "empty wall on the left third", "plain sky above". A lone subject dead centre leaves none.
- **One place, one light.** Two ends that differ melt into each other half way. Use `from`, and repeat what must stay: clothes, hair, colour of the walls.
- **One move for one flight,** named as a camera crew would: glides forward through the doorway, sinks from the roof to the pavement, circles the
  car to the left, follows the dog along the beach, rises straight up. Say what living things do meanwhile, and where it stops.
- **Scale jumps are what people remember:** street to hand, sky to one window, the whole reef to one fish's eye, the engine through the bonnet, the seed to the field.
- They do badly: lettering and logos (ask for none; set all words in HTML), hands doing fine work close up, exact machines and maps, crowds
  of clear faces, the same face from far to near. Look for these in the sheet, at full size.

## 3. The page

```html
<section id="visit"><div class="view">
  <div id="film">
    <img data-spot="street" data-focus="50% 60%" src="street.jpg" alt="...">     <!-- data-focus: what a phone's narrow screen must keep -->
    <img data-spot="counter" src="counter.jpg" alt="...">
    <video data-from="street" data-to="counter" src="street-counter.mp4" muted playsinline preload="none"></video>
  </div>
  <div class="words" data-at="street"><h1>...</h1><a class="btn">...</a><button data-go="counter">Come inside</button></div>
  <div class="words" data-at="counter"><h2>...</h2></div>
</div></section>
<script src="film.js"></script>
```

```js
const F = Film('#film', { calm: .8 });              // calm: how far the picture gives way behind words, 0 to 1
F.scroll('#visit', ['street', 'counter', 'oven']);  // the section grows tall, the film stays on screen, scrolling flies the camera
F.go('oven').then(...);  F.spot;  F.change = (name) => ...;
```

- `data-at="counter"` shows only while the camera rests there; `data-go` flies there, forwards or backwards, over as many flights as it takes.
- Without `F.scroll` only clicks fly: a choice (which floor, which table, which car) with one flight each from the same first place is the strongest page there is.
- The film fills the screen, edge to edge; `#film` is absolute inside a box that is 100svh tall. Words sit where the picture is quiet. No boxes behind them.
- **The rest of the page belongs to the same place.** Take its colours from the picture. Lower down use the stills again, cropped close, and one thing
  to work with the hand (`Show.handle`). The film shows; the visitor still needs something to do.
- Slides: the same `#film` inside `.deck`, `data-shot="counter"` on the slides. The flights go into the PowerPoint file.

## 4. Honest footage

- The page says it, in one plain line in the footer: "The pictures and film on this page are made with AI." The licence of the video generator
  requires it and the check looks for it. When every picture is the client's own or a real stock photograph, put `data-own` on `#film` instead.
- For a real business, invented pictures of its shop, food, staff or rooms are stand-ins: say so in the hand-over and list what to photograph.
  Never make a real person, a real customer, or a result ("after" pictures, a finished building) and pass it off as true.
- The words go to public servers. No names, addresses, unreleased products or private photographs of the client's without their yes.
- The video generator's licence is free for companies under 10 million dollars a year in revenue; tell bigger clients.
