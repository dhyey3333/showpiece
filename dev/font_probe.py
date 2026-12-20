"""Which Google fonts does PowerPoint fetch as cloud fonts? Writes one slide per candidate font; render it with
render_pptx.ps1 and diff %LOCALAPPDATA%/Microsoft/FontCache/4/CloudFonts before and after."""
import sys
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches, Pt

CANDIDATES = [
    "Inter", "Manrope", "DM Sans", "Plus Jakarta Sans", "Space Grotesk", "Sora", "Outfit", "Poppins", "Work Sans",
    "IBM Plex Sans", "IBM Plex Serif", "IBM Plex Mono", "Fraunces", "Playfair Display", "DM Serif Display",
    "Libre Baskerville", "Lora", "Source Serif 4", "Merriweather", "Bricolage Grotesque", "Instrument Serif",
    "Archivo", "Barlow", "Barlow Condensed", "Montserrat", "Roboto", "Roboto Slab", "Roboto Mono", "Open Sans",
    "Lato", "Nunito Sans", "Raleway", "Oswald", "Anton", "Bebas Neue", "Space Mono", "JetBrains Mono", "Epilogue",
    "Syne", "Urbanist", "Figtree", "Onest", "Rubik", "Karla", "Libre Franklin", "Crimson Pro", "EB Garamond",
    "Cormorant Garamond", "Bodoni Moda", "Noto Sans", "Noto Serif", "Source Sans 3", "Hanken Grotesk",
    "Schibsted Grotesk", "Instrument Sans", "Albert Sans", "Red Hat Display", "Lexend", "Josefin Sans", "Archivo Black",
]


def main(out: Path):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    for name in CANDIDATES:
        s = prs.slides.add_slide(prs.slide_layouts[6])
        tb = s.shapes.add_textbox(Inches(1), Inches(2), Inches(11), Inches(2))
        r = tb.text_frame.paragraphs[0].add_run()
        r.text = f"{name}: Hamburgefonstiv 0123456789"
        r.font.name = name
        r.font.size = Pt(40)
    prs.save(out)
    print(len(CANDIDATES), "fonts ->", out)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
