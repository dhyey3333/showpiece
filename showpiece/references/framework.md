# In a project that already exists (React, Next.js, Vue, Svelte, Astro)

You are a guest. Read first: the package file, the global styles, three components, one finished screen. Then build with what is there.

## What comes along, and what stays home

- **Never copy `base.css`.** It sets the body, the headings and `.btn` for the whole project. Use the project's own colours, fonts, button and spacing; copy single rules
  (`.shade`, `.look`) into the new component's styles when you need them.
- `motion.js`: copy it next to the other helpers and add one last line, `export default Show;`. Then `import Show from './motion.js'`. It is safe to import on a server. Give every large `<img>` below the first screen `decoding="async"`,
  or the page stands still for a moment when it comes into view (in plain HTML `motion.js` sees to that).
- Add no package, no second style system and no new font, unless the user agrees. Pictures go where the project keeps them (`public/`, `src/assets/`).
- Change only the screen you were asked for. A shared component that needs a new size or colour gets one more option; every other screen stays as it was.
- Read names, prices and times from the project's own data, so the page follows when they change.

## Motion inside components

The kit works on elements that are on the page, so start it when the component is there, on elements inside it, and stop it when it goes:

```jsx
export default function useShow(start) {          // useShow.js. In Next.js the file that uses it begins with 'use client'
  const box = useRef(null);
  useLayoutEffect(() => start(box.current), []);  // what start returns is called when the component goes
  return box;
}

const box = useShow((el) => {
  Show.enter(el.querySelector('h1'), 'words');
  Show.handle(el.querySelector('.knob'), { min: 0, max: 5, value: 1, label: 'Grade', change: setGrade });
  return Show.scroll(el.querySelector('.route'), (p) => { line.current.style.strokeDashoffset = 1 - p; });   // Show.scroll and Show.film return a stop
});
return <main ref={box}>...</main>;
```

- **One owner for each thing.** Words split by `Show.enter(.., 'words')` and figures written by `Show.number` belong to the kit: give those elements text that the framework never changes.
  What moves 60 times a second goes straight to `style`; the framework hears only when something is decided (the grade chosen, the item opened).
- A list that rearranges itself: `Show.flip('.card', () => flushSync(() => setFilter(f)))`, with `key={item.id}` on each. Vue: `await nextTick()` inside `Show.turn`; Svelte: `flushSync()`.
- Links to other screens use the project's router, never a bare `href` that loads everything again.

## Checking it

The project has to be running. Start it in the background (`npm run dev`), read the address it prints, and give the check that address. Never guess it: the usual port may
belong to another project of theirs, which is not yours to open or to stop. The check's first line names the page it is looking at.

```
node KIT/scripts/check.mjs http://localhost:PORT/            another screen: http://localhost:PORT/#/sessions --out check-sessions
node KIT/scripts/rescan.mjs http://localhost:PORT/           the last step (SKILL.md, step 8), after everything is mended: every page this one links to, used in six window sizes
```

Only addresses on this computer: the check presses buttons and fills in test names. When you finish, stop the server you started, run the project's own build once (`npm run build`),
its tests and linter if it has them, and delete the `check` and `rescan` folders. There is nothing to pack, so nothing starts the rescan for you: do it yourself, on the running project, after the last change. In the hand-over, list the files you added and changed.
