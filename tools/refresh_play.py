#!/usr/bin/env python3
"""Close this checkout's game/picker windows gracefully, then open the current picker."""
from __future__ import annotations

import ctypes as C
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


class Data(C.Union):
    _fields_ = [("values", C.c_long * 5), ("bytes", C.c_char * 20)]


class Message(C.Structure):
    _fields_ = [("type", C.c_int), ("serial", C.c_ulong), ("send_event", C.c_int), ("display", C.c_void_p),
                ("window", C.c_ulong), ("message_type", C.c_ulong), ("format", C.c_int), ("data", Data)]


class Event(C.Union):
    _fields_ = [("message", Message), ("padding", C.c_long * 24)]


def belongs_here(pid: int) -> bool:
    try:
        proc = Path(f"/proc/{pid}")
        if proc.stat().st_uid != os.getuid():
            return False
        executable = os.readlink(proc / "exe").removesuffix(" (deleted)")
        if executable == str(ROOT / "build/oop-test"):
            return True
        return proc.joinpath("cwd").resolve() == ROOT and b"city_picker.py" in proc.joinpath("cmdline").read_bytes()
    except (OSError, ValueError):
        return False


def main():
    x = C.CDLL("libX11.so.6")
    x.XOpenDisplay.argtypes = [C.c_char_p]
    x.XOpenDisplay.restype = C.c_void_p
    x.XInternAtom.argtypes = [C.c_void_p, C.c_char_p, C.c_int]
    x.XInternAtom.restype = C.c_ulong
    x.XSendEvent.argtypes = [C.c_void_p, C.c_ulong, C.c_int, C.c_long, C.c_void_p]
    x.XFlush.argtypes = [C.c_void_p]
    x.XCloseDisplay.argtypes = [C.c_void_p]
    display = x.XOpenDisplay(None)
    if not display:
        raise SystemExit("An X11 desktop display is required.")
    try:
        windows = subprocess.check_output(["xwininfo", "-root", "-tree"], text=True)
        closed = set()
        for window in re.findall(r'(0x[0-9a-f]+) "Out on Parole[^"\n]*"', windows):
            prop = subprocess.run(["xprop", "-id", window, "_NET_WM_PID"], capture_output=True, text=True)
            match = re.search(r"= (\d+)", prop.stdout)
            if not match or not belongs_here(int(match[1])):
                continue
            event = Event()
            event.message.type = 33
            event.message.display = display
            event.message.window = int(window, 16)
            event.message.message_type = x.XInternAtom(display, b"WM_PROTOCOLS", 0)
            event.message.format = 32
            event.message.data.values[0] = x.XInternAtom(display, b"WM_DELETE_WINDOW", 0)
            x.XSendEvent(display, int(window, 16), 0, 0, C.byref(event))
            x.XFlush(display)
            closed.add(int(match[1]))
        deadline = time.monotonic() + 5
        while any(belongs_here(pid) for pid in closed) and time.monotonic() < deadline:
            time.sleep(0.1)
        if any(belongs_here(pid) for pid in closed):
            raise SystemExit("An existing game window is still closing. Try again after it closes.")
    finally:
        x.XCloseDisplay(display)
    os.chdir(ROOT)
    os.execv(sys.executable, [sys.executable, str(ROOT / "tools/city_picker.py")])


if __name__ == "__main__":
    main()
