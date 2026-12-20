"""Put PowerPoint's render of a deck beside Chrome's render of its HTML twin, slide by slide, with a difference
image, so drift between the two renderers shows. Usage:
    python dev/compare.py out/deck.html out/ppt-pngs out/compare [--slides 1,2,5]
Writes compare-1.png, compare-2.png ... (five slides each) and prints a drift score per slide."""
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from showpiece.check import _chrome, find_chrome  # noqa: E402


def main():
    html, ppt_dir, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    pngs = sorted(ppt_dir.glob("slide-*.png"))
    want = None
    if "--slides" in sys.argv:
        want = {int(x) for x in sys.argv[sys.argv.index("--slides") + 1].split(",")}
    chrome = find_chrome()
    # PowerPoint exports each slide fully built; show Chrome the same state. A click slide would otherwise be shot
    # before its first click, with its body hidden.
    built = out / "built.html"
    built.write_text(html.read_text(encoding="utf-8").replace(
        "</head>", "<style>.frame [data-step].hid{opacity:1!important;transform:none!important}"
                   ".c .bg,.c .k{animation:none!important}</style></head>", 1), encoding="utf-8")
    pw, ph = 640, 360
    rows = []
    for p in pngs:
        k = int(p.stem.split("-")[1])
        if want and k not in want:
            continue
        shot = out / f"html-{k:02d}.png"
        _chrome(chrome, ["--virtual-time-budget=10000", "--window-size=1920,1080", f"--screenshot={shot}",
                         f"{built.as_uri()}#{k}"])
        a = Image.open(p).convert("RGB").resize((1920, 1080))
        b = Image.open(shot).convert("RGB").resize((1920, 1080))
        d = ImageChops.difference(a, b).convert("L")
        score = sum(d.point(lambda v: 255 if v > 48 else 0).histogram()[255:]) / (1920 * 1080) * 100
        print(f"slide {k:2d}: {score:5.2f}% of pixels differ strongly")
        dv = ImageOps.invert(d.point(lambda v: min(255, v * 3)))
        rows.append((k, a.resize((pw, ph)), b.resize((pw, ph)), dv.convert("RGB").resize((pw, ph)), score))
    for i in range(0, len(rows), 5):
        chunk = rows[i:i + 5]
        sheet = Image.new("RGB", (3 * pw + 4 * 12, len(chunk) * (ph + 30) + 12), "#cfcfcc")
        dr = ImageDraw.Draw(sheet)
        for r, (k, a, b, dv, score) in enumerate(chunk):
            y = 12 + r * (ph + 30) + 18
            dr.text((12, y - 16), f"slide {k}: PowerPoint | Chrome | difference ({score:.2f}%)", fill="#222")
            for j, im in enumerate((a, b, dv)):
                sheet.paste(im, (12 + j * (pw + 12), y))
        sheet.save(out / f"compare-{i // 5 + 1}.png")


if __name__ == "__main__":
    main()
