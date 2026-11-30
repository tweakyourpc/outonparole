"""Cut the Twin Pines Mall promo as a FilmCraft project, then export it with FilmCraft.

Run on legion from the work folder (~/showrig-worker/inputs/oop-twinpines) with a Python that has Pillow:
    ../oop-promo/.venv/bin/python cut88.py [--no-export]
Inputs (recorded with rec88.sh): media/g-intro.mp4 (the cutscene), media/g-chase.mp4 (the run, no HUD),
media/g-chasehud.mp4 (the same run with the HUD, for the speedometer close-up).
Outputs: cards/open.mp4 and cards/end.mp4 (animated titles over graded frames of the takes), media/g-speedo.mp4, project/Twin Pines Mall promo.fcproj, final/twinpines-88.mp4.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
CLI = os.environ.get("FILMCRAFT_CLI") or os.path.abspath("../oop-promo/tools/filmcraft/usr/bin/filmcraft-cli")
SCORE = os.path.abspath("score.py" if os.path.exists("score.py") else "../oop-promo/score.py")   # trailer/promo/score.py
TICKS = 254016000000
FONT = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
FONT_B = "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf"
FONT_M = "/usr/share/fonts/opentype/inter/InterDisplay-Medium.otf"
ACCENT, INK, DIM = (255, 153, 51), (238, 240, 244), (150, 156, 168)
PROJECT = os.path.abspath(os.environ.get("CUT88_PROJECT", "project/Twin Pines Mall promo.fcproj"))
OUT = os.path.abspath("final/twinpines-88.mp4")


# ---------------------------------------------------------------- title sequences and the speedometer insert
FPS = 30
FONT_TITLE = "/usr/share/fonts/opentype/inter/InterDisplay-BlackItalic.otf"


def still(src: str, t: float, crop: bool = True) -> Image.Image:
    """A frame of a take, graded night-teal and darkened for type to sit on."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", src, "-frames:v", "1", "-f", "image2pipe",
                          "-vcodec", "png", "-"], capture_output=True, check=True).stdout
    from io import BytesIO
    im = Image.open(BytesIO(raw)).convert("RGB")
    # cutscene frames carry the game's letterbox, title and subtitle: keep only the picture between the bars
    if crop:
        top, bot = int(H * 0.125), int(H * 0.875)
        cw = int((bot - top) * W / H)
        im = im.crop(((W - cw) // 2, top, (W - cw) // 2 + cw, bot)).resize((W, H), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32) / 255
    lum = a @ np.array([0.3, 0.59, 0.11], np.float32)
    teal = np.stack([lum * 0.55, lum * 0.85, lum * 1.05], -1)
    a = (a * 0.45 + teal * 0.55) * 0.55
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 1 - 0.75 * (((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2)
    a *= np.clip(vig, 0.15, 1)[..., None]
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))


def chrome_text(text: str, size: int, sweep: float | None, edge: tuple = (255, 120, 20)) -> Image.Image:
    """RGBA lettering: a chrome gradient fill, a hot outline and its glow, and a light sweep at x = sweep (0..1)."""
    f = ImageFont.truetype(FONT_TITLE, size)
    pad = size // 2
    box = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), text, font=f)
    w, h = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).text((pad - box[0], pad - box[1]), text, font=f, fill=255)
    m = np.asarray(mask).astype(np.float32) / 255
    ys = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    top, bot = pad / h, 1 - pad / h
    v = np.clip((ys - top) / (bot - top), 0, 1)
    stops = [(0.0, (255, 255, 255)), (0.42, (176, 196, 224)), (0.5, (52, 60, 84)), (0.53, (120, 92, 70)),
             (0.68, (238, 200, 150)), (1.0, (255, 246, 228))]
    grad = np.zeros((h, 1, 3), np.float32)
    for c in range(3):
        grad[:, 0, c] = np.interp(v[:, 0], [s[0] for s in stops], [s[1][c] for s in stops])
    fill = np.repeat(grad, w, 1)
    if sweep is not None:   # a diagonal glint travelling across the letters
        xs = np.arange(w, dtype=np.float32)[None, :]
        d = (xs - (sweep * (w + h) - h) - (np.arange(h, dtype=np.float32)[:, None] * 0.35)) / (size * 0.18)
        fill += (np.exp(-d * d) * 140)[..., None]
    stroke = mask.filter(ImageFilter.MaxFilter(9))
    glow = stroke.filter(ImageFilter.GaussianBlur(size * 0.12))
    out = np.zeros((h, w, 4), np.float32)
    g = np.asarray(glow).astype(np.float32) / 255
    s_ = np.asarray(stroke).astype(np.float32) / 255
    out[..., :3] = np.array(edge, np.float32) * np.maximum(g * 0.9, s_)[..., None]
    out[..., 3] = np.clip(np.maximum(g * 0.85, s_), 0, 1) * 255
    out[..., :3] = out[..., :3] * (1 - m[..., None]) + np.clip(fill, 0, 255) * m[..., None]
    out[..., 3] = np.maximum(out[..., 3], m * 255)
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def spaced(d: ImageDraw.ImageDraw, y: float, text: str, font: str, size: int, colour: tuple, track: float,
           alpha: float, layer: Image.Image) -> None:
    """Wide-tracked small caps, centred."""
    f = ImageFont.truetype(font, size)
    widths = [d.textlength(ch, font=f) for ch in text]
    total = sum(widths) + track * size * (len(text) - 1)
    x = (W - total) / 2
    for ch, cw in zip(text, widths):
        d.text((x, y), ch, font=f, fill=(*colour, int(255 * alpha)))
        x += cw + track * size


def flare(layer: Image.Image, y: float, strength: float, colour: tuple) -> None:
    """A thin anamorphic streak across the frame."""
    a = np.zeros((H, W), np.float32)
    ys = np.arange(H, dtype=np.float32)[:, None]
    xs = np.arange(W, dtype=np.float32)[None, :]
    a += np.exp(-((ys - y) / 2.2) ** 2) * np.exp(-((xs - W / 2) / (W * 0.33)) ** 2)
    a += np.exp(-((ys - y) / 18) ** 2) * np.exp(-((xs - W / 2) / (W * 0.18)) ** 2) * 0.25
    a *= strength
    over = np.zeros((H, W, 4), np.float32)
    over[..., :3] = colour
    over[..., 3] = np.clip(a, 0, 1) * 255
    layer.alpha_composite(Image.fromarray(over.astype(np.uint8), "RGBA"))


def title_sequence(path: str, bg: Image.Image, seconds: float, draw) -> None:
    """Render frames (a slow push into the background, then draw(frame, t)) straight into an mp4."""
    n = int(seconds * FPS)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p", path],
                          stdin=subprocess.PIPE)
    for i in range(n):
        t = i / FPS
        z = 1 + 0.05 * t / seconds
        cw, ch = int(W / z), int(H / z)
        frame = bg.crop(((W - cw) // 2, (H - ch) // 2, (W - cw) // 2 + cw, (H - ch) // 2 + ch)).resize((W, H)).convert("RGBA")
        draw(frame, t)
        fade = min(1.0, t / 0.6, (seconds - t) / 0.5)
        out = Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 255)), frame, max(0.0, fade))
        ff.stdin.write(out.convert("RGB").tobytes())
    ff.stdin.close()
    ff.wait()


def ease(k: float) -> float:
    k = min(max(k, 0.0), 1.0)
    return k * k * (3 - 2 * k)


def make_cards() -> None:
    os.makedirs("cards", exist_ok=True)

    def opening(frame: Image.Image, t: float) -> None:
        d = ImageDraw.Draw(frame)
        spaced(d, 300, "OUT ON PAROLE", FONT_B, 30, ACCENT, 0.55, ease((t - 0.2) / 0.6), frame)
        title = chrome_text("HILL VALLEY", 190, sweep=(t - 0.7) / 1.6 if 0.7 < t < 2.4 else None)
        rise = 18 * (1 - ease((t - 0.3) / 0.9))
        title.putalpha(title.getchannel("A").point(lambda v: int(v * ease((t - 0.3) / 0.7))))
        frame.alpha_composite(title, ((W - title.width) // 2, int(370 + rise)))
        flare(frame, 640, 0.9 * ease((t - 0.9) / 0.5), (255, 150, 60))
        spaced(d, 700, "A SIDE MISSION  ·  TWIN PINES MALL", FONT_M, 30, INK, 0.45, ease((t - 1.3) / 0.6), frame)

    title_sequence("cards/open.mp4", still("media/g-chase.mp4", 11.0, crop=False), 3.6, opening)   # the empty lot at night, low

    def ending(frame: Image.Image, t: float) -> None:
        d = ImageDraw.Draw(frame)
        big = chrome_text("88 MPH", 230, sweep=(t - 0.5) / 1.5 if 0.5 < t < 2.2 else None, edge=(255, 90, 10))
        big.putalpha(big.getchannel("A").point(lambda v: int(v * ease(t / 0.6))))
        frame.alpha_composite(big, ((W - big.width) // 2, 200))
        flare(frame, 560, ease((t - 0.6) / 0.5), (255, 120, 30))
        k = ease((t - 1.1) / 0.6)
        spaced(d, 640, "WATCH IT ON THE TV AT HOME.", FONT_M, 34, INK, 0.18, k, frame)
        spaced(d, 694, "THEN FIND THE TIME MACHINE AT TWIN PINES MALL.", FONT_M, 34, INK, 0.18, k, frame)
        spaced(d, 880, "OUT ON PAROLE", FONT_B, 34, ACCENT, 0.55, ease((t - 1.8) / 0.6), frame)
        spaced(d, 932, "GITHUB.COM/TWEAKYOURPC/OUTONPAROLE", FONT_M, 24, DIM, 0.3, ease((t - 2.0) / 0.6), frame)

    title_sequence("cards/end.mp4", still("media/g-chase.mp4", 19.2), 5.4, ending)       # trails burning, before 6:00 a.m.


def make_speedo() -> None:
    # the HUD's bottom-right corner (speed and the flux capacitor line), blown up 5x with crisp pixels
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "media/g-chasehud.mp4", "-vf",
                    "crop=384:216:1536:864,scale=1920:1080:flags=neighbor", "-c:v", "libx264", "-crf", "16",
                    "-c:a", "copy", "media/g-speedo.mp4"], check=True)


# ---------------------------------------------------------------- FilmCraft
def cli(*args: str, save: bool = True) -> dict:
    cmd = [CLI, "--project", PROJECT, *(["--save"] if save else []), "--compact", *args]
    out = subprocess.run(cmd, capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(f"{' '.join(args)[:240]}: {out.stderr.strip() or out.stdout.strip()}")
    text = out.stdout.strip()
    return json.loads(text) if text.startswith(("{", "[")) else {"text": text}


def run(cmd: str, params: dict) -> dict:
    return cli("exec", cmd, json.dumps(params))


def clip_end(clip: int) -> float:
    seq = cli("inspect", "sequence", save=False)
    for track in seq["video"] + seq["audio"]:
        for it in track["items"]:
            if it["clip"] == clip:
                return it["end"] / TICKS
    raise SystemExit(f"clip {clip} not in the sequence")


class Cut:
    def __init__(self, items: dict):
        self.items, self.t, self.placed, self.at = items, 0.0, [], {}

    def put(self, name: str, a: float, b: float, speed: float = 100, audio: bool = True, gain: float = 0.0,
            label: str = "") -> list[int]:
        """Play source name from a to b (seconds) at the end of the cut, optionally slowed. label: remember where."""
        if label:
            self.at[label] = self.t
        p = {"item": self.items[name], "track": "V1", "seconds": round(self.t, 4), "duration": {"seconds": round(b - a, 4)},
             "audio": audio}
        if audio:
            p["audioTrack"] = "A1"
        if a:
            p["sourceIn"] = {"seconds": a}
        clips = run("timeline.place", p)["clips"]
        if speed != 100:
            run("clip.speedDuration", {"clips": clips, "speed": speed, "ripple": False, "maintainPitch": False,
                                       "interpolation": "frameSampling"})
        if gain and audio:
            run("clip.audioGain", {"clips": clips[1:], "mode": "set", "db": gain})
        self.t = clip_end(clips[0])
        self.placed.append((name, clips))
        if label:
            self.at[label + "_end"] = self.t
        return clips


def score(c: Cut, total: float) -> None:
    """An 80s synth score on A2, timed to the cut (score.py: oscillators and noise, no samples)."""
    at = c.at
    reveal = at["intro"] + (17.6 - 0.6)          # the gunmen's van in the intro
    cues = [
        {"type": "braam", "t": 0.15, "root": 38, "dur": 3.4, "gain": -9},
        {"type": "whoosh", "t": 0.35, "dur": 1.0, "gain": -14},
        {"type": "pad", "t": at["intro"] - 0.5, "dur": reveal - at["intro"] + 1.0, "chord": [50, 57, 62, 65],
         "cutoff": 1100, "attack": 2.0, "release": 1.5, "gain": -21},
        {"type": "tick", "t": at["intro"] + 6.0, "dur": reveal - at["intro"] - 6.0, "bpm": 112, "gain": -25},
        {"type": "hit", "t": reveal, "gain": -8},
        {"type": "riser", "t": at["chase"], "dur": at["chase"] - reveal, "from": 45, "octaves": 2.0, "gain": -16},
        {"type": "ostinato", "t": at["chase"], "dur": at["flash"] - at["chase"], "bpm": 112,
         "notes": [38, 38, 50, 38, 45, 38, 50, 48], "cutoff": 1600, "attack": 0.1, "release": 0.3, "gain": -13},
        {"type": "drums", "t": at["chase"], "dur": at["flash"] - at["chase"], "bpm": 112,
         "pattern": "K..KS..K.KK.S..S", "gain": -14},
        {"type": "riser", "t": at["flash"], "dur": 4.0, "from": 50, "octaves": 3.0, "gain": -11},
        {"type": "hit", "t": at["flash"], "gain": -5},
        {"type": "whoosh", "t": at["flash"], "dur": 1.4, "gain": -10},
        {"type": "pad", "t": at["outro"] + 0.3, "dur": total - at["outro"] - 0.3, "chord": [53, 57, 60, 64, 69],
         "cutoff": 1600, "attack": 2.5, "release": 2.5, "gain": -20},
        {"type": "braam", "t": at["end"] + 0.15, "root": 41, "dur": 3.6, "gain": -10},
        {"type": "pluck", "t": at["end"] + 1.2, "bpm": 96, "notes": [74, 72, 69, 67, 69], "gain": -19},
    ]
    os.makedirs("score", exist_ok=True)
    json.dump({"seconds": total, "cues": cues}, open("score/cues.json", "w"), indent=1)
    subprocess.run([sys.executable, SCORE, "score/cues.json", "score/score.wav"], check=True)
    item = cli("import", os.path.abspath("score/score.wav"))["items"][0]
    clips = run("timeline.place", {"item": item, "track": "A2", "seconds": 0, "video": False})["clips"]
    run("clip.audioGain", {"clips": clips, "mode": "set", "db": -3})


def dissolve(clip: int, frames: int, edge: str) -> None:
    run("sequence.applyVideoTransition", {"clip": clip, "effect": "cross_dissolve", "frames": frames, "edge": edge})


def build() -> None:
    os.makedirs(os.path.dirname(PROJECT), exist_ok=True)
    for p in (PROJECT, os.path.join(os.path.dirname(PROJECT), "." + os.path.basename(PROJECT) + ".lock")):
        if os.path.exists(p):
            os.remove(p)
    subprocess.run([CLI, "--save-as", PROJECT, "--compact", "exec", "file.newProject", "name=Twin Pines Mall promo"],
                   check=True, capture_output=True)
    names = ["media/g-intro.mp4", "media/g-chase.mp4", "media/g-speedo.mp4", "cards/open.mp4", "cards/end.mp4"]
    ids = cli("import", *[os.path.abspath(n) for n in names])["items"]
    items = dict(zip(["intro", "chase", "speedo", "open", "end"], ids))
    items["white"] = run("file.newColorMatte", {"color": "#ffffff", "seconds": 1})["item"]
    run("file.newSequence", {"name": "Twin Pines Mall, 88 mph", "width": W, "height": H, "fps": 30, "video": 2, "audio": 2})

    c = Cut(items)
    opening = c.put("open", 0, 3.6, audio=False, label="open")
    intro = c.put("intro", 0.6, 22.2, label="intro")   # the cutscene: lot, ramp, Doc, Einstein, the gunmen
    c.put("chase", 5.5, 8.3, label="chase")            # they pull up and open fire; Cash dives in
    c.put("chase", 8.4, 10.7)                          # the launch past Doc's van
    c.put("chase", 11.6, 12.9)                         # the close pass, low
    c.put("speedo", 14.6, 16.0, gain=-2)               # 70... 80
    c.put("chase", 16.55, 17.55, speed=40)             # head-on, slowed
    c.put("speedo", 16.95, 17.55, gain=-2)             # 86, 87, 88
    flash = c.put("white", 0, 0.3, audio=False, label="flash")   # the jump
    outro = c.put("chase", 17.62, 24.0, label="outro") # two trails of fire; 6:00 a.m.
    ending = c.put("end", 0, 5.4, audio=False, label="end")
    score(c, c.t)

    dissolve(intro[0], 12, "in")
    dissolve(flash[0], 6, "out")
    dissolve(ending[0], 12, "in")
    seq = cli("inspect", "sequence", save=False)
    print(f"{PROJECT}: {len(c.placed)} shots, {seq['duration'] / TICKS:.2f} s")


def export() -> None:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    res = run("file.exportMedia", {"path": OUT, "format": "h264", "bitrateMode": "crf", "crf": 17, "audioCodec": "aac",
                                   "loudnessLufs": -16.0, "wait": True})
    print("exported", OUT, json.dumps(res)[:300])


if __name__ == "__main__":
    if "--cards" in sys.argv:          # just the title sequences, for a look
        make_cards()
        raise SystemExit
    make_cards()
    make_speedo()
    build()
    if "--no-export" not in sys.argv:
        export()
