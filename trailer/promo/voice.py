"""Voice every line in promo.json with Kokoro (offline), then level it.

Run on legion: python3 voice.py promo.json OUTDIR
Narration lines (n, w, s) are levelled and lightly compressed. Trailer lines
(t) are pitched down three semitones and given a short room, for the
movie-trailer voice. Writes OUTDIR/<id>.wav (48 kHz mono) and OUTDIR/voice.json
with each line's text and length.
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys

NARRATION = ("highpass=f=70,lowpass=f=12000,acompressor=threshold=-22dB:ratio=3:attack=6:release=90:makeup=2,"
             "loudnorm=I=-17:TP=-2:LRA=6")
TRAILER = ("asetrate=24000*0.84,aresample=48000,atempo=1.1905,highpass=f=55,"
           "equalizer=f=120:t=q:w=1:g=3,acompressor=threshold=-24dB:ratio=4:attack=4:release=120:makeup=3,"
           "aecho=0.85:0.55:45|95:0.22|0.12,loudnorm=I=-16:TP=-1.5:LRA=5")


def tts_script() -> str:
    """Showrig's offline Kokoro runner, from the newest installed Showrig."""
    found = sorted(glob.glob(os.path.expanduser("~/.local/share/showrig/versions/*/venv/lib/python*/"
                                                "site-packages/showrig/assets/tts_kokoro.py")), key=os.path.getmtime)
    if not found:
        sys.exit("tts_kokoro.py not found; install Showrig on this worker")
    return found[-1]


def seconds(path: str) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def main() -> None:
    promo = json.load(open(sys.argv[1]))
    out = sys.argv[2]
    raw = os.path.join(out, "raw")
    os.makedirs(raw, exist_ok=True)
    v = promo["voice"]
    say = v.get("say", {})
    only = set(sys.argv[3:])

    def spoken(text: str) -> str:
        for word, sound in say.items():
            text = text.replace(word, sound)
        return text

    jobs: dict[float, list[dict]] = {}
    for lid, text in promo["lines"].items():
        if only and lid not in only:
            continue
        speed = v["trailer_speed"] if lid.startswith("t") else v["speed"]
        jobs.setdefault(speed, []).append({"text": spoken(text), "out": os.path.abspath(f"{raw}/{lid}.wav")})
    py = os.environ.get("SHOWRIG_TTS_PYTHON", os.path.expanduser("~/.local/share/showrig-deps/kokoro/bin/python"))
    for speed, items in jobs.items():
        job = os.path.join(raw, f"job-{speed}.json")
        json.dump({"voice": v["voice"], "speed": speed, "items": items}, open(job, "w"))
        subprocess.run([py, tts_script(), job], check=True)

    index_path = os.path.join(out, "voice.json")
    index = json.load(open(index_path)) if os.path.exists(index_path) else {}
    for lid, text in promo["lines"].items():
        if only and lid not in only:
            continue
        chain = TRAILER if lid.startswith("t") else NARRATION
        wav = os.path.join(out, f"{lid}.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{raw}/{lid}.wav", "-af",
                        f"adelay=40,{chain},apad=pad_dur=0.15", "-ar", "48000", "-ac", "1", wav], check=True)
        index[lid] = {"text": text, "seconds": round(seconds(wav), 3), "voice": v["voice"]}
        print(f"{lid} {index[lid]['seconds']:6.2f}s  {text}")
    json.dump(index, open(index_path, "w"), indent=1)


if __name__ == "__main__":
    main()
