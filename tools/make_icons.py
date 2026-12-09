"""Generate the PWA icons from one drawing. No external assets.

Run: .venv/bin/python tools/make_icons.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "web"
GREEN = "#0b6b4f"
CREAM = "#fffdf8"


def font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def draw_icon(size: int, *, maskable: bool = False) -> Image.Image:
    image = Image.new("RGB", (size, size), GREEN)
    draw = ImageDraw.Draw(image)
    if not maskable:
        # Rounded corners for the "any" purpose. Maskable icons stay full bleed.
        radius = int(size * 0.18)
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, size, size), radius=radius, fill=255)
        image.putalpha(mask)
    letter = "V"
    face = font(int(size * (0.46 if maskable else 0.56)))
    box = draw.textbbox((0, 0), letter, font=face)
    width, height = box[2] - box[0], box[3] - box[1]
    draw.text(
        ((size - width) / 2 - box[0], (size - height) / 2 - box[1]),
        letter,
        font=face,
        fill=CREAM,
    )
    return image


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for size, name in ((192, "icon-192.png"), (512, "icon-512.png")):
        draw_icon(size).save(OUT / name)
    draw_icon(512, maskable=True).save(OUT / "icon-maskable-512.png")
    for name in ("icon-192.png", "icon-512.png", "icon-maskable-512.png"):
        print(name, (OUT / name).stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
