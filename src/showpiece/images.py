"""Photos are downsized to what their box can show (2.5 px per point, so sharp on a 4K projector) before they go
into either file: a 6000 px phone photo would otherwise make a 40 MB deck."""
from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image as PILImage
from PIL import ImageOps

PX_PER_PT = 2.5


def prepared(im, cache: Path) -> tuple[str, tuple[int, int]]:
    """A copy of the photo no bigger than its box needs. Returns (path, pixel size). Cropping is left to the
    renderers (PowerPoint keeps the whole photo, so the user can re-crop it)."""
    src = Path(im.src)
    bw, bh = im.prep or (im.w, im.h)
    want = max(bw, bh) * PX_PER_PT
    key = hashlib.sha1(f"{src.resolve()}|{src.stat().st_mtime}|{int(bw)}x{int(bh)}".encode()).hexdigest()[:16]
    cache.mkdir(parents=True, exist_ok=True)
    with PILImage.open(src) as img:
        img = ImageOps.exif_transpose(img)  # phone photos store rotation separately
        alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
        out = cache / f"{key}.{'png' if alpha else 'jpg'}"
        if out.exists():
            with PILImage.open(out) as o:
                return str(out), o.size
        # Scale so the shorter side still covers the box at PX_PER_PT after cropping.
        ratio = max(bw * PX_PER_PT / img.width, bh * PX_PER_PT / img.height)
        if ratio < 1:
            img = img.resize((max(1, round(img.width * ratio)), max(1, round(img.height * ratio))),
                             PILImage.LANCZOS)
        if alpha:
            img.convert("RGBA").save(out, optimize=True)
        else:
            img.convert("RGB").save(out, quality=86, optimize=True, progressive=True)
        return str(out), img.size
