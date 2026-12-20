"""Measure a built deck against the engine's typography rules: line length, runts, title form."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from showpiece.layouts import build_slides  # noqa: E402
from showpiece.scene import Text  # noqa: E402
from showpiece.text import plain, wrap, stranded  # noqa: E402

spec_path = Path(sys.argv[1])
spec = json.loads(spec_path.read_text(encoding="utf-8"))
slides, _, problems = build_slides(spec, spec_path.parent, Path("dev/out/.c"))
assert not problems, problems
long_lines, runts, n_paras = [], [], 0
for n, sl in enumerate(slides, 1):
    for sh in sl.shapes:
        if not isinstance(sh, Text) or sh.role not in ("body", "lead"):
            continue
        for para in plain(sh.text).split("\n"):
            # judged at the box's exact width: what Chrome and PowerPoint do (the model wraps 3% early)
            lines = wrap(para, sh.style, (sh.w - (18 if sh.bullets else 0)) / 0.97)
            n_paras += 1
            longest = max(len(l) for l in lines)
            if longest > 75:
                long_lines.append((n, sh.name, longest))
            if stranded(lines) and len(para.split()) >= 4:
                runts.append((n, sh.name, lines[-1]))
print(f"{n_paras} body/lead paragraphs")
print(f"lines over 75 characters: {len(long_lines)} {long_lines}")
print(f"paragraphs ending in a stranded line (one word, or 4 characters or fewer): {len(runts)} {runts}")
