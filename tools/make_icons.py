"""生成扩展图标（圆形渐变 + 译字）。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE = Path(__file__).resolve().parent.parent / "extension" / "icons"
SIZE = 512
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
]


def load_font(px: int):
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, px)
            except Exception:
                continue
    return ImageFont.load_default()


def main() -> None:
    BASE.mkdir(parents=True, exist_ok=True)
    gradient = Image.new("RGBA", (SIZE, SIZE))
    draw = ImageDraw.Draw(gradient)
    for y in range(SIZE):
        t = y / (SIZE - 1)
        color = (
            int(96 + (146 - 96) * t),
            int(140 + (92 - 140) * t),
            int(255 + (246 - 255) * t),
            255,
        )
        draw.line([(0, y), (SIZE, y)], fill=color)

    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, SIZE - 1, SIZE - 1), fill=255)

    icon = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    icon.paste(gradient, (0, 0), mask)

    font = load_font(int(SIZE * 0.52))
    drawer = ImageDraw.Draw(icon)
    bbox = drawer.textbbox((0, 0), "译", font=font)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    pos = ((SIZE - w) / 2 - bbox[0], (SIZE - h) / 2 - bbox[1])
    drawer.text(pos, "译", font=font, fill=(255, 255, 255, 250))

    for size in (128, 48, 32, 16):
        icon.resize((size, size), Image.LANCZOS).save(BASE / f"{size}.png")
    icon.save(BASE / "512.png")
    print("icons written to", BASE)


if __name__ == "__main__":
    main()
