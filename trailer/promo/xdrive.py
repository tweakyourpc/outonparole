"""Drive a real ArtCraft app on a private Xvfb display and record it.

The X pointer and keyboard are driven through XTest (ctypes, no extra
packages), so the recorded cursor glides and every keystroke is a real key
press. The app's own control port answers where its widgets are and runs
commands. ffmpeg's x11grab records the screen with the cursor; every input
event is logged with its time on the recording, for the sound effects.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import json
import math
import os
import random
import socket
import subprocess
import time

W, H = 1920, 1140                 # the session screen: the laptop's 1280x760 app area at 1.5x


class X:
    """The smallest XTest driver: pointer, buttons, keys, and fitting top-level windows to the screen."""

    def __init__(self, display: str):
        self.x11 = ctypes.CDLL(ctypes.util.find_library("X11"))
        self.xt = ctypes.CDLL(ctypes.util.find_library("Xtst"))
        self.x11.XOpenDisplay.restype = ctypes.c_void_p
        self.x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.d = self.x11.XOpenDisplay(display.encode())
        if not self.d:
            raise SystemExit(f"cannot open display {display}")
        vp, ul, ui, i = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_uint, ctypes.c_int
        self.x11.XDefaultRootWindow.restype = ul
        self.x11.XDefaultRootWindow.argtypes = [vp]
        self.x11.XStringToKeysym.restype = ul
        self.x11.XStringToKeysym.argtypes = [ctypes.c_char_p]
        self.x11.XKeysymToKeycode.restype = ctypes.c_ubyte
        self.x11.XKeysymToKeycode.argtypes = [vp, ul]
        self.x11.XKeycodeToKeysym.restype = ul
        self.x11.XKeycodeToKeysym.argtypes = [vp, ctypes.c_ubyte, i]
        self.x11.XFlush.argtypes = [vp]
        self.x11.XQueryTree.argtypes = [vp, ul, ctypes.POINTER(ul), ctypes.POINTER(ul),
                                        ctypes.POINTER(ctypes.POINTER(ul)), ctypes.POINTER(ui)]
        self.x11.XMoveResizeWindow.argtypes = [vp, ul, i, i, ui, ui]
        self.x11.XRaiseWindow.argtypes = [vp, ul]
        self.x11.XFree.argtypes = [vp]
        self.x11.XGetGeometry.argtypes = [vp, ul, ctypes.POINTER(ul), ctypes.POINTER(i), ctypes.POINTER(i),
                                          ctypes.POINTER(ui), ctypes.POINTER(ui), ctypes.POINTER(ui), ctypes.POINTER(ui)]
        self.x11.XSetInputFocus.argtypes = [vp, ul, i, ul]
        self.xt.XTestFakeMotionEvent.argtypes = [vp, i, i, i, ul]
        self.xt.XTestFakeButtonEvent.argtypes = [vp, ui, i, ul]
        self.xt.XTestFakeKeyEvent.argtypes = [vp, ui, i, ul]
        self.root = self.x11.XDefaultRootWindow(self.d)
        self.pos = (W / 2, H / 2)

    def flush(self) -> None:
        self.x11.XFlush(self.d)

    def warp(self, x: float, y: float) -> None:
        self.xt.XTestFakeMotionEvent(self.d, -1, int(round(x)), int(round(y)), 0)
        self.flush()
        self.pos = (x, y)

    def windows(self) -> list[tuple[int, int, int]]:
        """Top-level windows that are drawn: (id, width, height)."""
        r, parent = ctypes.c_ulong(), ctypes.c_ulong()
        kids = ctypes.POINTER(ctypes.c_ulong)()
        n = ctypes.c_uint()
        self.x11.XQueryTree(self.d, self.root, ctypes.byref(r), ctypes.byref(parent), ctypes.byref(kids), ctypes.byref(n))
        out = []
        for k in range(n.value):
            w = kids[k]
            root, x, y = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_int()
            ww, hh, b, dep = ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint()
            if self.x11.XGetGeometry(self.d, w, ctypes.byref(root), ctypes.byref(x), ctypes.byref(y),
                                     ctypes.byref(ww), ctypes.byref(hh), ctypes.byref(b), ctypes.byref(dep)):
                if ww.value > 200 and hh.value > 200:
                    out.append((w, ww.value, hh.value))
        if kids:
            self.x11.XFree(kids)
        return out

    def fill_screen(self) -> int:
        n = 0
        for w, ww, hh in self.windows():
            if (ww, hh) != (W, H):
                self.x11.XMoveResizeWindow(self.d, w, 0, 0, W, H)
            self.x11.XRaiseWindow(self.d, w)
            n += 1
        self.flush()
        return n

    def focus(self) -> None:
        """No window manager runs, so give the biggest window the keyboard."""
        wins = sorted(self.windows(), key=lambda w: w[1] * w[2])
        if wins:
            self.x11.XSetInputFocus(self.d, wins[-1][0], 2, 0)    # RevertToParent, CurrentTime
            self.flush()

    def keycode(self, name: str) -> tuple[int, bool]:
        sym = self.x11.XStringToKeysym(name.encode())
        if not sym:
            raise ValueError(f"no keysym {name}")
        kc = self.x11.XKeysymToKeycode(self.d, sym)
        shift = self.x11.XKeycodeToKeysym(self.d, kc, 0) != sym
        return kc, shift

    def key_event(self, kc: int, down: bool) -> None:
        self.xt.XTestFakeKeyEvent(self.d, kc, 1 if down else 0, 0)
        self.flush()

    def button(self, b: int, down: bool) -> None:
        self.xt.XTestFakeButtonEvent(self.d, b, 1 if down else 0, 0)
        self.flush()


CHAR_KEYS = {" ": "space", ".": "period", ",": "comma", "'": "apostrophe", ":": "colon", ";": "semicolon",
             "!": "exclam", "?": "question", "-": "minus", '"': "quotedbl", "(": "parenleft", ")": "parenright",
             "\n": "Return", "&": "ampersand", "/": "slash"}


class Control:
    """An ArtCraft app's control port. FilmCraft takes the token as "token", WordCraft as "key"."""

    def __init__(self, port: int, secret: str, field: str):
        self.port, self.secret, self.field, self.n = port, secret, field, 0

    def call(self, method: str, **params):
        """field "auth" (PhotoCraft): an auth request opens every connection; otherwise the secret rides along."""
        self.n += 1
        req = {"id": self.n, "method": method}
        if self.field != "auth":
            req[self.field] = self.secret
        if params:
            req["params"] = params
        s = socket.create_connection(("127.0.0.1", self.port), timeout=120)
        f = s.makefile("rw")
        if self.field == "auth":
            f.write(json.dumps({"id": "auth", "method": "auth", "params": {"token": self.secret}}) + "\n")
            f.flush()
            hello = json.loads(f.readline())
            if not hello.get("ok"):
                raise RuntimeError(f"auth: {hello.get('error')}")
        f.write(json.dumps(req) + "\n")
        f.flush()
        reply = json.loads(f.readline())
        s.close()
        if not reply.get("ok"):
            raise RuntimeError(f"{method} {params}: {reply.get('error')}")
        return reply.get("result")

    def run(self, command: str, **params):
        return self.call("engine.execute", command=command, params=params)

    def elements(self, prefix: str = "") -> list[dict]:
        r = self.call("ui.elements", **({"prefix": prefix} if prefix else {}))
        return r.get("elements", r) if isinstance(r, dict) else r

    def find(self, element_id: str = "", label: str = "", prefix: str = "") -> dict:
        for e in self.elements(prefix):
            if (element_id and e.get("id") == element_id) or (label and e.get("label") == label):
                return e
        raise KeyError(element_id or label)

    def wait(self, seconds: float = 90) -> None:
        end = time.time() + seconds
        while time.time() < end:
            try:
                self.call("ui.inspect")
                return
            except (OSError, RuntimeError, ValueError):
                time.sleep(0.5)
        raise SystemExit(f"control port {self.port} did not answer")


def centre(e: dict) -> tuple[float, float]:
    r = e["rect"]
    if isinstance(r, dict):
        return r["x"] + r["w"] / 2, r["y"] + r["h"] / 2
    if len(r) == 4 and r[2] > r[0] and r[3] > r[1] and r[2] > 40:   # [x0, y0, x1, y1]
        return (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
    return r[0] + r[2] / 2, r[1] + r[3] / 2


class Session:
    """A recording of one display, with the input log on the recording's clock."""

    def __init__(self, display: str, out: str, seed: int = 3):
        self.x = X(display)
        self.display, self.out = display, out
        self.events: list[dict] = []
        self.marks: dict[str, float] = {}
        self.rng = random.Random(seed)
        self.rec = None
        self.t0 = 0.0

    def start(self) -> None:
        self.rec = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "x11grab", "-draw_mouse", "1",
                                     "-framerate", "30", "-video_size", f"{W}x{H}", "-i", self.display,
                                     "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p",
                                     self.out], stdin=subprocess.PIPE)
        self.t0 = time.monotonic() + 0.35            # x11grab's first frame lands about a third of a second in
        time.sleep(1.0)

    def stop(self) -> None:
        time.sleep(0.6)
        self.rec.communicate(b"q")
        log = {"events": self.events, "marks": self.marks, "size": [W, H]}
        json.dump(log, open(os.path.splitext(self.out)[0] + ".events.json", "w"), indent=1)

    def t(self) -> float:
        return time.monotonic() - self.t0

    def log(self, kind: str, **kw) -> None:
        self.events.append({"t": round(self.t(), 3), "kind": kind, **kw})

    def mark(self, name: str) -> None:
        self.marks[name] = round(self.t(), 3)

    def hold(self, secs: float) -> None:
        time.sleep(secs)

    def glide(self, x: float, y: float, secs: float = 0.7) -> None:
        """An eased move with a slight arc, as a hand moves a mouse."""
        x0, y0 = self.x.pos
        n = max(2, int(secs * 60))
        bend = self.rng.uniform(-0.08, 0.08) * math.hypot(x - x0, y - y0)
        for i in range(1, n + 1):
            k = i / n
            k = k * k * (3 - 2 * k)
            ox, oy = -(y - y0), x - x0
            ln = math.hypot(ox, oy) or 1
            arc = math.sin(math.pi * k) * bend
            self.x.warp(x0 + (x - x0) * k + ox / ln * arc, y0 + (y - y0) * k + oy / ln * arc)
            time.sleep(secs / n)
        self.x.warp(x, y)

    def click(self, x: float | None = None, y: float | None = None, secs: float = 0.7, button: int = 1) -> None:
        if x is not None:
            self.glide(x, y, secs)
            time.sleep(0.08)
        self.log("click", x=round(self.x.pos[0]), y=round(self.x.pos[1]))
        self.x.button(button, True)
        time.sleep(0.07)
        self.x.button(button, False)

    def drag(self, x0: float, y0: float, x1: float, y1: float, secs: float, ease: str = "inout") -> None:
        self.glide(x0, y0, 0.6)
        time.sleep(0.1)
        self.log("press", x=round(x0), y=round(y0))
        self.x.button(1, True)
        n = max(2, int(secs * 60))
        for i in range(1, n + 1):
            k = i / n
            k = k * k * (3 - 2 * k) if ease == "inout" else 1 - (1 - k) ** 3
            self.x.warp(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k)
            time.sleep(secs / n)
        time.sleep(0.15)
        self.x.button(1, False)
        self.log("release", x=round(x1), y=round(y1))

    def key(self, combo: str) -> None:
        """A key or chord, e.g. "Return", "ctrl+s", "shift+End"."""
        mods = {"ctrl": "Control_L", "shift": "Shift_L", "alt": "Alt_L"}
        parts = combo.split("+")
        held = [self.x.keycode(mods[p])[0] for p in parts[:-1]]
        kc, shift = self.x.keycode(parts[-1])
        for m in held:
            self.x.key_event(m, True)
        self.log("key", key=combo)
        self.x.key_event(kc, True)
        time.sleep(0.05)
        self.x.key_event(kc, False)
        for m in reversed(held):
            self.x.key_event(m, False)
        time.sleep(0.05)

    def type(self, text: str, seconds: float | None = None, cps: float = 12.0) -> None:
        """Type like a person: steady keys, a little longer at spaces and after punctuation.
        With `seconds`, the whole text takes that long (to sit under a voice line)."""
        weights = []
        for i, ch in enumerate(text):
            w = 1.0
            if ch == " ":
                w = 1.25
            if i and text[i - 1] in ".,:?!":
                w = 2.4
            weights.append(w * self.rng.uniform(0.75, 1.3))
        total = sum(weights)
        per = (seconds / total) if seconds else 1.0 / cps
        shift_kc = self.x.keycode("Shift_L")[0]
        for ch, w in zip(text, weights):
            name = CHAR_KEYS.get(ch, ch)
            kc, shift = self.x.keycode(name)
            if shift:
                self.x.key_event(shift_kc, True)
            self.log("type", ch=ch)
            self.x.key_event(kc, True)
            time.sleep(0.03)
            self.x.key_event(kc, False)
            if shift:
                self.x.key_event(shift_kc, False)
            time.sleep(max(0.0, per * w - 0.03))


# the laptop desktop as the game draws it from the stub ~/Applications (Chrome first, then by name)
DESKTOP = ["Chrome", "AniCraft", "ArtCraft Launcher", "CadCraft", "DeckCraft", "DesignCraft", "EffectCraft",
           "FigCraft", "FilmCraft", "GridCraft", "LightCraft", "PhotoCraft", "SoundCraft", "VectorCraft", "WordCraft"]


def tile(name: str) -> tuple[float, float]:
    """Where the game's "lapcur NAME" leaves the pointer on that tile (laptop.c tile_rect), in session pixels."""
    i = DESKTOP.index(name)
    x, y = 66 + (i % 7) * 164, 172 + (i // 7) * 128
    return (x + 150 * 0.55) * 1.5, (y + 116 * 0.42) * 1.5


def start(app: str, display: str, port: int, *args: str) -> Control:
    subprocess.run(["sh", "appsession.sh", "start", display.lstrip(":"), app, str(port), *args], check=True)
    if app == "wordcraft":
        key = f"sess/home-wordcraft/.config/wordcraft/control-key.local-{port}"
        for _ in range(120):
            if os.path.exists(key):
                break
            time.sleep(0.5)
        ctl = Control(port, open(key).read().strip(), "key")
    else:   # PhotoCraft authenticates each connection first; FilmCraft and EffectCraft take a token field
        ctl = Control(port, open(f"sess/{app}.token").read().strip(), "auth" if app == "photocraft" else "token")
    ctl.wait()
    return ctl
