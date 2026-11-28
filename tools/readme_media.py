"""Compose the README's hero and feature graphics from real game frames.

python3 tools/readme_media.py FRAMES_DIR LADDER_DIR OUT_DIR

social-preview.png follows GitHub's repo card template (1280 x 640, text inside an 80 px border);
it lives in marketing/ and is uploaded by hand under Settings > General > Social preview.

FRAMES_DIR holds stills pulled from game captures (tornado2, combine, cow2, tornado, london,
junction, night, chase, laptop, wordcraft, tonight-film .png). LADDER_DIR holds the same street in
the four views (street-normal/pixel/ascii/cyber.png, from a views script). Nothing is painted
in: every picture is a game frame, with type and gradients laid over it.
"""
from __future__ import annotations

import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONTS = "/usr/share/fonts/opentype/inter"
BG, INK, DIM = (13, 14, 17), (243, 239, 230), (170, 164, 154)
ACCENT = (255, 153, 51)
LEVELS = [("SOBER", "normal view", "", (243, 239, 230)),
          ("BUZZED", "pixel view", "a beer, a joint, anything", (120, 200, 255)),
          ("DRUNK OR HIGH", "ASCII view", "a few drinks or a couple of joints", (200, 230, 120)),
          ("SUPER STONED", "cyber view", "weed only, and a lot of it", (255, 90, 220))]


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(os.path.join(FONTS, f"InterDisplay-{weight}.otf"), size)


def tracked(d: ImageDraw.ImageDraw, xy: tuple[float, float], text: str, f: ImageFont.FreeTypeFont,
            fill, track: float = 0.0, anchor: str = "l") -> float:
    """Draw letter-spaced text; returns its width. anchor l or m (centre) on x, top on y."""
    widths = [d.textlength(ch, font=f) for ch in text]
    total = sum(widths) + track * max(0, len(text) - 1)
    x = xy[0] - (total / 2 if anchor == "m" else 0)
    for ch, w in zip(text, widths):
        d.text((x, xy[1]), ch, font=f, fill=fill)
        x += w + track
    return total


def cover(img: Image.Image, w: int, h: int, fx: float = 0.5, fy: float = 0.5, zoom: float = 1.0) -> Image.Image:
    """Scale to fill w x h (times zoom) and crop around the focus point (fractions of the source)."""
    s = max(w / img.width, h / img.height) * zoom
    im = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    x = min(max(0, round(im.width * fx - w / 2)), im.width - w)
    y = min(max(0, round(im.height * fy - h / 2)), im.height - h)
    return im.crop((x, y, x + w, y + h))


def shade(img: Image.Image, left: float = 0.0, bottom: float = 0.0, top: float = 0.0, reach: float = 0.6) -> Image.Image:
    """Darken toward the left, bottom and top edges so type reads over a frame."""
    w, h = img.size
    mask = Image.new("L", (w, h), 0)
    px = mask.load()
    for y in range(h):
        fy = y / (h - 1)
        b = bottom * max(0.0, (fy - (1 - reach)) / reach) ** 1.4 if bottom else 0
        t = top * max(0.0, (reach * 0.5 - fy) / (reach * 0.5)) ** 1.4 if top else 0
        for x in range(0, w, 4):
            fx = x / (w - 1)
            l = left * max(0.0, (reach - fx) / reach) ** 1.3 if left else 0
            v = int(255 * min(1.0, l + b + t))
            for k in range(x, min(w, x + 4)):
                px[k, y] = v
    black = Image.new("RGB", (w, h), BG)
    return Image.composite(black, img.convert("RGB"), mask)


def load(d: str, name: str) -> Image.Image:
    return Image.open(os.path.join(d, name + ".png")).convert("RGB")


def hero(frames: str, w: int, h: int) -> Image.Image:
    s = w / 1600
    img = shade(cover(load(frames, "tornado2"), w, h, 0.0, 1.0, zoom=1.25), left=0.92, bottom=0.5, reach=0.62)
    d = ImageDraw.Draw(img)
    x = 92 * s
    tracked(d, (x, 222 * s), "AN OPEN-WORLD CRIME GAME", font("Bold", round(22 * s)), ACCENT, 5 * s)
    tracked(d, (x - 4 * s, 262 * s), "OUT ON", font("Black", round(132 * s)), INK, 4 * s)
    tracked(d, (x - 4 * s, 392 * s), "PAROLE", font("Black", round(132 * s)), INK, 4 * s)
    d.text((x, 548 * s), "One rule: stay out of trouble.", font=font("Medium", round(42 * s)), fill=INK)
    d.text((x, 612 * s), "Real cities from OpenStreetMap. A farm, a combine and a tornado.\n"
                         "A laptop that runs real programs. Written in C with raylib.",
           font=font("Regular", round(24 * s)), fill=DIM, spacing=round(10 * s))
    return img


def social(frames: str) -> Image.Image:
    """GitHub's repo card: 1280 x 640, with everything that matters inside an 80 px border."""
    w, h, m = 1280, 640, 80
    img = shade(cover(load(frames, "tornado2"), w, h, 0.0, 1.0, zoom=1.3), left=0.95, bottom=0.35, reach=0.66)
    d = ImageDraw.Draw(img)
    x = m + 16
    tracked(d, (x, m + 28), "AN OPEN-WORLD CRIME GAME", font("Bold", 20), ACCENT, 4.5)
    tracked(d, (x - 3, m + 62), "OUT ON", font("Black", 106), INK, 3)
    tracked(d, (x - 3, m + 166), "PAROLE", font("Black", 106), INK, 3)
    d.text((x, m + 296), "One rule: stay out of trouble.", font=font("Medium", 34), fill=INK)
    d.text((x, m + 352), "Real cities from OpenStreetMap. A farm, a combine\nand a tornado. A laptop that runs real programs.",
           font=font("Regular", 21), fill=DIM, spacing=8)
    return img


def caption(img: Image.Image, kicker: str, line: str, s: float = 1.0) -> Image.Image:
    img = shade(img, bottom=0.88, reach=0.55)
    d = ImageDraw.Draw(img)
    h = img.height
    tracked(d, (26 * s, h - 92 * s), kicker, font("Bold", round(19 * s)), ACCENT, 3.5 * s)
    d.text((26 * s, h - 62 * s), line, font=font("Medium", round(25 * s)), fill=INK)
    return img


def grid(panels: list[Image.Image], cols: int, gap: int) -> Image.Image:
    rows = (len(panels) + cols - 1) // cols
    pw, ph = panels[0].size
    out = Image.new("RGB", (cols * pw + (cols - 1) * gap, rows * ph + (rows - 1) * gap), BG)
    for i, p in enumerate(panels):
        out.paste(p, ((i % cols) * (pw + gap), (i // cols) * (ph + gap)))
    return out


def countryside(frames: str) -> Image.Image:
    w, h, gap = 528, 640, 8
    shots = [("combine", 0.55, 0.5, "STEAL A COMBINE", "It cuts the corn as you go"),
             ("cow2", 0.62, 0.5, "SADDLE UP", "Ride a horse. Or a cow."),
             ("tornado", 0.25, 0.5, "TORNADO WEATHER", "It flattens corn, throws cars")]
    return grid([caption(cover(load(frames, n), w, h, fx, fy), k, t) for n, fx, fy, k, t in shots], 3, gap)


def cities(frames: str) -> Image.Image:
    w, h, gap = 796, 448, 8
    shots = [("london", 0.5, 0.5, "ANY CITY ON EARTH", "Streets and buildings from OpenStreetMap"),
             ("junction", 0.45, 0.5, "REAL STREET NAMES", "Signals and name boards at mapped junctions"),
             ("night", 0.5, 0.5, "A REAL SKY", "Sun, Moon and stars for the city and date"),
             ("chase", 0.4, 0.5, "THE HEAT", "Every crime raises the wanted level")]
    return grid([caption(cover(load(frames, n), w, h, fx, fy), k, t) for n, fx, fy, k, t in shots], 2, gap)


def ladder(views: str) -> Image.Image:
    """The same crop of one street in each view, enlarged with hard edges so pixel blocks stay visible."""
    pw, ph, gap, top, foot = 392, 470, 8, 0, 150
    names = ["normal", "pixel", "ascii", "cyber"]
    W = 4 * pw + 3 * gap
    out = Image.new("RGB", (W, top + ph + foot), BG)
    d = ImageDraw.Draw(out)
    for i, n in enumerate(names):
        src = Image.open(os.path.join(views, f"street-{n}.png")).convert("RGB")
        crop = src.crop((600, 170, 600 + 294, 170 + 352)).resize((pw, ph), Image.NEAREST)
        x = i * (pw + gap)
        out.paste(crop, (x, top))
        label, view, frm, col = LEVELS[i]
        d.rectangle((x, top + ph, x + pw - 1, top + ph + 5), fill=col)
        tracked(d, (x + 18, top + ph + 26), label, font("Black", 30), col, 2.5)
        d.text((x + 18, top + ph + 68), view, font=font("Medium", 22), fill=INK)
        if frm:
            d.text((x + 18, top + ph + 100), frm, font=font("Regular", 19), fill=DIM)
    return out


def laptop(frames: str) -> Image.Image:
    gap = 8
    a = cover(load(frames, "laptop"), 796, 520, 0.62, 0.45)
    screen = load(frames, "wordcraft")
    b = cover(screen.crop((0, 0, screen.width, round(screen.width * 520 / 796))), 796, 520, 0.5, 0.0)
    a = caption(a, "IN THE GAME", "Cash sits at his late uncle's laptop")
    b = caption(b, "ON THE SCREEN", "A real word processor, typed into live")
    return grid([a, b], 2, gap)


def promo(frames: str) -> Image.Image:
    w, h, split, fade = 1600, 640, 720, 260
    img = Image.new("RGB", (w, h), BG)
    pic = cover(load(frames, "tonight-film"), w - split + fade, h, 0.42, 0.48, zoom=1.12)
    mask = Image.linear_gradient("L").rotate(90).resize((fade, h))
    full = Image.new("L", pic.size, 255)
    full.paste(mask, (0, 0))
    img.paste(pic, (split - fade, 0), full)
    d = ImageDraw.Draw(img)
    tracked(d, (90, 128), "THE PROMO", font("Bold", 22), ACCENT, 5)
    d.text((88, 170), "Cash Calloway\nMakes a Trailer", font=font("Black", 76), fill=INK, spacing=6)
    d.text((90, 364), "The game's hero sits at his laptop,\nopens real apps, scrubs his own edit\n"
                      "back to day one and exports the\ntrailer you're watching. 4 minutes.",
           font=font("Regular", 24), fill=DIM, spacing=10)
    # a play button
    cx, cy, r = 92 + 34, 560, 34
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=ACCENT)
    d.polygon([(cx - 11, cy - 17), (cx - 11, cy + 17), (cx + 18, cy)], fill=BG)
    d.text((cx + r + 18, cy - 15), "Watch the promo", font=font("SemiBold", 26), fill=INK)
    return img


def main() -> None:
    frames, views, out = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out, exist_ok=True)
    jobs = {"hero.jpg": lambda: hero(frames, 1600, 800), "social-preview.png": lambda: social(frames),
            "countryside.jpg": lambda: countryside(frames), "cities.jpg": lambda: cities(frames),
            "sobriety.png": lambda: ladder(views), "laptop.jpg": lambda: laptop(frames),
            "promo.jpg": lambda: promo(frames)}
    for name, make in jobs.items():
        img = make()
        path = os.path.join(out, name)
        if name.endswith(".png"):
            img.save(path, optimize=True)
        else:
            img.save(path, quality=86, optimize=True, progressive=True)
        print(f"{path}: {img.width}x{img.height}, {os.path.getsize(path) // 1024} KB")


if __name__ == "__main__":
    main()
