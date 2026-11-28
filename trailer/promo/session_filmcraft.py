"""Tonight: Cash opens the promo's own FilmCraft project, drags the playhead back to day one, then
exports. Records media/s-filmcraft.mp4 and its event log.

Run on legion from the promo work folder:
    python3 session_filmcraft.py PROJECT.fcproj FROM_SECONDS TO_SECONDS
FROM is where the playhead waits when he opens the project (the start of his trailer); TO is the
day one moment he scrubs back to (him at the laptop). Marks: open, scrub, landed, back, export_mode,
export_click, done.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

from xdrive import Session, start, tile

DISPLAY, PORT = ":95", 47315
TICKS = 254016000000


def main() -> None:
    project, t_from, t_to = os.path.abspath(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
    subprocess.run(["sh", "appsession.sh", "stop", DISPLAY.lstrip(":")])
    time.sleep(1)
    ctl = start("filmcraft", DISPLAY, PORT, project)
    s = Session(DISPLAY, "media/s-filmcraft.mp4", seed=9)
    for _ in range(120):
        ui = ctl.call("ui.inspect")
        if ui.get("activeSequence") and os.path.basename(project).split(".")[0] in json.dumps(ctl.call(
                "engine.execute", command="project.inspect", params={})):
            break
        time.sleep(0.5)
    time.sleep(2)
    s.x.fill_screen()
    time.sleep(3)
    ctl.call("ui.set", timeline={"fit": True})
    ctl.run("playhead.set", seconds=t_from)
    ctl.call("ui.set", export={"location": os.path.abspath("media"), "fileName": "Out on Parole - Cash Calloway promo"})
    time.sleep(1.5)
    # ruler pixels for sequence seconds, from two hit tests
    y_ruler = 720
    a = ctl.call("ui.timeline.hit", x=900, y=y_ruler)["time"] / TICKS
    b = ctl.call("ui.timeline.hit", x=1700, y=y_ruler)["time"] / TICKS

    def x_at(sec: float) -> float:
        return 900 + (sec - a) * 800 / (b - a)

    s.x.warp(*tile("FilmCraft"))
    s.x.focus()
    time.sleep(1)

    s.start()
    s.mark("open")
    s.hold(1.6)
    s.glide(x_at(t_from) + 3, y_ruler + 4, 1.4)      # onto the playhead in the ruler
    s.hold(0.5)
    s.mark("scrub")
    s.drag(x_at(t_from) + 3, y_ruler + 4, x_at(t_to), y_ruler + 4, 3.2, ease="out")
    s.mark("landed")
    s.glide(x_at(t_to) + 60, y_ruler + 150, 0.8)     # off the ruler so the playhead shows
    s.hold(6.0)                                       # the film cuts away to day one here
    s.mark("back")
    s.key("End")
    s.hold(1.2)
    s.mark("export_mode")
    s.click(190, 19, 0.9)                             # the Export mode tab in the header
    s.hold(1.8)
    s.mark("export_click")
    s.click(1851, 1089, 1.1)                          # Export
    end, began = time.time() + 300, False
    while time.time() < end:                          # until the export job has run and finished
        time.sleep(0.5)
        running = (ctl.call("perf.stats").get("jobs") or {}).get("running", 0)
        began |= running > 0
        if began and not running:
            break
    s.mark("done")
    s.hold(3.0)
    s.stop()
    print(json.dumps(s.marks))
    subprocess.run(["sh", "appsession.sh", "stop", DISPLAY.lstrip(":")])


if __name__ == "__main__":
    main()
