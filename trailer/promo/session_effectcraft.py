"""Tonight: Cash opens his "STAY OUT OF TROUBLE" title card in EffectCraft and scrubs it in.
Records media/s-effectcraft.mp4 and its event log.

Run on legion from the promo work folder: python3 session_effectcraft.py
Marks: open, scrub, landed.
"""
from __future__ import annotations

import json
import os
import subprocess
import time

from xdrive import Session, centre, start, tile

DISPLAY, PORT = ":96", 47316


def main() -> None:
    card = os.path.abspath("media/Stay out of trouble.ecproj")
    subprocess.run(["sh", "appsession.sh", "stop", DISPLAY.lstrip(":")])
    time.sleep(1)
    ctl = start("effectcraft", DISPLAY, PORT, card)
    s = Session(DISPLAY, "media/s-effectcraft.mp4", seed=7)
    for _ in range(120):
        if "STAY OUT OF TROUBLE" in json.dumps(ctl.elements("timeline.layer")):
            break
        time.sleep(0.5)
    time.sleep(2)
    s.x.fill_screen()
    time.sleep(3)
    cti = centre(ctl.find("timeline.cti"))
    bar = ctl.find("timeline.layer.72.bar")["rect"]
    x_end = bar[0] + bar[2] * 0.8
    s.x.warp(*tile("EffectCraft"))
    s.x.focus()
    time.sleep(1)

    s.start()
    s.mark("open")
    s.hold(0.7)
    s.glide(*cti, 0.7)
    s.mark("scrub")
    s.drag(cti[0], cti[1], x_end, cti[1], 2.6, ease="out")
    s.mark("landed")
    s.glide(x_end + 40, cti[1] + 260, 0.5)
    s.hold(2.5)
    s.stop()
    print(json.dumps(s.marks))
    subprocess.run(["sh", "appsession.sh", "stop", DISPLAY.lstrip(":")])


if __name__ == "__main__":
    main()
