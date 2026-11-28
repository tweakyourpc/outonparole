"""Tonight: Cash opens his poster in PhotoCraft. Records media/s-photocraft.mp4 and its event log.

Run on legion from the promo work folder: python3 session_photocraft.py
"""
from __future__ import annotations

import json
import os
import subprocess
import time

from xdrive import Session, start, tile

DISPLAY, PORT = ":94", 47314


def main() -> None:
    poster = os.path.abspath("media/Out on Parole poster.png")
    ctl = start("photocraft", DISPLAY, PORT, poster)
    s = Session(DISPLAY, "media/s-photocraft.mp4", seed=5)
    for _ in range(60):          # the poster is open once its document shows in the UI state
        if "poster" in json.dumps(ctl.call("ui.inspect")):
            break
        time.sleep(0.5)
    time.sleep(2)
    s.x.fill_screen()
    time.sleep(2)
    s.x.warp(*tile("PhotoCraft"))
    s.x.focus()
    time.sleep(1)

    s.start()
    s.mark("open")
    s.hold(1.0)
    s.click(1740, 656, 0.9)          # the Background layer
    s.hold(0.5)
    s.glide(815, 640, 0.8)           # onto Cash
    s.mark("zoom")
    s.key("ctrl+equal")
    s.hold(0.6)
    s.key("ctrl+equal")
    s.hold(1.2)
    s.click(1758, 287, 0.8)          # the Adjustments tab
    s.mark("adjust")
    s.hold(2.0)
    s.stop()
    print(json.dumps(s.marks))
    subprocess.run(["sh", "appsession.sh", "stop", DISPLAY.lstrip(":")])


if __name__ == "__main__":
    main()
