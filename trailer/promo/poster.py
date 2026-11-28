"""The poster Cash opens in PhotoCraft: a game still, graded, with the title set in type.

python3 poster.py STILL.png promo.json OUT.png
"""
from __future__ import annotations

import json
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

BLACK = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
NARROW = "/usr/share/fonts/opentype/urw-base35/NimbusSansNarrow-Bold.otf"


def fit(draw: ImageDraw.ImageDraw, text: str, path: str, width: int, start: int) -> ImageFont.FreeTypeFont:
    size = start
    while size > 10:
        font = ImageFont.truetype(path, size)
        if draw.textlength(text, font=font) <= width:
            return font
        size -= 2
    return ImageFont.truetype(path, size)


def main() -> None:
    still, promo, out = Image.open(sys.argv[1]).convert("RGB"), json.load(open(sys.argv[2])), sys.argv[3]
    W, H = 1200, 1600
    # a portrait crop around the hero, a little wider than the frame so he sits in the lower third
    sw, sh = still.size
    crop_w = int(sh * W / H)
    cx = int(sw * 0.47)
    box = (max(0, min(sw - crop_w, cx - crop_w // 2)), 0, 0, sh)
    box = (box[0], 0, box[0] + crop_w, sh)
    img = still.crop(box).resize((W, H), Image.LANCZOS)
    img = ImageEnhance.Contrast(img).enhance(1.18)
    img = ImageEnhance.Color(img).enhance(1.25)
    # orange and teal: warm the highlights, cool the shadows
    r, g, b = img.split()
    r = r.point(lambda v: min(255, int(v * 1.06 + 6)))
    b = b.point(lambda v: min(255, int(v * 0.92 + 14)))
    img = Image.merge("RGB", (r, g, b))
    shade = Image.new("L", (W, H))
    sd = ImageDraw.Draw(shade)
    for y in range(H):
        top = max(0.0, 1 - y / (H * 0.32))
        bottom = max(0.0, (y - H * 0.55) / (H * 0.45))
        sd.line([(0, y), (W, y)], fill=int(255 * min(1, top * 0.85 + bottom * 1.05)))
    img = Image.composite(Image.new("RGB", (W, H), (6, 8, 12)), img, shade)
    d = ImageDraw.Draw(img)
    hero = promo["hero"].upper()
    f = fit(d, hero, NARROW, W - 300, 64)
    d.text((W / 2, 110), hero, font=f, fill=(236, 230, 218), anchor="mm")
    title = "OUT ON PAROLE"
    tf = fit(d, title, BLACK, W - 120, 220)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).text((W / 2, H - 330), title, font=tf, fill=(255, 154, 60, 200), anchor="mm")
    img.paste(glow.filter(ImageFilter.GaussianBlur(18)), (0, 0), glow.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(img)
    d.text((W / 2, H - 330), title, font=tf, fill=(255, 246, 232), anchor="mm")
    sub = "ONE MAN. ONE RULE. STAY OUT OF TROUBLE."
    d.text((W / 2, H - 200), sub, font=fit(d, sub, NARROW, W - 260, 52), fill=(255, 170, 90), anchor="mm")
    d.text((W / 2, H - 120), "ANY CITY ON EARTH", font=ImageFont.truetype(NARROW, 34), fill=(200, 206, 210),
           anchor="mm")
    img.save(out)
    print(out, img.size)


if __name__ == "__main__":
    main()
