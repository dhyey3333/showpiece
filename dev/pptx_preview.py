"""PowerPoint's own view of a deck (Windows with PowerPoint only): every slide rendered by PowerPoint to a contact
sheet, to compare with Chrome's. A development check, not part of the package: it starts PowerShell and PowerPoint.

    python dev/pptx_preview.py OUT/deck.pptx [OUT_DIR]"""
import platform
import subprocess
import sys
from pathlib import Path

from PIL import Image as PILImage

PS1 = Path(__file__).resolve().parent / "render_pptx.ps1"


def pptx_render(pptx: Path, out_dir: Path) -> dict:
    """Optional: render the .pptx itself with PowerPoint (Windows) to a contact sheet, to see exactly what a
    PowerPoint user sees (fonts, Morph names, builds)."""
    ps1 = PS1
    if platform.system() != "Windows" or not ps1.exists():
        return {"skipped": "PowerPoint rendering needs Windows with PowerPoint installed"}
    pdir = out_dir / "pptx-render"
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1), "-Pptx",
                        str(pptx.resolve()), "-OutDir", str(pdir.resolve()), "-WaitSeconds", "8", "-Width", "960"],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        return {"skipped": f"PowerPoint render failed: {(r.stderr or r.stdout).strip()[-300:]}"}
    pngs = sorted(pdir.glob("slide-*.png"))
    if not pngs:
        return {"skipped": "PowerPoint produced no images"}
    cols = 3 if len(pngs) > 4 else 2
    tw, th, gap = 640, 360, 24
    rows = -(-len(pngs) // cols)
    sheet = PILImage.new("RGB", (gap + cols * (tw + gap), gap + rows * (th + gap)), "#d9d9d6")
    for k, p in enumerate(pngs):
        with PILImage.open(p) as im:
            im = im.convert("RGB").resize((tw, th))
            sheet.paste(im, (gap + (k % cols) * (tw + gap), gap + (k // cols) * (th + gap)))
    out = out_dir / "pptx-sheet.png"
    sheet.save(out)
    return {"sheet": str(out), "log": r.stdout.strip().splitlines()}


if __name__ == "__main__":
    deck = Path(sys.argv[1])
    res = pptx_render(deck, Path(sys.argv[2]) if len(sys.argv) > 2 else deck.parent)
    print(res.get("sheet") or res.get("skipped"))
