"""The promo's cut, as an edit decision list, from the takes' marks and the voice lengths.

python3 edit.py WORK_DIR [--draft]   ->  WORK_DIR/edl.json (or edl-draft.json)
Video segments play a source from `in` for `dur` seconds, with optional effects
(zoom, flash, grade, title). Audio lists every voice line, every ambience piece
and every key or mouse click at its film time; score cues follow the cut.
The draft is the version inside the FilmCraft project that Cash opens: it has
the first Tonight take and no app sessions yet (they are what he is recording).
"""
from __future__ import annotations

import json
import os
import sys

FPS = 30
PROGRAM_MONITOR = (1035.5, 312.0, 680.0)     # FilmCraft's Program picture: centre x, y and width (session px)


class Cut:
    def __init__(self, work: str):
        self.work, self.t = work, 0.0
        self.video: list[dict] = []
        self.audio: list[dict] = []
        self.clicks: list[dict] = []
        self.markers: list[dict] = []
        self.voice = json.load(open(os.path.join(work, "voice", "voice.json")))

    def media(self, name: str) -> str:
        return os.path.join(self.work, "media", name)

    def seg(self, src: str, a: float, b: float, label: str, amb: tuple[str, float] | None = None,
            session: tuple[str, float] | None = None, **fx) -> float:
        """Play src from a to b. amb: (game take, its time at a) for the ambience under it.
        session: (session name, its time at a) so the key and mouse clicks follow the picture."""
        dur = round(b - a, 3)
        start = self.t
        self.video.append({"src": src, "in": round(a, 3), "dur": dur, "t": round(start, 3), "label": label, **fx})
        if amb:
            self.audio.append({"src": self.media(f"{amb[0]}.mp4"), "in": round(amb[1], 3), "dur": dur,
                               "t": round(start, 3), "gain": fx.get("amb_gain", -4.0), "kind": "ambience"})
        if session:
            name, s0 = session
            ev = json.load(open(self.media(f"{name}.events.json")))["events"]
            for e in ev:
                if s0 <= e["t"] < s0 + dur and e["kind"] in ("type", "key", "click", "press", "release"):
                    self.clicks.append({"t": round(start + e["t"] - s0, 3), "kind": e["kind"],
                                        "near": src.startswith(self.media("s-"))})
        self.t = round(start + dur, 3)
        return start

    def black(self, dur: float, label: str = "black", **fx) -> float:
        start = self.t
        self.video.append({"src": "black", "in": 0, "dur": dur, "t": round(start, 3), "label": label, **fx})
        self.t = round(start + dur, 3)
        return start

    def say(self, lid: str, at: float, gain: float = 0.0) -> float:
        self.audio.append({"src": os.path.join(self.work, "voice", f"{lid}.wav"), "in": 0,
                           "dur": self.voice[lid]["seconds"], "t": round(at, 3), "gain": gain, "kind": "voice",
                           "line": lid, "text": self.voice[lid]["text"]})
        return at + self.voice[lid]["seconds"]

    def mark(self, name: str, start: float, end: float, color: str) -> None:
        self.markers.append({"name": name, "t": round(start, 3), "dur": round(end - start, 3), "color": color})


def marks(work: str, name: str) -> dict:
    return json.load(open(os.path.join(work, "media", f"{name}.events.json")))["marks"]


def trailer_plan(work: str) -> tuple[str, dict]:
    film = os.path.join(work, "trailer-film")
    out = os.path.join(film, "out")
    mp4 = sorted(f for f in os.listdir(out) if f.endswith(".mp4") and not f.startswith("."))[0]
    return os.path.join(out, mp4), json.load(open(os.path.join(film, "work", "plan.json")))


def main() -> None:
    work, draft = sys.argv[1], "--draft" in sys.argv
    c = Cut(work)
    m = c.media
    wm = marks(work, "s-wordcraft")
    tr_mp4, plan = trailer_plan(work)
    G1 = m("g-dayone.mp4")
    G1_FEED = 25.6 - wm["open"]                 # game time = session time + G1_FEED
    G2 = m("g-tonight-pass1.mp4" if draft else "g-tonight.mp4")
    g2 = "g-tonight-pass1" if draft else "g-tonight"
    score: list[dict] = []

    # ---- 1. Tonight -------------------------------------------------------------------------
    t0 = c.black(1.2, title={"text": "TONIGHT", "at": 0.15, "dur": 1.0}, fade_out=0.3)
    c.audio.append({"src": G2, "in": 0.0, "dur": 1.2, "t": 0, "gain": -6, "kind": "ambience", "fade_in": 1.0})
    b = c.seg(G2, 0.6, 10.0, "Tonight · the path", amb=(g2, 0.6), fade_in=0.6)
    c.say("n01", b + 0.8)
    c.say("n02", b + 4.3)
    door = c.seg(G2, 10.0, 12.6, "Tonight · the door", amb=(g2, 10.0))
    end = c.say("n03", door + 0.2)
    score += [{"type": "pad", "t": 0.5, "dur": 13.5, "chord": [38, 45, 53], "gain": -24, "attack": 4},
              {"type": "hit", "t": end - 0.15, "gain": -14}]
    inside = c.seg(G2, 12.6, 19.5, "Tonight · inside", amb=(g2, 12.6))
    c.say("n04", inside + 0.8)
    c.seg(G2, 19.5, 21.6, "Tonight · sits down", amb=(g2, 19.5))
    if draft:
        c.seg(G2, 21.6, 25.0, "Tonight · the laptop", amb=(g2, 21.6))
        tonight_end = c.t
    else:
        tm = json.load(open(m("tonight.timing.json")))
        pm, em, fm = marks(work, "s-photocraft"), marks(work, "s-effectcraft"), marks(work, "s-filmcraft")
        p_feed, e_feed, f_feed = (tm["photo_open"] - pm["open"], tm["effect_open"] - em["open"],
                                  tm["film_open"] - fm["open"])
        c.seg(G2, 21.6, tm["photo_open"] + 0.25, "Tonight · the laptop", amb=(g2, 21.6),
              session=("s-photocraft", 21.6 - p_feed), zoom_out={"to": 1.18, "dur": 0.35})
        s = c.seg(m("s-photocraft.mp4"), pm["open"] + 0.3, pm["adjust"] - 0.3, "PhotoCraft · the poster",
                  amb=(g2, pm["open"] + 0.3 + p_feed), session=("s-photocraft", pm["open"] + 0.3),
                  zoom_in={"from": 1.15, "dur": 0.45}, screen=True)
        c.say("n05", s + 1.4)
        c.seg(G2, tm["effect_open"] - 1.4, tm["effect_open"] + 0.25, "Tonight · EffectCraft", amb=(g2, tm["effect_open"] - 1.4),
              zoom_out={"to": 1.18, "dur": 0.35})
        s = c.seg(m("s-effectcraft.mp4"), em["open"] + 0.3, em["landed"] + 0.7, "EffectCraft · the title",
                  amb=(g2, em["open"] + 0.3 + e_feed), session=("s-effectcraft", em["open"] + 0.3),
                  zoom_in={"from": 1.15, "dur": 0.45}, screen=True)
        j = c.seg(G2, tm["film_open"] - 1.4, tm["film_open"] + 0.25, "Tonight · FilmCraft", amb=(g2, tm["film_open"] - 1.4),
                  zoom_out={"to": 1.18, "dur": 0.35})
        c.say("n06", j - 0.6)
        k = c.seg(m("s-filmcraft.mp4"), fm["open"] + 0.2, fm["landed"] + 1.7, "FilmCraft · the promo project",
                  amb=(g2, fm["open"] + 0.2 + f_feed), session=("s-filmcraft", fm["open"] + 0.2),
                  zoom_in={"from": 1.15, "dur": 0.45}, screen=True,
                  push={"to": 1920 / PROGRAM_MONITOR[2] * 1.02, "cx": PROGRAM_MONITOR[0], "cy": PROGRAM_MONITOR[1],
                        "dur": 1.5}, flash_out=0.25)
        n07 = c.say("n07", k + 0.4)
        n08 = c.say("n08", max(k + fm["scrub"] - fm["open"] - 0.4, n07 + 0.25))
        score += [{"type": "tick", "t": k + fm["scrub"] - fm["open"], "dur": 4.2, "bpm": 160, "gain": -22},
                  {"type": "whoosh", "t": c.t - 0.6, "dur": 1.0, "gain": -9},
                  {"type": "riser", "t": c.t, "dur": 2.5, "gain": -16}]
        tonight_end = c.t
    c.mark("Tonight", 0, tonight_end, "blue")

    # ---- 2. Day one ---------------------------------------------------------------------------
    warm = {"grade": "memory"}
    d0 = c.t
    l = c.seg(G1, 2.5, 8.2, "Day one · arrival", amb=(  "g-dayone", 2.5), title={"text": "DAY ONE", "at": 0.5, "dur": 2.4},
              **warm)
    c.say("n09", l + 0.3)
    score += [{"type": "pad", "t": l, "dur": 58, "chord": [50, 53, 57, 60], "gain": -25, "attack": 3, "release": 6},
              {"type": "pluck", "t": l + 0.4, "notes": [62, 65, 69, 67, 65, 64, 62, None, 60, 62, 65, 64, 62, None,
                                                         None, None], "bpm": 84, "gain": -20}]
    c.seg(G1, 9.6, 14.6, "Day one · the path", amb=("g-dayone", 9.6), **warm)
    n = c.seg(G1, 16.0, 21.8, "Day one · inside", amb=("g-dayone", 16.0), **warm)
    o = c.seg(G1, 21.9, 24.0, "Day one · sits down", amb=("g-dayone", 21.9), **warm)
    c.say("n10", o - 0.9)
    c.seg(G1, 24.0, 25.85, "Day one · the laptop", amb=("g-dayone", 24.0), session=("s-wordcraft", 24.0 - G1_FEED),
          zoom_out={"to": 1.18, "dur": 0.35}, **warm)
    SW = m("s-wordcraft.mp4")

    def sw(a: float, b: float, label: str, **fx) -> float:
        return c.seg(SW, a, b, label, amb=("g-dayone", a + G1_FEED), session=("s-wordcraft", a), screen=True,
                     **warm, **fx)

    def g1(a_session: float, b_session: float, label: str) -> float:
        return c.seg(G1, a_session + G1_FEED, b_session + G1_FEED, label, amb=("g-dayone", a_session + G1_FEED),
                     session=("s-wordcraft", a_session), **warm)

    sw(3.3, wm["w01"] - 0.1, "WordCraft · the title", zoom_in={"from": 1.15, "dur": 0.45})
    sw(wm["w01"] - 0.1, wm["w03"] - 0.55, "WordCraft · my name")
    g1(wm["w03"] - 0.55, wm["w04"] - 0.1, "Day one · typing")
    sw(wm["w04"] - 0.1, wm["w05"] - 0.05, "WordCraft · corn, cows")
    g1(wm["w05"] - 0.05, wm["w05"] + 2.1, "Day one · over his shoulder")
    sw(wm["w05"] + 2.1, wm["saved"] + 1.0, "WordCraft · saved")
    for lid in ("w01", "w02", "w03", "w04", "w05", "w06", "w07"):
        # each line plays as he starts typing it: its time on the session, moved onto the film
        seg = next(v for v in c.video if v["src"] in (SW, G1) and v.get("session_at") is None
                   and _covers(v, wm[lid], G1_FEED, SW, G1))
        c.say(lid, seg["t"] + _session_offset(seg, wm[lid], G1_FEED, SW, G1) + 0.15)
    dayone_end = c.t
    c.mark("Day one", d0, dayone_end, "yellow")

    # ---- 3. Render ---------------------------------------------------------------------------
    if draft:
        render_start = c.t
    else:
        r = c.seg(m("s-filmcraft.mp4"), fm["back"] - 2.6, fm["export_click"] + 0.7, "FilmCraft · Export",
                  amb=(g2, fm["back"] - 2.6 + f_feed), session=("s-filmcraft", fm["back"] - 2.6), screen=True,
                  flash_in=0.2)
        c.say("n11", r + 0.4)
        n12 = c.say("n12", r + 5.0)
        ex = tm["export"]
        span = max(5.0, n12 + 0.3 + c.voice["n13"]["seconds"] + 0.3 - c.t)   # "Roll it." lands before the cut
        s = c.seg(G2, ex - 1.1, ex - 1.1 + span, "Tonight · Export", amb=(g2, ex - 1.1), session=("s-filmcraft", ex - 1.1 - f_feed),
                  zoom_out={"to": 2.4, "dur": 0.7}, flash_out=0.3)
        c.say("n13", max(n12 + 0.3, c.t - 0.3 - c.voice["n13"]["seconds"]))
        score += [{"type": "riser", "t": c.t, "dur": 5.0, "gain": -11}]
        render_start = r
        c.mark("Render", r, c.t, "red")

    # ---- 4. The trailer ----------------------------------------------------------------------
    tr0 = c.seg(tr_mp4, 0, plan["duration"], "Trailer · Out on Parole", trailer=True)
    c.audio.append({"src": tr_mp4, "in": 0, "dur": plan["duration"], "t": tr0, "gain": 0.0, "kind": "trailer"})
    starts = {}
    for v in plan["video"]:
        starts.setdefault(v["scene"], v["start"])
    T = lambda scene: tr0 + starts[scene]                       # noqa: E731
    score += [{"type": "braam", "t": tr0, "gain": -4}, {"type": "hit", "t": tr0, "gain": -4},
              {"type": "pad", "t": tr0, "dur": starts["trouble"], "chord": [38, 45, 50, 53], "gain": -20, "attack": 1},
              {"type": "riser", "t": T("trouble"), "dur": 3.0, "gain": -12},
              {"type": "braam", "t": T("trouble"), "gain": -3}, {"type": "hit", "t": T("trouble"), "gain": -3},
              {"type": "ostinato", "t": T("combine"), "dur": starts["anycity"] - starts["combine"],
               "notes": [38, 38, 41, 36], "bpm": 120, "gain": -15},
              {"type": "drums", "t": T("ride"), "dur": starts["anycity"] - starts["ride"], "bpm": 120,
               "pattern": "K.......S.......", "gain": -13},
              {"type": "braam", "t": T("tornado"), "gain": -6, "root": 36},
              {"type": "riser", "t": T("anycity"), "dur": 2.5, "gain": -12},
              {"type": "braam", "t": T("anycity"), "gain": -3}, {"type": "hit", "t": T("anycity"), "gain": -3},
              {"type": "ostinato", "t": T("cities"), "dur": starts["sky"] - starts["cities"], "notes": [43, 43, 46, 41],
               "bpm": 124, "gain": -14},
              {"type": "drums", "t": T("cities"), "dur": starts["sky"] - starts["cities"], "bpm": 124,
               "pattern": "K...S..KK.S...S.", "gain": -12},
              {"type": "pad", "t": T("sky"), "dur": starts["caught"] - starts["sky"], "chord": [46, 50, 53, 57],
               "gain": -19, "attack": 1.5, "release": 1.5},
              {"type": "riser", "t": T("caught"), "dur": 3.5, "gain": -11},
              {"type": "braam", "t": T("caught"), "gain": -3}, {"type": "hit", "t": T("caught"), "gain": -3},
              {"type": "ostinato", "t": T("heat"), "dur": starts["montage"] - starts["heat"], "notes": [38, 38, 41, 43],
               "bpm": 132, "gain": -13, "cutoff": 2200},
              {"type": "drums", "t": T("heat"), "dur": starts["outro"] - starts["heat"], "bpm": 132,
               "pattern": "K.K.S..KK.S.K.S.", "gain": -11},
              *[{"type": "braam", "t": tr0 + v["start"], "gain": -6, "root": 38 + 2 * i, "dur": 1.6}
                for i, v in enumerate(x for x in plan["video"] if x["scene"] == "montage")],
              {"type": "riser", "t": T("outro"), "dur": 6.0, "gain": -9},
              {"type": "braam", "t": T("outro"), "gain": -1, "dur": 5.0}, {"type": "hit", "t": T("outro"), "gain": -1},
              {"type": "pad", "t": T("credits"), "dur": plan["duration"] - starts["credits"] + 1, "chord": [50, 53, 57, 62],
               "gain": -20, "attack": 2, "release": 3},
              {"type": "pluck", "t": T("credits") + 1.5, "notes": [62, 65, 69, 67, 65, 64, 62, None, 60, 62, 65, 64, 62],
               "bpm": 84, "gain": -21}]
    for v in plan["video"]:
        if v["scene"] in ("combine", "ride", "tornado", "cities", "streets", "rain", "heat", "views") and v["start"] > 0:
            score.append({"type": "whoosh", "t": tr0 + v["start"] - 0.35, "dur": 0.7, "gain": -16})
    c.mark("Trailer", tr0, c.t, "orange")

    # ---- 5. The sting --------------------------------------------------------------------------
    if not draft:
        st = tm["sting"]
        t5 = c.seg(G2, st - 0.2, st + 4.4, "Tonight · render's done", amb=(g2, st - 0.2), fade_in=0.4,
                   session=("s-filmcraft", st - 0.2 - (tm["feeds"]["filmcraft_sting"][0] - tm["feeds"]["filmcraft_sting"][1])))
        c.say("s01", t5 + 0.5)
        c.seg(G2, st + 4.6, st + 12.6, "Tonight · out the door", amb=(g2, st + 4.6), fade_out=0.8)
        c.black(3.2, "end card", title={"text": "OUT ON PAROLE", "sub": "Stay out of trouble.", "at": 0.3, "dur": 2.7})
        score += [{"type": "hit", "t": c.t - 3.0, "gain": -8}]
        c.mark("Sting", t5, c.t, "green")

    edl = {"fps": FPS, "size": [1920, 1080], "seconds": round(c.t, 3), "draft": draft, "video": c.video,
           "audio": c.audio, "clicks": c.clicks, "markers": c.markers, "score": score,
           "scrub_to": round(l + 1.0, 3) if True else None, "trailer_start": round(tr0, 3)}
    out = os.path.join(work, "edl-draft.json" if draft else "edl.json")
    json.dump(edl, open(out, "w"), indent=1)
    print(f"{out}: {c.t:.1f} s, {len(c.video)} shots, {len(c.audio)} sounds, {len(c.clicks)} clicks; "
          f"day one arrival at {l:.2f}, trailer at {tr0:.2f}")


def _session_time(seg: dict, feed: float, sw: str, g1: str) -> float:
    return seg["in"] if seg["src"] == sw else seg["in"] - feed


def _covers(seg: dict, s: float, feed: float, sw: str, g1: str) -> bool:
    a = _session_time(seg, feed, sw, g1)
    return seg["src"] in (sw, g1) and a <= s < a + seg["dur"] and seg["label"].split(" · ")[0] in ("WordCraft", "Day one")


def _session_offset(seg: dict, s: float, feed: float, sw: str, g1: str) -> float:
    return s - _session_time(seg, feed, sw, g1)


if __name__ == "__main__":
    main()
