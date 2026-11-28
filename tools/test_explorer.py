#!/usr/bin/env python3
"""Verify drone/view replay, assisted handling and actual X11 pause-menu clicks."""
from __future__ import annotations

import argparse
import ctypes as C
import math
import os
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
EXPLORER = re.compile(r"explorer ([\w-]+): drone=(\d) camera=([-\d.,]+) view=(\w+) easy=(\d) health=([\d.]+)")
SKY = re.compile(r"sky ([\w-]+): lat=([-\d.]+) lon=([-\d.]+) sun=([-\d.]+) moon=([\d.]+)")
HANDLING = re.compile(r"handling ([\w-]+): side=([-\d.]+) spin=([-\d.]+) health=([\d.]+)")


class X11:
    def __init__(self):
        self.x = C.CDLL("libX11.so.6")
        self.xt = C.CDLL("libXtst.so.6")
        signatures = {
            "XOpenDisplay": ([C.c_char_p], C.c_void_p),
            "XDefaultRootWindow": ([C.c_void_p], C.c_ulong),
            "XQueryTree": ([C.c_void_p, C.c_ulong, C.POINTER(C.c_ulong), C.POINTER(C.c_ulong), C.POINTER(C.POINTER(C.c_ulong)), C.POINTER(C.c_uint)], C.c_int),
            "XFetchName": ([C.c_void_p, C.c_ulong, C.POINTER(C.c_char_p)], C.c_int),
            "XFree": ([C.c_void_p], C.c_int),
            "XSetInputFocus": ([C.c_void_p, C.c_ulong, C.c_int, C.c_ulong], C.c_int),
            "XKeysymToKeycode": ([C.c_void_p, C.c_ulong], C.c_ubyte),
            "XStringToKeysym": ([C.c_char_p], C.c_ulong),
            "XTranslateCoordinates": ([C.c_void_p, C.c_ulong, C.c_ulong, C.c_int, C.c_int, C.POINTER(C.c_int), C.POINTER(C.c_int), C.POINTER(C.c_ulong)], C.c_int),
            "XFlush": ([C.c_void_p], C.c_int),
            "XCloseDisplay": ([C.c_void_p], C.c_int),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.x, name)
            function.argtypes, function.restype = args, result
        self.xt.XTestFakeKeyEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
        self.xt.XTestFakeButtonEvent.argtypes = [C.c_void_p, C.c_uint, C.c_int, C.c_ulong]
        self.xt.XTestFakeMotionEvent.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_ulong]
        self.display = self.x.XOpenDisplay(None)
        if not self.display:
            raise RuntimeError("Use an isolated X11 display for native menu tests.")
        self.root = self.x.XDefaultRootWindow(self.display)

    def windows(self):
        root, parent, count = C.c_ulong(), C.c_ulong(), C.c_uint()
        children = C.POINTER(C.c_ulong)()
        self.x.XQueryTree(self.display, self.root, C.byref(root), C.byref(parent), C.byref(children), C.byref(count))
        found = []
        for i in range(count.value):
            name = C.c_char_p()
            if self.x.XFetchName(self.display, children[i], C.byref(name)):
                if name.value and b"Out on Parole" in name.value:
                    found.append(int(children[i]))
                self.x.XFree(name)
        if children:
            self.x.XFree(children)
        return found

    def key(self, name):
        key = self.x.XKeysymToKeycode(self.display, self.x.XStringToKeysym(name.encode()))
        self.xt.XTestFakeKeyEvent(self.display, key, 1, 0)
        self.x.XFlush(self.display)
        time.sleep(0.4)   # longer than a software-rendered frame, or the game never sees the key down
        self.xt.XTestFakeKeyEvent(self.display, key, 0, 0)
        self.x.XFlush(self.display)
        time.sleep(0.12)

    def click(self, window, x, y):
        rx, ry, child = C.c_int(), C.c_int(), C.c_ulong()
        self.x.XTranslateCoordinates(self.display, window, self.root, 0, 0, C.byref(rx), C.byref(ry), C.byref(child))
        self.xt.XTestFakeMotionEvent(self.display, -1, rx.value + int(x), ry.value + int(y), 0)
        self.x.XFlush(self.display)
        time.sleep(0.1)
        self.xt.XTestFakeButtonEvent(self.display, 1, 1, 0)
        self.x.XFlush(self.display)
        time.sleep(0.4)
        self.xt.XTestFakeButtonEvent(self.display, 1, 0, 0)
        self.x.XFlush(self.display)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=ROOT / "build/oop-test")
    parser.add_argument("--output", type=Path, default=ROOT / "runs/explorer-tests")
    parser.add_argument("--menu", action="store_true", help="Click live native menu buttons on the current isolated display")
    parser.add_argument("--menu-only", action="store_true", help="Run only native menu checks")
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    binary = str(args.binary.resolve())

    def run(name, script, extra=()):
        folder = output / name
        folder.mkdir(exist_ok=True)
        with (folder / "game.log").open("w") as log:
            subprocess.run([binary, "--fast", "--seed", "1", "--hours", "16", "--realdate", "1795755600", "--size", "1280x720",
                            "--script", str(script), "--shots", str(folder), *map(str, extra)], cwd=ROOT,
                           stdout=log, stderr=subprocess.STDOUT, check=True)
        return (folder / "game.log").read_text()

    if not args.menu_only:
        replay = output / "flight.inp"
        source = ROOT / "tools/explorer_review.txt"
        recorded = run("recorded", source, ("--save-inputs", replay))
        snapshots = output / "snapshots.txt"
        snapshots.write_text("\n".join(line for line in source.read_text().splitlines() if len(line.split()) > 1 and line.split()[1] == "shot") + "\n")
        replayed = run("replayed", snapshots, ("--replay", replay))
        expected, actual = EXPLORER.findall(recorded), EXPLORER.findall(replayed)
        assert expected == actual, (expected, actual)
        states = {row[0]: row[1:] for row in expected}
        drone = tuple(map(float, states["drone"][1].split(",")))
        flying = tuple(map(float, states["flying"][1].split(",")))
        assert math.dist(drone, flying) > 20 and flying[1] - drone[1] > 10
        assert states["pixel"][2] == "PIXEL" and states["ascii"][2] == "ASCII"
        assert states["returned"][0] == "0" and float(states["returned"][1].split(",")[1]) < 5
        assert all(float(row[-1]) == 100 for row in states.values())
        skies = {row[0]: tuple(map(float, row[1:])) for row in SKY.findall(recorded)}
        assert abs(skies["fast-b"][2] - skies["fast-a"][2]) > 10
        assert replay.stat().st_size % 20 == 0
        print("explorer-replay-ok: flight, altitude, return, pixel/ASCII, healthy player and accelerated sky", flush=True)

        easy = HANDLING.findall(run("easy", ROOT / "tools/driving_review.txt", ("--driving", "easy")))
        classic = HANDLING.findall(run("classic", ROOT / "tools/driving_review.txt", ("--driving", "classic")))
        easy_spin = max(abs(float(row[2])) for row in easy)
        classic_spin = max(abs(float(row[2])) for row in classic)
        assert 0.05 < easy_spin < classic_spin * 0.8, (easy, classic)
        assert all(float(row[3]) > 950 for row in easy)
        print(f"easy-driving-ok: peak turn rate {easy_spin:.2f} vs classic {classic_spin:.2f} rad/s in the same steering sequence", flush=True)

    if args.menu or args.menu_only:
        if os.environ.get("OOP_ISOLATED_X11") != "1":
            raise RuntimeError("Run menu checks with OOP_ISOLATED_X11=1 under xvfb-run on the build worker.")
        x = X11()
        try:
            for label, index, code in (("credits", 1, None), ("choose-city", 2, 0), ("quit", 3, 20)):
                previous = set(x.windows())
                with (output / f"menu-{label}.log").open("w") as log:
                    game = subprocess.Popen([binary, "--city", "none", "--size", "1280x720", "--time-scale", "0"], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
                    try:
                        deadline = time.monotonic() + 30
                        window = None
                        while time.monotonic() < deadline:
                            created = set(x.windows()) - previous
                            if created:
                                window = created.pop()
                                break
                            assert game.poll() is None
                            time.sleep(0.1)
                        assert window, "No game window"
                        while time.monotonic() < deadline:
                            if "ready: interactive frame" in (output / f"menu-{label}.log").read_text():
                                break
                            assert game.poll() is None
                            time.sleep(0.1)
                        else:
                            raise AssertionError("Game did not present its first interactive frame")
                        x.x.XSetInputFocus(x.display, window, 2, 0)
                        x.key("Escape")
                        scale = 720 / 1080
                        x.click(window, 640 + (index - 1.5) * 216 * scale, 720 - 82 * scale)
                        if code is None:   # Credits opens over the pause menu; Escape closes it and the game keeps running
                            time.sleep(2.5)
                            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size", "1280x720",
                                            "-i", os.environ["DISPLAY"], "-frames:v", "1", str(output / "menu-credits.png")], check=False)
                            x.key("Escape")
                            time.sleep(1.0)
                            assert game.poll() is None, "Credits closed the game"
                        else:
                            assert game.wait(timeout=10) == code
                    finally:
                        if game.poll() is None:
                            game.terminate()
                            game.wait(timeout=5)
                print(f"menu-{label}-click-ok: " + ("still running" if code is None else f"exit code {code}"), flush=True)
        finally:
            x.x.XCloseDisplay(x.display)


if __name__ == "__main__":
    main()
