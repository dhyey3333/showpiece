#!/usr/bin/env node
/* What makes the rescan happen by itself, so that nobody has to remember it.
   1. pack.mjs, slides.mjs and poster.mjs --save call finished(): the file they have just made is opened by rescan.mjs in the same run.
   2. node last.mjs --stop: Claude Code runs this at the end of every turn once the skill is in use ("hooks" at the top of SKILL.md). A finished file that nobody
      has opened since it was made, or that still has faults, sends the work back once. It covers what 1 cannot see: a project's own build script, a running project.
   For this the scripts write down which folder they worked on and which file was opened, in the computer's folder for temporary files: paths and times, nothing else,
   gone after two weeks. Nothing leaves the computer. SHOWPIECE_RESCAN=off turns off 1. */
import { spawn } from 'node:child_process'; import { appendFileSync, existsSync, mkdirSync, readFileSync, readdirSync, realpathSync, rmSync, statSync } from 'node:fs'; import { tmpdir } from 'node:os'; import { basename, dirname, join, relative, resolve, sep } from 'node:path'; import { fileURLToPath } from 'node:url';
import { newestSource } from './kit.mjs';
const here = dirname(fileURLToPath(import.meta.url)), web = (f) => /^https?:\/\//i.test(f), win = process.platform === 'win32', same = (f) => web(f) ? new URL(f).origin : win ? resolve(f).toLowerCase() : resolve(f), when = (f) => { try { return statSync(f).mtimeMs; } catch { return 0; } };
const store = process.env.SHOWPIECE_NOTES || join(tmpdir(), 'showpiece-notes'), book = (dir, id) => join(dir, `${String(id).replace(/[^\w-]/g, '')}.jsonl`);

/* one line for each thing that happened. Never a reason to fail: without notes there is only no reminder */
const write = (id, o) => { try { mkdirSync(store, { recursive: true }); const f = book(store, id); if (!existsSync(f)) for (const n of readdirSync(store)) if (/\.jsonl$/.test(n) && Date.now() - when(join(store, n)) > 12096e5) rmSync(join(store, n), { force: true }); appendFileSync(f, JSON.stringify({ at: Date.now(), ...o }) + '\n'); } catch { /* read-only, or full */ } };
export const note = (o) => { if (process.env.CLAUDE_CODE_SESSION_ID) write(process.env.CLAUDE_CODE_SESSION_ID, o); }; /* another program than Claude Code: no end of a turn to look at */
/* a command that runs shut in may have a temporary folder of its own */
const read = (id) => { const dirs = [store]; if (!win && !process.env.SHOWPIECE_NOTES) { dirs.push('/tmp/showpiece-notes'); try { dirs.push(...readdirSync('/tmp').filter((n) => /^claude/.test(n)).map((n) => join('/tmp', n, 'showpiece-notes'))); } catch { /* no /tmp */ } } return [...new Set(dirs)].flatMap((d) => { try { return readFileSync(book(d, id), 'utf8').split('\n').flatMap((l) => { try { return [JSON.parse(l)]; } catch { return []; } }); } catch { return []; } }).sort((a, b) => a.at - b.at); };

/* the finished file, opened at once by the program that made it. What lies in check/ is a working file, not a finished one */
const working = (f) => /[\\/]check[\\/](?:[^\\/]+[\\/])?[^\\/]+$/.test(resolve(f));
export const finished = async (files, home) => { files.forEach((file) => note({ what: 'made', file: resolve(file) })); if (process.env.SHOWPIECE_RESCAN === 'off' || files.every(working)) return 0;
  console.log('\nNow the rescan: the finished file, opened as a stranger would. A minute or two.\n'); const p = spawn(process.execPath, [join(here, 'rescan.mjs'), ...files, '--out', join(home, 'rescan')], { stdio: 'inherit' }); return new Promise((ok) => p.on('close', (c) => ok(c ?? 1))); };

/* ---------- the end of a turn ---------- */
const due = (notes) => {
  const list = [], scan = (f) => notes.findLast((n) => n.what === 'scan' && same(n.file) === same(f)), made = notes.filter((n) => n.what === 'made').map((n) => n.file), add = (file, why, key) => { if (!list.some((x) => same(x.file) === same(file))) list.push({ file, why, key: `${same(file)}|${key}` }); };
  const folders = new Map(); for (const n of notes) if (n.what === 'work' && !web(n.page)) { const d = dirname(n.page); if (!folders.has(d)) folders.set(d, n); }
  const judge = (f, d) => { const m = when(f), s = scan(f); if (!m) return; if (newestSource(d) > m + 2000) add(f, 'is older than the page it is made from: make it again', `old${Math.round(newestSource(d))}`); else if (!s || s.m < m) add(f, 'has not been opened since it was made', `new${Math.round(m)}`); else if (s.bad) add(f, `still has what the rescan named (${s.bad})`, `bad${Math.round(m)}`); };
  for (const [d, first] of folders) { if (!existsSync(d)) continue; const names = (x) => { try { return readdirSync(x).map((n) => join(x, n)); } catch { return []; } }, has = (n) => existsSync(join(d, n));
    const site = [...names(d).filter((f) => /^standalone.*\.html?$/i.test(basename(f))), join(d, 'standalone', basename(first.page)), ...made.filter((f) => /\.html?$/i.test(f) && resolve(f).startsWith(resolve(d) + sep))].filter((f, i, a) => existsSync(f) && a.findIndex((x) => same(x) === same(f)) === i); site.forEach((f) => judge(f, d));
    /* what a script of their own made here since the work began, a PDF beside the PowerPoint say */
    if (has('deck.js') || has('poster.css')) [...names(d), ...names(join(d, 'poster'))].filter((f) => /\.(pptx|pdf)$/i.test(f) && !/^~\$/.test(basename(f)) && when(f) >= first.at - 1000).forEach((f) => judge(f, d));
    else if (!site.length && (has('base.css') || has('motion.js')) && existsSync(first.page) && !(scan(first.page)?.m >= newestSource(d))) add(first.page, 'was built and checked, but there is no finished file and nobody has used it: pack it (pack.mjs), which rescans it too', `page${Math.round(newestSource(d))}`); }
  for (const f of made) if (/\.(pptx|pdf|png)$/i.test(f) && !working(f)) judge(f, dirname(f));
  const seen = new Set(); for (const n of notes.filter((x) => x.what === 'work' && web(x.page)).reverse()) { const o = same(n.page), s = scan(n.page); if (seen.has(o)) continue; seen.add(o); if (!s || s.at < n.at) add(n.page, 'was checked, and not rescanned after that', `web${n.at}`); else if (s.bad) add(n.page, `still has what the rescan named (${s.bad})`, `bad${s.at}`); }
  return list;
};
const stop = () => { let q = {}; try { q = JSON.parse(readFileSync(0, 'utf8')); } catch { return; } const id = q.session_id, notes = read(id); if (!notes.length) return;
  /* it is being built or rescanned right now, and they will hear of it when that is done */
  if ((q.background_tasks || []).some((t) => t.type === 'subagent' || /\b(rescan|pack|slides|poster|check|last)\.mjs\b/.test(t.command || ''))) return;
  /* each state of a file is a reason once, and four times are enough for one turn: whatever cannot be mended may be said instead */
  const begin = q.stop_hook_active ? notes.findLast((n) => n.what === 'turn')?.at || 0 : Date.now(), asked = notes.filter((n) => n.what === 'ask'); if (!q.stop_hook_active) write(id, { what: 'turn' }); if (asked.filter((n) => n.at >= begin).length >= 4) return;
  const list = due(notes).filter((x) => !asked.some((n) => n.keys.includes(x.key))); if (!list.length) return; write(id, { what: 'ask', keys: list.map((x) => x.key) });
  const short = (f) => web(f) ? f : !relative(q.cwd || '.', f).startsWith('..') ? relative(q.cwd || '.', f) : f;
  console.log(JSON.stringify({ decision: 'block', reason: `Showpiece: the last step, the rescan, is not done.\n${list.map((x) => `- ${short(x.file)} ${x.why}`).join('\n')}\n\nDo it now, without asking: node "${join(here, 'rescan.mjs')}" ${list.map((x) => `"${x.file}"`).join(' ')}   (first make again whatever is old or not packed; a minute or two, so in the background). Open every picture it lists. Mend all it names and all you see, where it is made, make the files again and rescan until it is clean: SKILL.md, step 8. Then give the person your whole answer once more, with one line on what the rescan found and you mended.\nOnly if you stopped to ask them something, or they wanted a look and no change, or what is left cannot be mended: say that in one line and stop. You are not asked twice about the same file.` })); };
/* installers may link the skill into place: Node then names this file by where it really is, the command by the link */
const real = (f) => { try { return same(realpathSync.native(f)); } catch { return same(f); } };
if (process.argv[1] && process.argv.includes('--stop') && real(process.argv[1]) === real(fileURLToPath(import.meta.url))) stop();
