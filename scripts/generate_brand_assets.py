#!/usr/bin/env python3
"""Regenerate favicon and OG images using exact site palette and fonts from style.css."""

import urllib.request
from pathlib import Path
from xml.etree import ElementTree
from typing import List, Optional

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
FONTS = STATIC / "fonts"

# style.css tokens
CREAM = "#faf6ef"
CARD = "#fffdf9"
INK = "#1a1423"
ACCENT = "#e85d4c"
MINT = "#3d8b7a"
MINT_DARK = "#2d6b5e"
LAVENDER = "#d4c5f9"
PEACH = "#fde8d8"
BORDER = "#e8dfd0"
MUTED = "#6b5f72"

FONT_MONO = FONTS / "IBMPlexMono-Regular.ttf"
FONT_SANS_SEMIBOLD = FONTS / "IBMPlexSans-SemiBold.ttf"

FONT_MONO_FALLBACK = [
    "/System/Library/Fonts/Supplemental/Menlo.ttc",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
]

FONT_DOWNLOADS = {
    FONT_MONO: "https://fonts.gstatic.com/s/ibmplexmono/v20/-F63fjptAgt5VM-kVkqdyU8n5ig.ttf",
    FONT_SANS_SEMIBOLD: "https://fonts.gstatic.com/s/ibmplexsans/v23/zYXGKVElMYYaJe8bpLHnCwDKr932-G7dytD-Dmu1swZSAXcomDVmadSDNF5zAA.ttf",
}


def ensure_fonts() -> None:
    FONTS.mkdir(parents=True, exist_ok=True)
    for path, url in FONT_DOWNLOADS.items():
        if path.exists():
            continue
        print(f"Downloading {path.name}...")
        urllib.request.urlretrieve(url, path)


def _open_font(path: Path, size: int, fallbacks: Optional[List[str]] = None) -> ImageFont.FreeTypeFont:
    if path.exists():
        return ImageFont.truetype(str(path), size)
    for candidate in fallbacks or []:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def sans_font(size: int) -> ImageFont.FreeTypeFont:
    """IBM Plex Sans 600 — matches .eyebrow (inherits body sans, weight 600)."""
    return _open_font(FONT_SANS_SEMIBOLD, size)


def mono_font(size: int) -> ImageFont.FreeTypeFont:
    """IBM Plex Mono 400 — matches .hero h1."""
    return _open_font(FONT_MONO, size, FONT_MONO_FALLBACK)


def draw_site_background(size: tuple[int, int]) -> Image.Image:
    """Match body background in style.css (lavender + peach on cream)."""
    w, h = size
    base = Image.new("RGB", size, CREAM)
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.ellipse(
        (-int(w * 0.15), -int(h * 0.2), int(w * 0.75), int(h * 0.55)),
        fill=LAVENDER + "CC",
    )
    draw.ellipse(
        (int(w * 0.45), -int(h * 0.15), int(w * 1.05), int(h * 0.5)),
        fill=PEACH + "B3",
    )
    return Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")


def _text_width(draw: ImageDraw.ImageDraw, text: str, font, letter_spacing: float = 0) -> float:
    if not letter_spacing:
        bbox = draw.textbbox((0, 0), text, font=font)
        return bbox[2] - bbox[0]
    return sum(
        draw.textbbox((0, 0), ch, font=font)[2] - draw.textbbox((0, 0), ch, font=font)[0]
        for ch in text
    ) + letter_spacing * max(len(text) - 1, 0)


def _center_text(
    draw: ImageDraw.ImageDraw,
    y: int,
    text: str,
    font,
    fill: str,
    *,
    letter_spacing: float = 0,
) -> None:
    w = draw.im.size[0]
    tw = _text_width(draw, text, font, letter_spacing)
    x = (w - tw) / 2
    if not letter_spacing:
        draw.text((x, y), text, font=font, fill=fill)
        return
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textbbox((0, 0), ch, font=font)[2] - draw.textbbox((0, 0), ch, font=font)[0] + letter_spacing


def verse_icon(size: int) -> Image.Image:
    """Draw the current favicon's five-line mark directly from its SVG geometry."""
    root = ElementTree.parse(STATIC / "favicon.svg").getroot()
    scale = size * 4 / 64
    icon = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
    draw = ImageDraw.Draw(icon)
    ns = {"svg": "http://www.w3.org/2000/svg"}

    def draw_rect(rect, fallback):
        a = rect.attrib
        x, y = float(a.get("x", 0)), float(a.get("y", 0))
        w, h = float(a["width"]), float(a["height"])
        box = (round(x * scale), round(y * scale), round((x + w) * scale) - 1, round((y + h) * scale) - 1)
        draw.rounded_rectangle(box, radius=round(float(a.get("rx", 0)) * scale), fill=a.get("fill", fallback))

    for rect in root.findall("svg:rect", ns):
        draw_rect(rect, CREAM)
    for group in root.findall("svg:g", ns):
        for rect in group.findall("svg:rect", ns):
            draw_rect(rect, group.attrib.get("fill", INK))
    return icon.resize((size, size), Image.Resampling.LANCZOS)


def generate_og() -> None:
    """Render the approved flat-teal social card with the live verse mark and white title."""
    img = Image.new("RGBA", (1200, 630), MINT)
    img.alpha_composite(verse_icon(210), (495, 119))
    draw = ImageDraw.Draw(img)
    draw.text((600, 485), "Limerickster", font=mono_font(99), anchor="ms", fill="#ffffff")
    img.convert("RGB").save(STATIC / "og-image.jpg", format="JPEG", quality=92, optimize=True)
    print(f"Wrote {STATIC / 'og-image.jpg'}")


def generate_icon(size: int, out_name: str) -> None:
    out = STATIC / out_name
    verse_icon(size).save(out, format="PNG", optimize=True)
    print(f"Wrote {out}")


def main() -> None:
    ensure_fonts()
    generate_og()
    generate_icon(32, "favicon-32.png")
    generate_icon(16, "favicon-16.png")
    generate_icon(180, "apple-touch-icon.png")

    ico = Image.open(STATIC / "favicon-32.png")
    ico.save(STATIC / "favicon.ico", format="ICO", sizes=[(16, 16), (32, 32)])
    print(f"Wrote {STATIC / 'favicon.ico'}")


if __name__ == "__main__":
    main()
