"""Day one: Cash types his story in WordCraft. Records media/s-wordcraft.mp4 and its event log.

Run on legion from the promo work folder: python3 session_wordcraft.py
Each sentence is typed in the time its voice line takes, so the narration can
sit under the typing. Marks: "open", "title", each line id, "saved".
"""
from __future__ import annotations

import json
import os
import subprocess
import time

from xdrive import Session, start, tile

DISPLAY, PORT = ":93", 47313
def main() -> None:
    promo = json.load(open("promo.json"))
    voice = json.load(open("voice/voice.json"))
    wc = promo["wordcraft"]
    os.makedirs("media", exist_ok=True)
    ctl = start("wordcraft", DISPLAY, PORT)
    s = Session(DISPLAY, "media/s-wordcraft.mp4")
    time.sleep(3)
    s.x.fill_screen()
    time.sleep(1.5)
    ctl.run("file.options", author=promo["hero"], initials="".join(w[0] for w in promo["hero"].split()),
            dictionary=promo["hero"].split())
    ctl.run("styles.modify", style="Normal", chr={"font": "Nimbus Mono PS", "size": 14})
    ctl.run("view.zoom", value=140)
    s.x.warp(*tile("WordCraft"))
    s.x.focus()
    time.sleep(1.5)
    ui = ctl.call("ui.inspect")
    if ui.get("dialog") or ui.get("ui", {}).get("backstage"):
        raise SystemExit(f"WordCraft is not on a blank document: dialog={ui.get('dialog')} "
                         f"backstage={ui.get('ui', {}).get('backstage')}")

    s.start()
    s.mark("open")
    s.hold(1.2)
    s.click(600, 352, 0.9)                  # into the page
    s.hold(0.4)
    s.click(1152, 104, 0.8)                 # the Title style
    s.mark("title_style")
    s.hold(0.5)
    s.glide(1700, 600, 0.6)                 # into the margin, out of the way of the words
    s.mark("title")
    s.type(wc["title"], cps=11)
    s.hold(0.5)
    s.key("Return")
    s.hold(0.6)
    for para in wc["paragraphs"]:
        ids = para.split()
        for k, lid in enumerate(ids):
            s.mark(lid)
            text = promo["lines"][lid] + (" " if k < len(ids) - 1 else "")
            s.type(text, seconds=max(1.2, voice[lid]["seconds"] * 0.9))
            s.hold(0.3)
        s.key("Return")
        s.hold(0.35)
    s.mark("typed")
    s.hold(0.9)
    s.key("ctrl+s")
    docx = os.path.abspath(f"sess/home-wordcraft/Documents/Out on Parole/{wc['file']}.docx")
    ctl.run("file.saveAs", path=docx)
    s.mark("saved")
    s.hold(2.5)
    s.stop()
    typed = [b["text"] for b in ctl.call("document.inspect")["blocks"] if b.get("text")]
    print("typed:", typed)
    if typed[:1] != [wc["title"]]:
        raise SystemExit("the typed text did not land in the document")
    subprocess.run(["cp", docx, "media/"], check=True)
    print(json.dumps(s.marks))
    subprocess.run(["sh", "appsession.sh", "stop", DISPLAY.lstrip(":")])


if __name__ == "__main__":
    main()
