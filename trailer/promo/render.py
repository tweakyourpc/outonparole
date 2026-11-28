"""Render the promo from edl.json: picture, the key and mouse clicks, the score and the mix.

Run on legion from the promo work folder, with the venv (numpy, scipy, Pillow):
    .venv/bin/python render.py edl.json OUT.mp4
Each shot is decoded at 30 fps and fitted to 1920x1080 (screen sessions are 1920x1140, so they sit in a
dark surround). Zooms, the push into FilmCraft's Program monitor, flashes, fades and titles are applied
per frame here; the "memory" grade is an ffmpeg filter on decode. Clicks are synthesised from the
session event logs. The mix is loudness-normalised to -16 LUFS.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FPS, W, H, SR = 30, 1920, 1080, 48000
SESSION = (1920, 1140)
FONT = "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf"
FONT_SUB = "/usr/share/fonts/opentype/inter/InterDisplay-Medium.otf"
GRADES = {"memory": "eq=saturation=0.8:gamma=1.03:contrast=0.96,"
                    "colorbalance=rs=0.06:gs=0.025:bs=-0.06:rh=0.04:bh=-0.04,vignette=PI/4.5"}
SURROUND = "0x0d0d10"
rng = np.random.default_rng(7)


def frame_at(t: float) -> int:
    return int(round(t * FPS))


def smooth(k: float) -> float:
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


def fit_scale(src: str) -> tuple[float, float, float]:
    """How a source maps onto the frame: scale and the x, y offset of its top-left corner."""
    if os.path.basename(src).startswith("s-"):
        s = H / SESSION[1]
        return s, (W - SESSION[0] * s) / 2, 0.0
    return 1.0, 0.0, 0.0


def decode(seg: dict, n: int):
    """Yield n RGB frames of the shot (the last one repeats if the source runs short)."""
    if seg["src"] == "black":
        blank = np.zeros((H, W, 3), np.uint8)
        for _ in range(n):
            yield blank
        return
    vf = [f"fps={FPS}", f"scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos",
          f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={SURROUND}"]
    if seg.get("grade"):
        vf.append(GRADES[seg["grade"]])
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{seg['in']:.3f}", "-i", seg["src"], "-vf", ",".join(vf),
                          "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    last = np.zeros((H, W, 3), np.uint8)
    for _ in range(n):
        buf = p.stdout.read(W * H * 3)
        if len(buf) == W * H * 3:
            last = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        yield last
    p.stdout.close()
    p.wait()


def title_layer(title: dict) -> np.ndarray:
    """The title as an RGBA layer: tracked capitals with a soft shadow, an optional line beneath."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    big = ImageFont.truetype(FONT, 104)
    text = title["text"]
    track = 18
    widths = [d.textlength(ch, font=big) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    y = H / 2 - (70 if title.get("sub") else 60)
    for dx, dy, col in ((4, 5, (0, 0, 0, 150)), (0, 0, (245, 240, 228, 255))):
        x = (W - total) / 2
        for ch, w in zip(text, widths):
            d.text((x + dx, y + dy), ch, font=big, fill=col)
            x += w + track
    if title.get("sub"):
        small = ImageFont.truetype(FONT_SUB, 40)
        sw = d.textlength(title["sub"], font=small)
        d.text(((W - sw) / 2, y + 150), title["sub"], font=small, fill=(225, 205, 160, 235))
    return np.asarray(img).astype(np.float32) / 255.0


def zoom(frame: np.ndarray, z: float, cx: float, cy: float) -> np.ndarray:
    """Magnify by z about the source point (cx, cy), which lands at the frame centre."""
    if abs(z - 1.0) < 1e-4 and abs(cx - W / 2) < 0.01 and abs(cy - H / 2) < 0.01:
        return frame
    data = (1 / z, 0, cx - W / 2 / z, 0, 1 / z, cy - H / 2 / z)
    return np.asarray(Image.fromarray(frame).transform((W, H), Image.AFFINE, data, resample=Image.BICUBIC))


def shot_frames(seg: dict, n: int):
    """The shot with its effects applied, frame by frame."""
    dur = n / FPS
    s, ox, oy = fit_scale(seg["src"])
    layer = title_layer(seg["title"]) if seg.get("title") else None
    for i, f in enumerate(decode(seg, n)):
        t = i / FPS
        z, cx, cy = 1.0, W / 2, H / 2
        if "zoom_in" in seg:
            z = seg["zoom_in"]["from"] + (1 - seg["zoom_in"]["from"]) * smooth(t / seg["zoom_in"]["dur"])
        if "zoom_out" in seg:
            a = dur - seg["zoom_out"]["dur"]
            z *= 1 + (seg["zoom_out"]["to"] - 1) * smooth((t - a) / seg["zoom_out"]["dur"]) ** 1.6
        if "push" in seg:
            p = seg["push"]
            a = dur - p["dur"]
            k = max(0.0, (t - a) / p["dur"])
            e = k ** 2.2                                             # accelerates into the monitor
            px, py = ox + p["cx"] * s, oy + p["cy"] * s
            z *= 1 + (p["to"] / s - 1) * e
            cx, cy = W / 2 + (px - W / 2) * smooth(k * 1.4), H / 2 + (py - H / 2) * smooth(k * 1.4)
        f = zoom(f, z, cx, cy)
        tint = None
        if "fade_in" in seg and t < seg["fade_in"]:
            tint = (0.0, 1 - t / seg["fade_in"])
        if "fade_out" in seg and t > dur - seg["fade_out"]:
            tint = (0.0, (t - (dur - seg["fade_out"])) / seg["fade_out"])
        if "flash_in" in seg and t < seg["flash_in"]:
            tint = (255.0, (1 - t / seg["flash_in"]) ** 1.5)
        if "flash_out" in seg and t > dur - seg["flash_out"]:
            tint = (255.0, ((t - (dur - seg["flash_out"])) / seg["flash_out"]) ** 1.5)
        if layer is not None:
            ti = seg["title"]
            k = t - ti["at"]
            a = min(1.0, k / 0.35, (ti["dur"] - k) / 0.45) if 0 <= k <= ti["dur"] else 0.0
            if a > 0:
                al = layer[..., 3:4] * a
                f = (f.astype(np.float32) * (1 - al) + layer[..., :3] * 255.0 * al).astype(np.uint8)
        if tint:
            c, a = tint
            f = (f.astype(np.float32) * (1 - a) + c * a).clip(0, 255).astype(np.uint8)
        yield f


def render_video(edl: dict, out: str) -> None:
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "16",
                            "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for seg in edl["video"]:
        n = frame_at(seg["t"] + seg["dur"]) - frame_at(seg["t"])
        for f in shot_frames(seg, n):
            enc.stdin.write(np.ascontiguousarray(f).tobytes())
        print(f"  {seg['t']:7.2f}  {seg['label']}", flush=True)
    enc.stdin.close()
    enc.wait()


def load(src: str, start: float, dur: float) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", src, "-vn",
                          "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def place(bus: np.ndarray, x: np.ndarray, t: float, gain_db: float, fade_in: float = 0.01, fade_out: float = 0.02):
    i = int(round(t * SR))
    x = x[: max(0, len(bus) - i)] * 10 ** (gain_db / 20)
    if not len(x):
        return
    fi, fo = min(len(x), max(1, int(fade_in * SR))), min(len(x), max(1, int(fade_out * SR)))
    x[:fi] *= np.linspace(0, 1, fi)[:, None]
    x[-fo:] *= np.linspace(1, 0, fo)[:, None]
    bus[i:i + len(x)] += x


def click_sound(kind: str) -> np.ndarray:
    """A key or mouse click: a short filtered noise tick over a small body thump, a little different each time."""
    from scipy.signal import butter, sosfilt
    n = int((0.05 if kind in ("type", "key") else 0.03) * SR)
    t = np.arange(n) / SR
    lo, hi = (1800, 7000) if kind in ("type", "key") else (2500, 9000)
    tick = sosfilt(butter(2, [lo * rng.uniform(0.85, 1.15), hi], "bandpass", fs=SR, output="sos"),
                   rng.standard_normal(n)) * np.exp(-t * (180 if kind in ("type", "key") else 320))
    body = np.sin(2 * np.pi * rng.uniform(140, 190) * t) * np.exp(-t * 90) * (0.35 if kind in ("type", "key") else 0.15)
    x = (tick * 0.9 + body) * (0.5 if kind == "release" else 1.0) * rng.uniform(0.8, 1.1)
    x /= np.abs(x).max() + 1e-9
    pan = rng.uniform(-0.15, 0.15)
    return np.stack([x * (1 - pan), x * (1 + pan)], 1).astype(np.float32)


def envelope(x: np.ndarray, attack: float = 0.02, release: float = 0.35) -> np.ndarray:
    """A smoothed level follower, for ducking under the voice."""
    lv = np.abs(x).max(1)
    hop = 480
    blocks = lv[: len(lv) // hop * hop].reshape(-1, hop).max(1)
    out = np.zeros_like(blocks)
    a, r = np.exp(-hop / (attack * SR)), np.exp(-hop / (release * SR))
    v = 0.0
    for i, b in enumerate(blocks):
        v = a * v + (1 - a) * b if b > v else r * v + (1 - r) * b
        out[i] = v
    return np.pad(np.repeat(out, hop), (0, len(lv) - len(blocks) * hop), mode="edge")


def render_audio(edl: dict, score_wav: str, out: str) -> None:
    n = int(edl["seconds"] * SR) + SR
    amb, voice, trailer, clicks = (np.zeros((n, 2), np.float32) for _ in range(4))
    for a in edl["audio"]:
        x = load(a["src"], a["in"], a["dur"])
        bus = {"ambience": amb, "voice": voice, "trailer": trailer}[a["kind"]]
        place(bus, x, a["t"], a.get("gain", 0.0), a.get("fade_in", 0.04 if a["kind"] == "ambience" else 0.01),
              0.08 if a["kind"] == "ambience" else 0.02)
    for c in edl["clicks"]:
        g = (-17 if c["near"] else -26) + (3 if c["kind"] == "click" else 0)
        place(clicks, click_sound(c["kind"]), c["t"], g, 0.0005, 0.005)
    sc = load(score_wav, 0, edl["seconds"] + 1)
    score = np.zeros((n, 2), np.float32)
    score[: len(sc)] = sc[:n]
    duck = 1 - 0.55 * np.clip(envelope(voice) / 0.15, 0, 1)[:, None]
    mix = amb * duck + score * (1 - 0.35 * (1 - duck)) + voice + trailer + clicks
    raw = out + ".f32"
    mix.astype(np.float32).tofile(raw)
    pass1 = subprocess.run(["ffmpeg", "-v", "info", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", raw,
                            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
    m = json.loads(pass1[pass1.rindex("{"):pass1.rindex("}") + 1])
    ln = (f"loudnorm=I=-16:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:"
          f"measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", raw,
                    "-af", f"{ln},aresample={SR}", "-t", f"{edl['seconds']:.3f}", out], check=True)
    os.remove(raw)
    print(f"  mix: measured {m['input_i']} LUFS, normalised to -16")


def main() -> None:
    edl_path, out = sys.argv[1], sys.argv[2]
    edl = json.load(open(edl_path))
    base = os.path.splitext(out)[0]
    cues = base + ".score.json"
    json.dump({"seconds": edl["seconds"] + 1, "cues": edl["score"]}, open(cues, "w"))
    here = os.path.dirname(os.path.abspath(__file__))
    subprocess.run([sys.executable, os.path.join(here, "score.py"), cues, base + ".score.wav"], check=True)
    render_audio(edl, base + ".score.wav", base + ".mix.wav")
    render_video(edl, base + ".video.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", base + ".video.mp4", "-i", base + ".mix.wav", "-map", "0:v",
                    "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-shortest",
                    "-movflags", "+faststart", out], check=True)
    print(f"{out}: {edl['seconds']:.1f} s")


if __name__ == "__main__":
    main()
