"""The promo's score, synthesised from oscillators and noise: no samples, no models.

python3 score.py CUES.json OUT.wav
CUES.json: {"seconds": total, "cues": [{"type": ..., "t": ..., ...}, ...]}
Cue types: pad, pluck (a Karplus-Strong motif), ostinato (low strings), drums,
braam, hit, riser, whoosh, tick (a clock for tension). Gains are dB.
"""
from __future__ import annotations

import json
import sys

import numpy as np
from scipy.signal import butter, lfilter, sosfilt

SR = 48000
rng = np.random.default_rng(1234)


def hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def db(g: float) -> float:
    return 10 ** (g / 20)


def env(n: int, a: float, r: float, hold: float | None = None) -> np.ndarray:
    """Attack, sustain, release over n samples (a and r in seconds)."""
    e = np.ones(n)
    na, nr = min(n, int(a * SR)), min(n, int(r * SR))
    if na:
        e[:na] = np.linspace(0, 1, na) ** 1.5
    if nr:
        e[-nr:] *= np.linspace(1, 0, nr) ** 2
    return e


def saw(f: np.ndarray | float, n: int, phase: float = 0.0) -> np.ndarray:
    ph = (np.cumsum(np.broadcast_to(f, (n,)) / SR) + phase) % 1.0
    return 2 * ph - 1


def lowpass(x: np.ndarray, fc: float, order: int = 2) -> np.ndarray:
    return sosfilt(butter(order, min(fc, SR / 2.2), "low", fs=SR, output="sos"), x)


def bandpass(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    return sosfilt(butter(2, [lo, min(hi, SR / 2.2)], "band", fs=SR, output="sos"), x)


def sweep_lowpass(x: np.ndarray, f0: float, f1: float, blocks: int = 64) -> np.ndarray:
    """A lowpass whose cutoff moves from f0 to f1 (exponentially), applied in blocks with carried state."""
    out = np.zeros_like(x)
    zi = np.zeros(2)
    edges = np.linspace(0, len(x), blocks + 1).astype(int)
    for k in range(blocks):
        fc = f0 * (f1 / f0) ** (k / max(1, blocks - 1))
        b, a = butter(2, min(fc, SR / 2.2), "low", fs=SR)
        seg = x[edges[k]:edges[k + 1]]
        out[edges[k]:edges[k + 1]], zi = lfilter(b, a, seg, zi=zi)
    return out


def stereo(x: np.ndarray, width: float = 0.0, pan: float = 0.0) -> np.ndarray:
    d = int(SR * 0.011 * width)
    left = x.copy()
    right = np.concatenate([np.zeros(d), x[:len(x) - d]]) if d else x.copy()
    lg, rg = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    return np.stack([left * lg * 1.414, right * rg * 1.414], 1)


class Mix:
    def __init__(self, seconds: float):
        self.buf = np.zeros((int(seconds * SR) + SR * 8, 2))
        self.rev = np.zeros_like(self.buf)

    def add(self, t: float, x: np.ndarray, send: float = 0.0) -> None:
        i = int(t * SR)
        if i < 0:
            x, i = x[-i:], 0
        j = min(len(self.buf), i + len(x))
        self.buf[i:j] += x[:j - i]
        if send:
            self.rev[i:j] += x[:j - i] * send

    def render(self, seconds: float) -> np.ndarray:
        # a cheap hall: a few long feedback combs on a darkened send, then summed in
        rev = np.zeros_like(self.rev)
        for ch in range(2):
            s = lowpass(self.rev[:, ch], 5000)
            for k, ms in enumerate((53.7, 61.3, 71.9, 83.1)):
                d = int(SR * ms / 1000 * (1.0 + 0.03 * ch))
                g = 0.84 - 0.02 * k
                b = np.zeros(d + 1)
                b[0] = 1
                a = np.zeros(d + 1)
                a[0], a[d] = 1, -g
                rev[:, ch] += lfilter(b, a, s) * 0.18
        out = self.buf + rev
        out = out[:int(seconds * SR)]
        peak = np.max(np.abs(out)) or 1
        out = np.tanh(out / peak * 1.6) / np.tanh(1.6) * db(-1.5)   # soft limiting to -1.5 dBFS
        return out


def pad(c: dict) -> np.ndarray:
    n = int(c["dur"] * SR)
    t = np.arange(n) / SR
    x = np.zeros(n)
    for m in c["chord"]:
        for det in (-0.07, 0.0, 0.06):
            f = hz(m + det)
            x += np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) + 0.3 * np.sin(2 * np.pi * 2 * f * t)
    x = lowpass(x, c.get("cutoff", 1800)) * env(n, c.get("attack", 2.5), c.get("release", 3.0))
    x *= 1 + 0.12 * np.sin(2 * np.pi * 0.2 * t)
    return stereo(x / (len(c["chord"]) * 3), width=0.8) * db(c.get("gain", -18))


def pluck(c: dict) -> np.ndarray:
    """A music-box / harp motif: Karplus-Strong strings on the notes, one per beat."""
    beat = 60 / c.get("bpm", 84)
    notes = c["notes"]
    n = int((len(notes) * beat + 3) * SR)
    x = np.zeros(n)
    for k, m in enumerate(notes):
        if m is None:
            continue
        f = hz(m)
        p = max(2, int(SR / f))
        buf = rng.uniform(-1, 1, p)
        L = int(2.6 * SR)
        y = np.zeros(L)
        for i in range(L):          # short enough loops: a few notes, a few seconds each
            v = buf[i % p]
            y[i] = v
            buf[i % p] = 0.996 * 0.5 * (v + buf[(i + 1) % p])
        s = int(k * beat * SR)
        e = min(n, s + L)
        x[s:e] += y[:e - s]
    x = lowpass(x, 4500)
    return stereo(x * 0.5, width=0.5, pan=c.get("pan", 0.15)) * db(c.get("gain", -16))


def ostinato(c: dict) -> np.ndarray:
    """Driving low strings: sixteenth notes on a root pattern, bright on the accents."""
    step = 60 / c.get("bpm", 120) / 4
    n = int(c["dur"] * SR)
    x = np.zeros(n)
    pattern = c["notes"]
    k = 0
    while k * step < c["dur"]:
        m = pattern[(k // 4) % len(pattern)]
        L = int(step * SR * 0.95)
        s = int(k * step * SR)
        f = hz(m)
        tone = saw(f, L) + 0.6 * saw(f * 2.003, L) + 0.4 * saw(f * 0.5, L)
        accent = 1.0 if k % 4 == 0 else 0.62
        tone *= env(L, 0.004, 0.06) * accent
        e = min(n, s + L)
        x[s:e] += tone[:e - s]
        k += 1
    x = lowpass(x, c.get("cutoff", 1400), 4)
    x *= env(n, c.get("attack", 0.5), c.get("release", 0.8))
    return stereo(x * 0.25, width=0.6) * db(c.get("gain", -14))


def kick(L: float = 0.6) -> np.ndarray:
    n = int(L * SR)
    t = np.arange(n) / SR
    f = 42 + 110 * np.exp(-t * 28)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6.5)
    return x + 0.25 * lowpass(rng.uniform(-1, 1, n), 2000) * np.exp(-t * 40)


def snare(L: float = 0.4) -> np.ndarray:
    n = int(L * SR)
    t = np.arange(n) / SR
    body = np.sin(2 * np.pi * 185 * t) * np.exp(-t * 22)
    noise = bandpass(rng.uniform(-1, 1, n), 1200, 9000) * np.exp(-t * 14)
    return 0.5 * body + 0.9 * noise


def drums(c: dict) -> np.ndarray:
    """A trailer groove: kick and taiko on the pattern's K/T steps, snare on S, in sixteenths."""
    step = 60 / c.get("bpm", 120) / 4
    n = int(c["dur"] * SR)
    x = np.zeros((n + SR, 2))
    pat = c.get("pattern", "K...S..KK.S...S.")
    sn, tk = snare(0.5), kick(1.2)
    k = 0
    while k * step < c["dur"]:
        ch = pat[k % len(pat)]
        s = int(k * step * SR)
        hit = {"K": kick(), "S": sn, "T": tk * 1.2}.get(ch)
        if hit is not None:
            x[s:s + len(hit)] += stereo(hit, width=0.3 if ch == "S" else 0.0)
        k += 1
    x = x[:n] * env(n, 0.01, 0.3)[:, None]
    return x * db(c.get("gain", -10))


def braam(c: dict) -> np.ndarray:
    """The brass blast: detuned low saws on a fifth, a lowpass opening and closing, and a sub."""
    L = c.get("dur", 3.8)
    n = int(L * SR)
    t = np.arange(n) / SR
    root = c.get("root", 38)          # D2
    x = np.zeros(n)
    for m in (root - 12, root, root + 7, root + 12):
        for det in (-0.12, -0.04, 0.05, 0.11):
            x += saw(hz(m + det), n, rng.uniform(0, 1))
    x = sweep_lowpass(x, 260, 2400, 48)
    x = np.tanh(x * 0.18) * 1.2
    x *= env(n, 0.07, L * 0.7)
    sub = np.sin(2 * np.pi * hz(root - 12) * t) * np.exp(-t * 0.9)
    return stereo(x * 0.5 + sub * 0.6, width=0.9) * db(c.get("gain", -6))


def hit(c: dict) -> np.ndarray:
    """A big boom for a cut: a taiko-like kick, a low thud, and a noise crack."""
    n = int(3.0 * SR)
    t = np.arange(n) / SR
    f = 38 + 70 * np.exp(-t * 9)
    boom = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.8)
    crack = bandpass(rng.uniform(-1, 1, n), 300, 6000) * np.exp(-t * 18)
    return stereo(boom + 0.4 * crack, width=0.5) * db(c.get("gain", -5))


def riser(c: dict) -> np.ndarray:
    """Noise and a gliding tone that swell into time t (the cue's t is where it lands)."""
    L = c.get("dur", 4.0)
    n = int(L * SR)
    t = np.arange(n) / SR
    k = t / L
    noise = sweep_lowpass(rng.uniform(-1, 1, n), 300, 9000, 64) * k ** 2.5
    f = hz(c.get("from", 50)) * (2 ** (k * c.get("octaves", 2.5)))
    tone = saw(f, n) * 0.3 * k ** 2
    return stereo((noise + lowpass(tone, 3000)) * 0.6, width=0.8) * db(c.get("gain", -10))


def whoosh(c: dict) -> np.ndarray:
    L = c.get("dur", 1.2)
    n = int(L * SR)
    k = np.arange(n) / n
    shape = np.sin(np.pi * k) ** 2
    x = sweep_lowpass(rng.uniform(-1, 1, n), 400, 6000, 32) * shape
    return stereo(x, width=1.0, pan=c.get("pan", 0.0)) * db(c.get("gain", -12))


def tick(c: dict) -> np.ndarray:
    """A low clock: a woody tick every beat, for tension under narration."""
    beat = 60 / c.get("bpm", 100)
    n = int(c["dur"] * SR)
    x = np.zeros(n)
    L = int(0.05 * SR)
    t = np.arange(L) / SR
    click = np.sin(2 * np.pi * 1800 * t) * np.exp(-t * 160)
    k = 0
    while k * beat < c["dur"] - 0.05:
        s = int(k * beat * SR)
        x[s:s + L] += click * (1.0 if k % 2 == 0 else 0.7)
        k += 1
    return stereo(x, width=0.2) * db(c.get("gain", -24))


KINDS = {"pad": pad, "pluck": pluck, "ostinato": ostinato, "drums": drums, "braam": braam, "hit": hit,
         "riser": riser, "whoosh": whoosh, "tick": tick}


def main() -> None:
    spec = json.load(open(sys.argv[1]))
    mix = Mix(spec["seconds"])
    for c in spec["cues"]:
        x = KINDS[c["type"]](c)
        start = c["t"] - (c.get("dur", 4.0) if c["type"] == "riser" else 0)
        mix.add(start, x, send=c.get("reverb", 0.25))
    out = mix.render(spec["seconds"])
    pcm = (np.clip(out, -1, 1) * 32767).astype("<i2")
    import wave
    with wave.open(sys.argv[2], "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(f"{sys.argv[2]}: {spec['seconds']:.1f} s, {len(spec['cues'])} cues")


if __name__ == "__main__":
    main()
