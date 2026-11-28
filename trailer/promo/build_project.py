"""Build the FilmCraft project Cash opens on the laptop, from edl-draft.json, with the headless CLI.

python3 build_project.py WORK_DIR OUT.fcproj
Picture on V1 (with the takes' own sound on A1), voice lines on A2, and one range marker per part.
Titles, zooms and black are left out: in the app it is his rough cut.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

TICKS = 254016000000
CLI = "tools/filmcraft/usr/bin/filmcraft-cli"


def cli(project: str, *args: str, save: bool = True) -> dict:
    cmd = [CLI, "--project", project, *(["--save"] if save else []), "--compact", *args]
    out = subprocess.run(cmd, capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(f"{' '.join(args)[:200]}: {out.stderr.strip() or out.stdout.strip()}")
    text = out.stdout.strip()
    return json.loads(text) if text.startswith(("{", "[")) else {"text": text}


def main() -> None:
    work, project = sys.argv[1], os.path.abspath(sys.argv[2])
    edl = json.load(open(os.path.join(work, "edl-draft.json")))
    for p in (project, os.path.join(os.path.dirname(project), "." + os.path.basename(project) + ".lock")):
        if os.path.exists(p):
            os.remove(p)
    name = os.path.splitext(os.path.basename(project))[0]
    subprocess.run([CLI, "--save-as", project, "--compact", "exec", "file.newProject", f"name={name}"],
                   check=True, capture_output=True)

    video = [v for v in edl["video"] if v["src"] != "black"]
    voice = [a for a in edl["audio"] if a["kind"] == "voice"]
    sources = list(dict.fromkeys([os.path.abspath(v["src"]) for v in video] +
                                 [os.path.abspath(a["src"]) for a in voice]))
    items = dict(zip(sources, cli(project, "import", *sources)["items"]))

    cli(project, "exec", "file.newSequence", json.dumps({"name": "Out on Parole promo", "fps": edl["fps"],
                                                          "video": 2, "audio": 3}))
    for i, v in enumerate(video):
        session = os.path.basename(v["src"]).startswith("s-")
        cli(project, "exec", "timeline.place", json.dumps({
            "item": items[os.path.abspath(v["src"])], "track": "V1", "audioTrack": "A1", "seconds": v["t"],
            "sourceIn": {"seconds": v["in"]}, "duration": {"seconds": v["dur"]}, "audio": not session,
            "matchSequence": i == 0}))
    for a in voice:
        cli(project, "exec", "timeline.place", json.dumps({
            "item": items[os.path.abspath(a["src"])], "track": "A2", "seconds": a["t"], "video": False}))
    for m in edl["markers"]:
        cli(project, "exec", "markers.addRange", json.dumps({
            "time": round(m["t"] * TICKS), "duration": round(m["dur"] * TICKS), "name": m["name"], "color": m["color"]}))
    seq = cli(project, "inspect", "sequence", save=False)
    print(f"{project}: {len(video)} shots, {len(voice)} voice lines, {len(edl['markers'])} markers; "
          f"{json.dumps(seq)[:300]}")


if __name__ == "__main__":
    main()
