"""Write the Showrig storyboard for Cash's over-the-top trailer (the film inside the promo).

python3 trailer_board.py promo.json OUT_FILM_DIR
Lines and their voice files come from promo.json and voice/; footage from the
promo's own takes (media/g-*.mp4) and the earlier trailer clips. No music: the
promo's score is mixed over the whole film afterwards, cut to these scenes.
"""
from __future__ import annotations

import json
import os
import sys

OWN = {"licence": "Own gameplay capture, all rights reserved",
       "credit": "Out on Parole gameplay. Map data © OpenStreetMap contributors (ODbL)"}


def shot(file: str, start: float, weight: float = 1.0) -> dict:
    return {"file": f"assets/{file}", "in": start, "weight": weight, "fit": "fill", "provenance": OWN}


def main() -> None:
    promo = json.load(open(sys.argv[1]))
    out = sys.argv[2]
    lines = promo["lines"]

    def say(*ids: str) -> dict:
        return {"lines": [lines[i] for i in ids], "voice": [f"assets/voice/{i}.wav" for i in ids]}

    scenes = [
        {"id": "farm", "kind": "segment", "title": "Farm country", "tagline": "", "duration": 6.5,
         "shots": [shot("c-golden.mp4", 5.0)], **say("t01")},
        {"id": "rule", "kind": "segment", "title": "One man. One rule.", "tagline": "", "duration": 4.5,
         "shots": [shot("g-dayone.mp4", 1.0)], **say("t02")},
        {"id": "trouble", "kind": "card", "title": "STAY OUT OF TROUBLE", "tagline": "", **say("t03")},
        {"id": "combine", "kind": "segment", "title": "Forty minutes later", "tagline": "Steal a tractor or a combine",
         "duration": 7, "shots": [shot("c-combine.mp4", 1.0)], **say("t04", "t05")},
        {"id": "ride", "kind": "segment", "title": "Saddle up", "tagline": "Ride a horse. Or a cow.",
         "shots": [shot("c-cow.mp4", 2.4)], **say("t06")},
        {"id": "tornado", "kind": "segment", "title": "Tornado weather", "tagline": "It flattens corn and throws cars",
         "duration": 7, "shots": [shot("c-tornado.mp4", 13.2)], **say("t07")},
        {"id": "anycity", "kind": "card", "title": "ANY CITY ON EARTH", "tagline": "", "duration": 2.2},
        {"id": "cities", "kind": "segment", "title": "Real streets from OpenStreetMap",
         "tagline": "Downloaded once, played offline",
         "shots": [shot("london.mp4", 0.4), shot("aerial-day.mp4", 0.6)], **say("t08")},
        {"id": "streets", "kind": "segment", "title": "Real street names",
         "tagline": "Corner signals, street signs and traffic that stops on red",
         "shots": [shot("drive-day.mp4", 2.5), shot("junction.mp4", 0.6)], **say("t09")},
        {"id": "sky", "kind": "segment", "title": "A real sky", "tagline": "Sun, Moon and stars for your city and date",
         "shots": [shot("timelapse.mp4", 0.4)], **say("t10")},
        {"id": "rain", "kind": "segment", "title": "Weather that matters", "tagline": "Less grip in the rain",
         "shots": [shot("rain-night.mp4", 2.0)], **say("t11")},
        {"id": "caught", "kind": "card", "title": "DON'T GET CAUGHT", "tagline": "", "duration": 2.2},
        {"id": "heat", "kind": "segment", "title": "Every crime raises the heat", "tagline": "", "duration": 7,
         "shots": [shot("chase.mp4", 3.6)], **say("t12")},
        {"id": "views", "kind": "segment", "title": "See it differently", "tagline": "Normal, pixel, ASCII and cyber views",
         "shots": [shot("views.mp4", 1.6, 1.6), shot("skyline-cyber.mp4", 0.3)], **say("t13")},
        {"id": "montage", "kind": "segment", "title": "Every city on Earth", "tagline": "", "duration": 6,
         "shots": [shot("c-combine.mp4", 8.0), shot("c-tornado.mp4", 19.5), shot("chase.mp4", 8.0),
                   shot("skyline-cyber.mp4", 4.0)], **say("t14")},
        {"id": "outro", "kind": "outro", "title": "Out on Parole", "tagline": "Stay out of trouble. Or don't.",
         "duration": 4.5, **say("t15")},
        {"id": "credits", "kind": "credits"},
    ]
    hero = promo["hero"]
    credits = [
        ["Out on Parole"],
        ["Starring", f"{hero} as himself"],
        ["Written and typed by", f"{hero}, in WordCraft"],
        ["Script and production", "Christopher Davis, with Claude"],
        ["Voice", "Kokoro-82M (am_michael), offline text to speech"],
        ["Score", "synthesised in NumPy, no samples"],
        ["Original game", "shaydex"],
        ["Real-city edition", "Christopher Davis, with Codex and Claude"],
        ["Engine and libraries"],
        ["raylib 6.2", "Ramon Santamaria and contributors"],
        ["GLFW and glad 2", "windows, input and OpenGL loading"],
        ["stb_vorbis, stb_image", "Sean Barrett"],
        ["FFmpeg", "radio streams, capture and the final mix"],
        ["Maps and data"],
        ["OpenStreetMap contributors", "streets and buildings (ODbL)"],
        ["Overpass API", "map downloads"],
        ["Open-Meteo and GeoNames", "city search"],
        ["Radio Browser", "local radio directory"],
        ["Paul Schlyter", "the Moon's orbit"],
        ["Vertex City", "real-city design reference"],
        ["Art and sound"],
        ["Quaternius", "characters, animations, guns"],
        ["Kenney", "cars and sound effects"],
        ["comrade1280", "passenger cars"],
        ["kazuma, Poly Pizza", "police helicopter"],
        ["OpenGameArt sound artists", "CC0 sound effects"],
        ["On the laptop"],
        ["WordCraft", "the story"],
        ["PhotoCraft", "the poster"],
        ["EffectCraft", "the titles"],
        ["FilmCraft", "the edit"],
        ["Tools"],
        ["Showrig", "storyboard and titles"],
        ["Blender", "car and character pipeline"],
        ["Python, NumPy, Tk", "asset tools, score and city picker"],
        ["", "No cows were harmed. One combine was borrowed."],
    ]
    board = {
        "showrig": 1,
        "title": "Out on Parole",
        "kind": "trailer",
        "format": {"width": 1920, "height": 1080, "fps": 30},
        "style": {"accent": "#ff9a3c", "background": "#07090d", "titles": "rise", "transitions": "cinematic",
                  "pushIn": 4, "showcase3d": False, "stage": "fullbleed", "quality": "final", "titleHold": 2.8},
        "timing": "content",
        "voice": {"source": "files"},
        "music": {"source": "none"},
        "captions": {"mode": "none"},
        "credits": {"enabled": True, "title": "Out on Parole", "secondsPerLine": 0.36, "lines": credits},
        "scenes": scenes,
    }
    os.makedirs(out, exist_ok=True)
    json.dump(board, open(os.path.join(out, "showrig.json"), "w"), indent=1, ensure_ascii=False)
    print(f"{len(scenes)} scenes, {sum(len(s.get('lines', [])) for s in scenes)} lines")


if __name__ == "__main__":
    main()
