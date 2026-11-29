#!/usr/bin/env python3
"""Turn a private home description into the line file the game builds the house from.

Nothing about anyone's house lives in the repository. The description, its style and the
credentials all sit in the player's config folder (OOP_CONFIG, else ~/.config/outonparole):

    home.json      rooms, doors, windows, yard and devices (examples/home.example.json)
    style.json     wall colours and floors; home.json may instead name another file or an
                   https URL (for example a Google Apps Script web app that returns JSON)
    secrets.json   Home Assistant and Jellyfin URLs and keys, mode 600 (tools/home_setup.py)

Plan coordinates: x runs east, y runs south (north is up on paper), in feet unless
"units" is "m". The game puts the front of the house (largest y) toward the street.

    python3 tools/home_config.py            check the config and print a summary
    python3 tools/home_config.py --out F    write the compiled house for --home F
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import ssl
import sys
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

FT = 0.3048
WALL_H = 2.6          # ceiling height, m
FLOOR_Y = 0.12        # floor slab top; the ground is at 0.10
EXT_T = 0.20          # exterior wall thickness
INT_T = 0.12          # interior wall thickness
DOOR_H = 2.05
SILL, HEAD = 0.85, 2.10
MAX_LOT_W, MAX_LOT_D = 24.0, 60.0   # the space next to the starting road, m

FLOORS = {"wood", "tile", "carpet", "concrete", "vinyl", "plain"}
SIDES = {"N": 0, "S": 1, "W": 2, "E": 3}           # outward side of a wall face in the game: -z, +z, -x, +x
KINDS = {"light", "lamp", "fan", "fishtank", "tv", "blinds", "string_lights", "xmas", "door"}


class ConfigError(ValueError):
    pass


def config_dir() -> Path:
    return Path(os.environ.get("OOP_CONFIG") or Path.home() / ".config" / "outonparole")


def hexrgb(value, fallback: str) -> str:
    """A colour: #hex, or words such as "navy", "light gray" or "teak" (COLOR_NAMES)."""
    v = str(value or fallback).strip().lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    try:
        int(v, 16)
        if len(v) == 6:
            return v.lower()
    except ValueError:
        pass
    words = str(value or fallback).strip().lower().replace("-", " ").split()
    base = next((COLOR_NAMES[w] for w in words if w in COLOR_NAMES), None)
    if base is None:
        raise ConfigError(f"not a colour: {value!r} (use #hex or a word like navy, light gray or teak)")
    k = 1.35 if "light" in words or "pale" in words else 0.7 if "dark" in words else 1.0
    return "".join(f"{min(255, int(int(base[i:i + 2], 16) * k)):02x}" for i in (0, 2, 4))


def clean(text) -> str:
    """Names go on one line of the compiled file: no tabs or newlines, ASCII, bounded."""
    s = "".join(c if 32 <= ord(c) < 127 and c != "\t" else " " for c in str(text or ""))
    return " ".join(s.split())[:40] or "-"


# ---------------------------------------------------------------- style


def fetch_style(ref: str, base: Path, cache: Path | None) -> dict:
    """A style is a JSON file next to home.json, an absolute path, or an http(s) URL."""
    if ref.startswith(("http://", "https://")):
        cached = cache / "style-cache.json" if cache else None
        try:
            req = urllib.request.Request(ref, headers={"User-Agent": "OutOnParole-home/1"})
            with urllib.request.urlopen(req, timeout=8, context=ssl.create_default_context()) as r:
                data = json.loads(r.read(1 << 20).decode("utf-8"))
            if cached:
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_text(json.dumps(data))
            return data
        except (OSError, ValueError) as error:
            if cached and cached.is_file():
                print(f"home: style URL unavailable ({error}); using the last copy", file=sys.stderr)
                return json.loads(cached.read_text())
            print(f"home: style URL unavailable ({error}); using defaults", file=sys.stderr)
            return {}
    path = Path(ref).expanduser()
    if not path.is_absolute():
        path = base / path
    if not path.is_file():
        raise ConfigError(f"the style file {path} named in home.json is missing")
    return json.loads(path.read_text())


# ---------------------------------------------------------------- pets


PET_KINDS = ("dog", "cat")
MAX_PETS = 6
COLOR_NAMES = {
    "black": "161616", "white": "f2f1ec", "brown": "6b4428", "chocolate": "4a2c1c", "tan": "c49a6c", "cream": "e8dcc0",
    "golden": "d9a441", "gold": "d9a441", "yellow": "e0c060", "red": "9a4a2a", "orange": "e08a3a", "ginger": "d07a30",
    "gray": "8a8a8a", "grey": "8a8a8a", "silver": "b8bcc0", "blue": "7a8494", "brindle": "5a4028", "fawn": "c8a070",
    "sable": "6a4a2a", "buff": "e0c090", "liver": "5a3020", "merle": "8a8c94", "calico": "c89060", "tabby": "8a6a4a",
    "navy": "2c3e66", "teal": "2f7a7a", "sage": "9aab89", "olive": "6b7040", "green": "4f7a3a", "forest": "2f4f2f",
    "beige": "d8c8a8", "ivory": "f2eedc", "charcoal": "3a3c40", "slate": "5a6670", "sky": "9cc4e4", "turquoise": "40b0b0",
    "purple": "6a4a8a", "lavender": "b8a8d8", "pink": "e0a0b0", "maroon": "6a2028", "rust": "a0502a", "sand": "d8c49a",
    "terracotta": "c06a48", "mint": "a8d8b8", "peach": "f0c0a0", "taupe": "8a7a6a", "khaki": "c0b080", "teak": "a0703a",
    "walnut": "5a3a22", "oak": "b08a5a", "cherry": "7a3a2a", "pine": "d8b880",
}


def pet_color(value, fallback: str) -> str:
    """A hex colour, or words a person would put in a sheet: "black", "light brown", "orange tabby"."""
    text = str(value or "").strip().lower()
    if not text:
        return fallback
    try:
        return hexrgb(text, fallback)
    except ConfigError:
        raise ConfigError(f"colour {value!r}: use a colour word like black, brown or orange, or a hex code like #6b4428") from None


def fetch_text(ref: str, base: Path, cache: Path | None, cache_name: str, what: str) -> str | None:
    """A file next to home.json, an absolute path, or an http(s) URL (the last good copy is kept for offline)."""
    if ref.startswith(("http://", "https://")):
        cached = cache / cache_name if cache else None
        try:
            req = urllib.request.Request(ref, headers={"User-Agent": "OutOnParole-home/1"})
            with urllib.request.urlopen(req, timeout=8, context=ssl.create_default_context()) as r:
                text = r.read(1 << 20).decode("utf-8-sig")
            if text.lstrip().lower().startswith(("<!doctype", "<html")):
                raise ValueError("the address gave a web page, not data. Publish the sheet as CSV, or deploy the script as a web app")
            if cached:
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_text(text)
            return text
        except (OSError, ValueError) as error:
            if cached and cached.is_file():
                print(f"home: {what} URL unavailable ({error}); using the last copy", file=sys.stderr)
                return cached.read_text()
            print(f"home: {what} URL unavailable ({error})", file=sys.stderr)
            return None
    path = Path(ref).expanduser()
    if not path.is_absolute():
        path = base / path
    if not path.is_file():
        raise ConfigError(f"the {what} file {path} named in home.json is missing")
    return path.read_text(encoding="utf-8-sig")


ALIASES = {"type": "kind", "animal": "kind", "species": "kind", "colour": "color", "coat": "color",
           "markings": "patch", "chest": "patch", "weight": "weight_lb", "pounds": "weight_lb", "lbs": "weight_lb",
           "setting": "key", "name_of_setting": "key", "wall": "wall_color", "wall_colour": "wall_color",
           "floor_colour": "floor_color", "home_assistant": "entity", "entity_id": "entity", "device": "name", "switch": "name"}


def tidy_rows(rows) -> list[dict]:
    """Rows from a sheet or JSON: header names lower-cased, a few aliases, blank rows dropped."""
    out = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        clean_row = {}
        for k, v in row.items():
            if k is None:
                continue
            key = str(k).strip().lower().replace(" ", "_")
            clean_row[ALIASES.get(key, key)] = v.strip() if isinstance(v, str) else v
        if any(str(v or "").strip() for v in clean_row.values()):
            out.append(clean_row)
    return out


def parse_rows(text: str, section: str = "pets") -> list[dict]:
    text = text.strip()
    if text.startswith(("[", "{")):
        data = json.loads(text)
        return tidy_rows(data.get(section, []) if isinstance(data, dict) else data)
    return tidy_rows(csv.DictReader(io.StringIO(text)))


def parse_pets(text: str) -> list[dict]:
    """JSON (a list, or {"pets": [...]}) or CSV with a header row: name, kind, color, patch, weight_lb."""
    return parse_rows(text, "pets")


# ---------------------------------------------------------------- the control sheet

DEFAULT_CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "outonparole"
TABS = {"settings": ("key", "value"), "rooms": ("room",), "windows": ("room", "side"), "pets": ("name",),
        "devices": ("name", "entity")}
SECRET_WORDS = ("token", "api_key", "apikey", "password", "secret", "key_file")


def sheet_id(url: str) -> str | None:
    """The id in a Google Sheets address, unless it is a published-to-web (/d/e/) one."""
    marker = "docs.google.com/spreadsheets/d/"
    if marker not in url or "/d/e/" in url:
        return None
    return url.split(marker, 1)[1].split("/")[0].split("?")[0] or None


def fetch_control(src, base: Path, cache: Path | None, prefer_cache: bool = False) -> tuple[dict | None, list[str]]:
    """The house's control plane: settings, rooms, pets and devices tables, from a sheet, a script, a folder or inline."""
    notes: list[str] = []
    if not src:
        return None, notes
    if isinstance(src, dict):
        return {k: tidy_rows(v) if isinstance(v, list) else v for k, v in src.items()}, notes
    src = str(src).strip()
    # one cached copy per source, so two configs (or two people on one computer) never share settings
    cached = (cache or DEFAULT_CACHE) / f"control-{hashlib.sha256(src.encode()).hexdigest()[:16]}.json"
    if prefer_cache and cached.is_file():
        return json.loads(cached.read_text()), notes
    if src.startswith(("http://", "https://")):
        try:
            sid = sheet_id(src)
            if "/d/e/" in src:
                raise ConfigError("a published-to-web link shows only one tab. Share the sheet as \"anyone with the link can view\" "
                                  "and use its normal address, or use the Apps Script (examples/control.gs)")
            data: dict = {}
            if sid:
                for tab, need in TABS.items():
                    # headers=1: otherwise Google guesses, and folds rows of mixed text and numbers into the header
                    url = f"https://docs.google.com/spreadsheets/d/{sid}/gviz/tq?tqx=out:csv&headers=1&sheet={tab.capitalize()}"
                    text = fetch_url(url)
                    rows = parse_rows(text)
                    # a missing tab comes back as the first tab: only take it when its header fits
                    if rows and all(col in rows[0] for col in need):
                        data[tab] = rows
            else:
                raw = json.loads(fetch_url(src))
                data = {k: tidy_rows(v) if isinstance(v, list) else v for k, v in raw.items()} if isinstance(raw, dict) else {}
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps(data))
            return data, notes
        except (OSError, ValueError) as error:
            if cached.is_file():
                notes.append(f"the control sheet is unavailable ({error}); using the last copy")
                return json.loads(cached.read_text()), notes
            notes.append(f"the control sheet is unavailable ({error}); using home.json alone")
            return None, notes
    path = Path(src).expanduser()
    if not path.is_absolute():
        path = base / path
    if path.is_dir():
        data = {tab: parse_rows((path / f"{tab}.csv").read_text(encoding="utf-8-sig"))
                for tab in TABS if (path / f"{tab}.csv").is_file()}
    elif path.is_file():
        raw = json.loads(path.read_text())
        data = {k: tidy_rows(v) if isinstance(v, list) else v for k, v in raw.items()}
    else:
        raise ConfigError(f"the control source {path} named in home.json is missing")
    return data, notes


def fetch_url(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "OutOnParole-home/1"})
    with urllib.request.urlopen(req, timeout=8, context=ssl.create_default_context()) as r:
        text = r.read(1 << 20).decode("utf-8-sig")
    if text.lstrip().lower().startswith(("<!doctype", "<html")):
        raise ValueError("the address gave a web page, not data (is the sheet shared, or the script deployed for anyone?)")
    return text


def as_bool(v) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "on", "y")


SETTINGS = {
    # sheet key: (where, field, kind)
    "name": ("home", "name", "text"), "sync_on_start": ("home", "sync_on_start", "bool"), "fish": ("home", "fish", "int"),
    "exterior": ("style", "exterior", "color"), "trim": ("style", "trim", "color"), "roof": ("style", "roof", "color"),
    "ceiling": ("style", "ceiling", "color"), "siding": ("style", "siding", "text"), "roof_pitch": ("style", "roof_pitch", "float"),
    "lawn": ("yard", "lawn", "color"), "fence_color": ("fence", "color", "color"), "fence_height": ("fence", "height", "float"),
    "tv_size": ("tv", "size", "float"),
    "jellyfin_mirror_device": ("jellyfin", "mirror_device", "text"),
    "jellyfin_play_on_real_tv": ("jellyfin", "play_on_real_tv", "bool"), "jellyfin_types": ("jellyfin", "types", "text"),
}


def apply_control(home: dict, style: dict, control: dict, notes: list[str]) -> None:
    """The control sheet wins over home.json and style.json for everything it sets."""
    settings = control.get("settings") or []
    if isinstance(settings, dict):
        settings = [{"key": k, "value": v} for k, v in settings.items()]
    for row in settings:
        key = str(row.get("key") or "").strip().lower().replace(" ", "_")
        val = row.get("value")
        if not key or val is None or str(val).strip() == "":
            continue
        if any(w in key for w in SECRET_WORDS):
            notes.append(f"setting {key!r} was ignored: keys and passwords belong in secrets.json, never in a sheet")
            continue
        if key not in SETTINGS:
            notes.append(f"setting {key!r} is not one the game knows; see docs/smart-home.md")
            continue
        where, field_name, kind = SETTINGS[key]
        try:
            value = {"bool": as_bool, "int": lambda v: int(float(v)), "float": float, "text": lambda v: str(v).strip(),
                     "color": lambda v: pet_color(v, "")}[kind](val)
        except (ValueError, ConfigError) as error:
            notes.append(f"setting {key!r}: {error}")
            continue
        if where == "home":
            home[field_name] = value
        elif where == "style":
            style[field_name] = value
        elif where == "yard":
            home.setdefault("yard", {})[field_name] = value
        elif where == "fence":
            home.setdefault("yard", {}).setdefault("fence", {})[field_name] = value
        elif where == "jellyfin":
            home.setdefault("jellyfin", {})[field_name] = value
        elif where == "tv":
            for d in home.get("devices") or []:
                if d.get("kind") == "tv":
                    d[field_name] = value
    for row in control.get("rooms") or []:
        name = str(row.get("room") or "").strip()
        if not name:
            continue
        if not any(str(r.get("name", "")).lower() == name.lower() for r in home.get("rooms") or []):
            notes.append(f"the sheet has a room {name!r} that home.json does not")
            continue
        for col, table in (("wall_color", "walls"), ("floor", "floors"), ("floor_color", "floor_colors")):
            if str(row.get(col) or "").strip():
                if not isinstance(style.get(table), dict):
                    style[table] = {"*": style[table]} if isinstance(style.get(table), str) else {}
                value = str(row[col]).strip().lower() if col == "floor" else pet_color(row[col], "")
                style[table][name] = value
                for r in home.get("rooms") or []:      # the sheet beats colours set on the room itself
                    if str(r.get("name", "")).lower() == name.lower():
                        r.pop({"walls": "wall_color", "floors": "floor", "floor_colors": "floor_color"}[table], None)
    # windows: a room listed in the Windows tab gets exactly the windows listed for it
    plans: dict[str, list] = {}
    for row in control.get("windows") or []:
        name = str(row.get("room") or "").strip()
        if not name:
            continue
        room = next((r for r in home.get("rooms") or [] if str(r.get("name", "")).lower() == name.lower()), None)
        if room is None:
            notes.append(f"the Windows tab has a room {name!r} that home.json does not")
            continue
        try:
            spec = {"side": norm_side(row.get("side")), "count": int(float(row.get("count") or 1))}
            if str(row.get("width") or "").strip():
                spec["width"] = float(row["width"])
            if str(row.get("at") or "").strip():
                spec["at"] = str(row["at"])
        except (ValueError, ConfigError) as error:
            notes.append(f"Windows tab, {name}: {error}")
            continue
        spec["blinds"] = as_bool(row.get("blinds") or "no")
        plans.setdefault(room["name"], []).append(spec)
    for r in home.get("rooms") or []:
        if r["name"] in plans:
            specs = [w for w in plans[r["name"]] if w["count"] > 0]
            r["windows"] = specs if specs else False
    things = list(home.get("devices") or []) + [d for d in home.get("doors") or [] if isinstance(d, dict) and d.get("name")]
    for row in control.get("devices") or []:
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        match = [d for d in things if str(d.get("name", "")).lower() == name.lower()]
        if not match:
            notes.append(f"the sheet has a device {name!r} that home.json does not")
            continue
        entity = str(row.get("entity") or "").strip()
        for d in match:
            if entity:
                d["entity"] = entity
            else:
                d.pop("entity", None)
    if control.get("pets"):
        home["pets"] = control["pets"]



def resolve_pets(home: dict, cfg: Path, cache: Path | None) -> list[dict]:
    src = home.get("pets")
    if src is None:
        return [dict(home["dog"], kind="dog")] if home.get("dog") else []
    if isinstance(src, list):
        return src
    text = fetch_text(str(src), cfg, cache, "pets-cache.txt", "pets")
    try:
        return parse_pets(text) if text else []
    except (ValueError, csv.Error) as error:
        raise ConfigError(f"the pets list could not be read: {error}") from None


# ---------------------------------------------------------------- the plan


@dataclass
class Room:
    name: str
    x0: float
    y0: float
    x1: float
    y1: float
    floor: str
    floor_rgb: str
    wall_rgb: str
    windows: object = True
    index: int = 0

    def has(self, x: float, y: float) -> bool:
        return self.x0 < x < self.x1 and self.y0 < y < self.y1


@dataclass
class Opening:
    axis: str            # "h": wall along x at y = c; "v": wall along y at x = c
    c: float
    a0: float
    a1: float
    kind: str            # door, french, arch, window
    sill: float = 0.0
    head: float = DOOR_H
    blinds: dict | None = None
    device: dict | None = None
    rooms: tuple = ()     # the rooms it opens into, for the doorway check


@dataclass
class House:
    rooms: list[Room] = field(default_factory=list)
    openings: list[Opening] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    lot_w: float = 0
    lot_d: float = 0
    ox: float = 0
    oz: float = 0
    scale: float = FT

    def gx(self, x: float) -> float:          # plan x -> game x
        return round(self.ox + x * self.scale, 3)

    def gz(self, y: float) -> float:          # plan y -> game z
        return round(self.oz + y * self.scale, 3)

    def room(self, name: str) -> Room:
        for r in self.rooms:
            if r.name.lower() == str(name).lower():
                return r
        raise ConfigError(f"no room named {name!r}")

    def at(self, x: float, y: float) -> Room | None:
        for r in self.rooms:
            if r.has(x, y):
                return r
        return None

    def emit(self, *parts) -> None:
        self.lines.append("\t".join(str(p) for p in parts))


def fmt(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


def emit(h: House, *parts) -> None:
    parts = list(parts)
    if getattr(h, "indoor", False):          # lit as a room: dim at night until a light is on
        i = {"S": 1, "B": 1, "Q": 2, "F": 3}.get(parts[0])
        if i is not None:
            parts[i] = f"{parts[i]}*"
    h.emit(*(fmt(p) if isinstance(p, float) else p for p in parts))


def merge(intervals: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1] + 1e-6:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def shared_edge(a: Room, b: Room) -> tuple[str, float, float, float] | None:
    eps = 1e-6
    for ca, cb, axis in ((a.y1, b.y0, "h"), (a.y0, b.y1, "h"), (a.x1, b.x0, "v"), (a.x0, b.x1, "v")):
        if abs(ca - cb) > eps:
            continue
        lo, hi = (max(a.x0, b.x0), min(a.x1, b.x1)) if axis == "h" else (max(a.y0, b.y0), min(a.y1, b.y1))
        if hi - lo > eps:
            return axis, ca, lo, hi
    return None


def room_side(r: Room, side: str) -> tuple[str, float, float, float]:
    side = side.upper()
    if side == "N":
        return "h", r.y0, r.x0, r.x1
    if side == "S":
        return "h", r.y1, r.x0, r.x1
    if side == "W":
        return "v", r.x0, r.y0, r.y1
    if side == "E":
        return "v", r.x1, r.y0, r.y1
    raise ConfigError(f"side must be N, S, E or W, not {side!r}")


def place(lo: float, hi: float, width: float, at) -> tuple[float, float]:
    """An opening of width on [lo, hi]: at is a fraction (0..1) of the run, default the middle."""
    width = min(width, hi - lo - 0.2)
    frac = 0.5 if at is None else float(at)
    mid = lo + (hi - lo) * frac
    a = min(max(mid - width / 2, lo + 0.1), hi - 0.1 - width)
    return a, a + width


# ---------------------------------------------------------------- compiling


def material(style: dict, key: str, room: str, fallback: str) -> str:
    table = style.get(key) or {}
    if isinstance(table, str):
        return table
    return table.get(room) or table.get("*") or fallback


def compile_home(home: dict, style: dict) -> House:
    unit = str(home.get("units", "ft")).lower()
    if unit not in ("ft", "m"):
        raise ConfigError('units must be "ft" or "m"')
    s = FT if unit == "ft" else 1.0
    h = House(scale=1.0)
    rooms_in = home.get("rooms") or []
    if not rooms_in:
        raise ConfigError("home.json needs at least one room")
    for i, r in enumerate(rooms_in):
        try:
            x, y, w, d = (round(float(r[k]) * s, 5) for k in ("x", "y", "w", "d"))
        except (KeyError, TypeError, ValueError):
            raise ConfigError(f"room {i + 1} needs numeric x, y, w and d") from None
        if w <= 0.5 or d <= 0.5:
            raise ConfigError(f"room {r.get('name')!r} is too small")
        name = clean(r.get("name") or f"Room {i + 1}")
        floor = str(r.get("floor") or material(style, "floors", name, "wood")).lower()
        if floor not in FLOORS:
            raise ConfigError(f"room {name!r}: floor must be one of {', '.join(sorted(FLOORS))}")
        h.rooms.append(Room(name, x, y, round(x + w, 5), round(y + d, 5), floor,
                            hexrgb(r.get("floor_color") or material(style, "floor_colors", name, ""), floor_default(floor)),
                            hexrgb(r.get("wall_color") or material(style, "walls", name, ""), "e8e0d0"),
                            r.get("windows", True), i))
    for a in h.rooms:
        for b in h.rooms:
            if a is not b and a.x0 < b.x1 - 1e-6 and b.x0 < a.x1 - 1e-6 and a.y0 < b.y1 - 1e-6 and b.y0 < a.y1 - 1e-6:
                raise ConfigError(f"rooms {a.name!r} and {b.name!r} overlap")
    hx0, hx1 = min(r.x0 for r in h.rooms), max(r.x1 for r in h.rooms)
    hy0, hy1 = min(r.y0 for r in h.rooms), max(r.y1 for r in h.rooms)

    lot = home.get("lot") or {}
    lot_w = float(lot.get("width", (hx1 - hx0) / s + 20)) * s
    lot_d = float(lot.get("depth", (hy1 - hy0) / s + 60)) * s
    if lot_w > MAX_LOT_W + 0.01 or lot_d > MAX_LOT_D + 0.01:
        raise ConfigError(f"the lot can be at most {MAX_LOT_W / FT:.0f} ft wide and {MAX_LOT_D / FT:.0f} ft deep")
    setback = float(lot.get("setback", 25)) * s
    offset = float(lot.get("offset", ((lot_w / s) - (hx1 - hx0) / s) / 2)) * s
    if offset < 0 or offset + (hx1 - hx0) > lot_w or setback + (hy1 - hy0) > lot_d:
        raise ConfigError("the house does not fit on the lot")
    # game frame: x east from the lot's west edge, z south with the street edge at 0
    h.ox, h.oz = offset - hx0, -setback - hy1
    h.lot_w, h.lot_d = lot_w, lot_d
    emit(h, "H", 1, clean(home.get("name") or "Home"))
    emit(h, "L", round(lot_w, 3), round(lot_d, 3))

    ext_rgb = hexrgb(style.get("exterior") or home.get("exterior_color"), "5b7fae")
    ext_layer = str(style.get("siding") or "stucco").lower()
    h.lap = ext_layer in ("lap", "hardie", "hardieboard", "clapboard", "siding")
    if h.lap:
        ext_layer = "plain"
    if ext_layer not in ("stucco", "wood", "brick", "plain", "panel"):
        ext_layer = "stucco"
    trim_rgb = hexrgb(style.get("trim"), "f2efe8")
    roof_rgb = hexrgb(style.get("roof"), "4a4644")
    ceil_rgb = hexrgb(style.get("ceiling"), "f4f1ea")

    # rooms with no wall between them (an open kitchen and dining room)
    h.open = set()
    for pair in home.get("open") or []:
        a, b = (h.room(n) for n in pair)
        if not shared_edge(a, b):
            raise ConfigError(f"open: rooms {a.name!r} and {b.name!r} do not share a wall")
        h.open.add(frozenset((a.name, b.name)))
    h.blockers, h.warnings = [], list(home.get("_notes") or [])

    # openings: doors between rooms, outside doors, then windows on the remaining outside walls
    for d in home.get("doors") or []:
        spec = {"rooms": d} if isinstance(d, list) else dict(d)
        kind = str(spec.get("kind", "door")).lower()
        if kind not in ("door", "french", "arch"):
            raise ConfigError(f"door kind must be door, french or arch, not {kind!r}")
        width = float(spec.get("width", {"door": 2.8, "french": 5.0, "arch": 4.0}[kind])) * s
        if "rooms" in spec:
            a, b = (h.room(n) for n in spec["rooms"])
            edge = shared_edge(a, b)
            if not edge:
                raise ConfigError(f"rooms {a.name!r} and {b.name!r} do not share a wall")
            if frozenset((a.name, b.name)) in h.open:
                continue                                    # no wall there to put a door in
            axis, c, lo, hi = edge
            into = (a, b)
        else:
            into = (h.room(spec["room"]),)
            axis, c, lo, hi = room_side(into[0], spec.get("side", "S"))
        a0, a1 = place(lo, hi, width, spec.get("at"))
        dev = None
        if "rooms" not in spec:
            dev = {"kind": "door", "name": spec.get("name") or "Door", "entity": spec.get("entity"), "room": spec["room"],
                   "french": kind == "french"}
        h.openings.append(Opening(axis, c, a0, a1, kind, 0.0, DOOR_H if kind != "arch" else 2.2, device=dev, rooms=into))

    windows_auto = home.get("windows", "auto") == "auto"
    for r in h.rooms:
        specs = r.windows if isinstance(r.windows, list) else []
        nblinds = sum(int(w.get("count", 1)) for w in specs if w.get("blinds"))
        for w in specs:
            side = norm_side(w.get("side", "S"))
            axis, c, lo, hi = room_side(r, side)
            width = float(w.get("width") or 3.5) * s
            sill, head = float(w.get("sill", SILL / s)) * s, float(w.get("head", HEAD / s)) * s
            if "count" not in w:
                a0, a1 = place(lo, hi, width, w.get("at"))
                h.openings.append(Opening(axis, c, a0, a1, "window", sill, head, blinds=blinds_of(w, r)))
                continue
            # "count" windows spread evenly along the outside part of that wall
            n = max(0, min(int(w["count"]), 8))
            runs = outside_runs(h, axis, c, lo, hi)
            total = sum(b - a for a, b in runs)
            if n and total < width + 0.2:
                h.warnings.append(f"{r.name} has no outside wall on its {side} side for a window")
                continue
            ats = w.get("at")
            fracs = [float(f) for f in (ats if isinstance(ats, list) else str(ats).split(","))] if ats not in (None, "") else \
                [(i + 0.5) / n for i in range(n)]
            for k, f in enumerate(fracs[:n]):
                pos = max(0.0, min(1.0, f)) * total
                for a, b in runs:                       # find the run this distance lands in
                    if pos <= b - a + 1e-6:
                        mid = a + pos
                        break
                    pos -= b - a
                a0 = max(a + 0.1, min(mid - width / 2, b - 0.1 - width))
                a1 = a0 + width
                if a1 > b - 0.05:
                    h.warnings.append(f"a {w.get('width') or 3.5} ft window does not fit on the {side} side of {r.name}")
                    continue
                if any(o.axis == axis and abs(o.c - c) < 1e-4 and o.kind != "window" and o.a0 < a1 + 0.1 and a0 - 0.1 < o.a1
                       for o in h.openings):
                    h.warnings.append(f"window {k + 1} on the {side} side of {r.name} would cut into a door, so it was left out")
                    continue
                label = f"{r.name} blinds" if nblinds <= 1 else f"{r.name} blinds {side}{k + 1}"
                bl = blinds_of(w, r)
                if bl is not None:
                    bl["name"] = label
                h.openings.append(Opening(axis, c, a0, a1, "window", sill, head, blinds=bl))
        if r.windows is False or specs or not windows_auto:
            continue
        for side in "NSWE":
            axis, c, lo, hi = room_side(r, side)
            for a, b in outside_runs(h, axis, c, lo, hi):
                if b - a < 1.6 or any(o.axis == axis and abs(o.c - c) < 1e-6 and o.a0 < b and a < o.a1 for o in h.openings):
                    continue
                a0, a1 = place(a, b, min(1.1, (b - a) * 0.5), None)
                h.openings.append(Opening(axis, c, a0, a1, "window", SILL, HEAD))

    build_walls(h, ext_layer, ext_rgb, trim_rgb)
    h.indoor = True
    for r in h.rooms:
        emit(h, "Q", "F", floor_layer(r.floor), r.floor_rgb,
             h.gx(r.x0), h.gz(r.y0), h.gx(r.x1), h.gz(r.y1), FLOOR_Y + 0.01)
        emit(h, "Q", "F", "plain", ceil_rgb, h.gx(r.x0), h.gz(r.y0), h.gx(r.x1), h.gz(r.y1), WALL_H - 0.01)
        emit(h, "R", r.index, h.gx(r.x0), h.gz(r.y0), h.gx(r.x1), h.gz(r.y1), r.name)
    for item in home.get("furniture") or []:
        furniture(h, item, s)
    h.indoor = False
    check_doorways(h, s)
    roof(h, roof_rgb, float(style.get("roof_pitch", 0.33)))
    yard(h, home.get("yard") or {}, s, hx0, hx1, hy0, hy1)
    devices(h, home.get("devices") or [], s)
    extras(h, home, s)
    return h


FURNITURE = {
    # kind: (default w, d, h in ft, colour, solid)
    "sofa": (7, 3, 2.8, "6a6f78", True), "chair": (3, 3, 3.2, "7a5a48", True), "bed": (5, 7, 2.0, "d8d4cc", True),
    "table": (6, 3.5, 2.5, "8a6040", True), "counter": (6, 2.1, 3.0, "e8e2d6", True), "island": (6, 3, 3.0, "e8e2d6", True),
    "fridge": (3, 2.6, 6.0, "d8dadc", True), "stove": (2.5, 2.1, 3.0, "2a2a2c", True), "desk": (4.5, 2.2, 2.5, "8a6040", True),
    "dresser": (5, 1.7, 3.0, "7a5438", True), "nightstand": (1.8, 1.5, 2.0, "7a5438", True), "toilet": (1.4, 2.4, 1.3, "f4f4f0", True),
    "vanity": (3, 1.8, 2.8, "f0ece4", True), "tub": (5, 2.5, 1.6, "f4f4f0", True), "shower": (3, 3, 6.8, "dfe6e8", True),
    "washer": (2.3, 2.3, 3.1, "eceeee", True), "dryer": (2.3, 2.3, 3.1, "eceeee", True), "shelves": (8, 1.3, 8.0, "b8bcc0", True),
    "tv_stand": (5, 1.5, 1.8, "3a3430", True), "rug": (8, 5, 0, "8a4a3a", False), "sideboard": (5, 1.5, 2.8, "6a4a34", True),
    "bookshelf": (3, 1.1, 6.0, "8a6040", True), "barrister": (3, 1.2, 5.2, "6b4a2e", True),
    "plant_stand": (2.4, 1.6, 3.6, "5a4030", True), "chest": (3.2, 1.6, 3.3, "d8b880", True), "sink": (3, 2.1, 3.0, "e8e2d6", True), "range": (2.5, 2.2, 3.0, "2a2a2c", True),
    "microwave": (2.5, 1.3, 1.4, "202224", False), "dishwasher": (2, 2.1, 3.0, "c8ccd0", True), "upper": (3, 1.1, 2.5, "e8e2d6", False),
    "china_cabinet": (4.5, 1.6, 6.6, "4a2c1c", True), "buffet": (6, 1.7, 3.0, "3b2416", True),
}
BASE = {"microwave": 4.6, "upper": 4.6}   # ft above the floor: things on the wall


def check_doorways(h: House, s: float) -> None:
    """Furniture within 3 ft of a doorway, on either side, is in the way."""
    reach = 3 * FT
    for o in h.openings:
        if o.kind == "window":
            continue
        for r in o.rooms:
            if o.axis == "h":
                y0, y1 = (o.c - reach, o.c) if abs(r.y1 - o.c) < 1e-4 else (o.c, o.c + reach)
                zone = (o.a0, y0, o.a1, y1)
            else:
                x0, x1 = (o.c - reach, o.c) if abs(r.x1 - o.c) < 1e-4 else (o.c, o.c + reach)
                zone = (x0, o.a0, x1, o.a1)
            for name, bx0, by0, bx1, by1 in h.blockers:
                if bx0 < zone[2] - 0.02 and zone[0] + 0.02 < bx1 and by0 < zone[3] - 0.02 and zone[1] + 0.02 < by1:
                    others = [q.name for q in o.rooms if q is not r]
                    where = f"between {r.name} and {others[0]}" if others else f"of {r.name} to the outside"
                    h.warnings.append(f"{name} is in the way of the door {where}")


def face(h: House, fac: str, X0, Z0, X1, Z1, y0, y1, rgb: str, inset=0.0, out=0.004) -> None:
    """A flat panel on the front of a box: doors, drawers, glass."""
    if fac == "S":
        emit(h, "F", "G", 1, "plain", rgb, X0 + inset, X1 - inset, Z1 + out, y0, y1)
    elif fac == "N":
        emit(h, "F", "G", 0, "plain", rgb, X0 + inset, X1 - inset, Z0 - out, y0, y1)
    elif fac == "E":
        emit(h, "F", "G", 3, "plain", rgb, Z0 + inset, Z1 - inset, X1 + out, y0, y1)
    else:
        emit(h, "F", "G", 2, "plain", rgb, Z0 + inset, Z1 - inset, X0 - out, y0, y1)


def furniture(h: House, item: dict, s: float) -> None:
    inside = h.at(float(item.get("x", 0)) * s + 0.05, float(item.get("y", 0)) * s + 0.05) is not None
    was, h.indoor = getattr(h, "indoor", False), inside      # patio furniture is lit by the sky, not the rooms
    try:
        furniture_piece(h, item, s)
    finally:
        h.indoor = was


def furniture_piece(h: House, item: dict, s: float) -> None:
    kind = str(item.get("kind", "")).lower()
    if kind not in FURNITURE:
        raise ConfigError(f"furniture kind must be one of {', '.join(sorted(FURNITURE))}, not {kind!r}")
    dw, dd, dh, drgb, solid = FURNITURE[kind]
    fac = str(item.get("facing", "S")).upper()
    w = float(item.get("w", dw)) * s
    d = float(item.get("d", dd)) * s
    if fac in ("E", "W") and "w" not in item and "d" not in item:
        w, d = d, w                                     # the defaults are for something facing north or south
    top = float(item.get("h", dh)) * s
    x, y = float(item.get("x", 0)) * s, float(item.get("y", 0)) * s
    rgb = hexrgb(item.get("color"), drgb)
    X0, Z0, X1, Z1 = h.gx(x), h.gz(y), h.gx(x + w), h.gz(y + d)
    base = float(item.get("base", BASE.get(kind, 0))) * s
    F = FLOOR_Y + base
    code = "S" if solid else "B"
    if solid and base < 2 * FT:
        label = clean(item.get("name") or f"the {kind.replace('_', ' ')} at {item.get('x')}, {item.get('y')}")
        h.blockers.append((label, x, y, x + w, y + d))
    along = (X1 - X0) >= (Z1 - Z0)        # its long side runs east-west

    def back(depth: float, y0: float, y1: float, col: str) -> None:
        """A slab along the side opposite to where it faces: sofa backs, headboards."""
        bx = {"S": (X0, Z0, X1, Z0 + depth), "N": (X0, Z1 - depth, X1, Z1),
              "E": (X0, Z0, X0 + depth, Z1), "W": (X1 - depth, Z0, X1, Z1)}[fac]
        emit(h, "B", "plain", col, bx[0], y0, bx[1], bx[2], y1, bx[3])

    if item.get("pet"):        # a pet's own spot (the dog's loveseat): he lies there, and nobody else sits
        top_y = F + (0.55 if kind in ("sofa", "chair") else top)
        emit(h, "P", "petspot", round((X0 + X1) / 2, 3), round(top_y, 3), round((Z0 + Z1) / 2, 3), facing(fac), clean(item["pet"]))
    elif kind in ("sofa", "chair") and min(w, d) >= 2.4 * FT and h.at(x + w / 2, y + d / 2):
        # places to sit, along the front of a sofa or in an armchair (P seat x y z yaw)
        length = (Z1 - Z0) if fac in ("E", "W") else (X1 - X0)
        n = max(1, int(length / 0.75))
        for i in range(n):
            t = (i + 0.5) / n
            depth = {"E": X0 + (X1 - X0) * 0.55, "W": X1 - (X1 - X0) * 0.55, "S": Z0 + (Z1 - Z0) * 0.55, "N": Z1 - (Z1 - Z0) * 0.55}[fac]
            sx, sz = (depth, Z0 + t * (Z1 - Z0)) if fac in ("E", "W") else (X0 + t * (X1 - X0), depth)
            emit(h, "P", "seat", round(sx, 3), round(F + 0.5, 3), round(sz, 3), facing(fac))
    if kind == "rug":
        emit(h, "Q", "F", "plain", rgb, X0, Z0, X1, Z1, F + 0.012)
    elif kind in ("sofa", "chair"):
        emit(h, code, "plain", rgb, X0, F, Z0, X1, F + 0.45, Z1)
        back(0.22, F + 0.45, F + top, rgb)
        arm = 0.16 if kind == "sofa" or item.get("style") == "wingback" else 0
        if arm:        # arms, and for a wingback, the wings beside the head
            for side in (0, 1):
                if fac in ("E", "W"):
                    az = Z0 if side == 0 else Z1 - arm
                    emit(h, "B", "plain", rgb, X0, F + 0.45, az, X1, F + 0.68, az + arm)
                    if item.get("style") == "wingback":
                        bx0, bx1 = (X0, X0 + 0.35) if fac == "E" else (X1 - 0.35, X1)
                        emit(h, "B", "plain", rgb, bx0, F + 0.68, az, bx1, F + top, az + arm)
                else:
                    ax = X0 if side == 0 else X1 - arm
                    emit(h, "B", "plain", rgb, ax, F + 0.45, Z0, ax + arm, F + 0.68, Z1)
                    if item.get("style") == "wingback":
                        bz0, bz1 = (Z0, Z0 + 0.35) if fac == "S" else (Z1 - 0.35, Z1)
                        emit(h, "B", "plain", rgb, ax, F + 0.68, bz0, ax + arm, F + top, bz1)
        cushion = hexrgb(item.get("cushion"), "%02x%02x%02x" % tuple(min(255, int(int(rgb[i:i + 2], 16) * 1.15)) for i in (0, 2, 4)))
        emit(h, "B", "plain", cushion, X0 + 0.05, F + 0.45, Z0 + 0.05, X1 - 0.05, F + 0.55, Z1 - 0.05)
    elif kind == "bed":
        emit(h, code, "plain", "5a4030", X0, F, Z0, X1, F + 0.3, Z1)
        emit(h, "B", "plain", rgb, X0 + 0.03, F + 0.3, Z0 + 0.03, X1 - 0.03, F + top, Z1 - 0.03)
        back(0.08, F, F + 1.15, "5a4030")
        quilt = hexrgb(item.get("quilt"), "4a6a8a")
        qx = {"S": (X0, Z0 + 0.6, X1, Z1), "N": (X0, Z0, X1, Z1 - 0.6), "E": (X0 + 0.6, Z0, X1, Z1), "W": (X0, Z0, X1 - 0.6, Z1)}[fac]
        emit(h, "B", "plain", quilt, qx[0], F + top, qx[1], qx[2], F + top + 0.03, qx[3])
    elif kind == "table" and item.get("shape") == "round":
        cx, cz, rr = (X0 + X1) / 2, (Z0 + Z1) / 2, min(X1 - X0, Z1 - Z0) / 2
        n = 9
        for i in range(n):
            t0, t1 = -1 + 2 * i / n, -1 + 2 * (i + 1) / n
            k = math.sqrt(max(0.0, 1 - ((t0 + t1) / 2) ** 2))
            emit(h, "B", "wood", rgb, cx + t0 * rr, F + top - 0.03, cz - rr * k, cx + t1 * rr, F + top, cz + rr * k)
        emit(h, "B", "wood", rgb, cx - 0.04, F, cz - 0.04, cx + 0.04, F + top - 0.03, cz + 0.04)
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):     # four splayed feet
            emit(h, "B", "wood", rgb, cx + min(0, dx) * rr * 0.6 - 0.025, F, cz + min(0, dz) * rr * 0.6 - 0.025,
                 cx + max(0, dx) * rr * 0.6 + 0.025, F + 0.04, cz + max(0, dz) * rr * 0.6 + 0.025)
        emit(h, "C", cx - rr * 0.7, F, cz - rr * 0.7, cx + rr * 0.7, F + top, cz + rr * 0.7)
    elif kind == "table" and item.get("shape") == "oval":
        n = 11
        for i in range(n):
            t0, t1 = -1 + 2 * i / n, -1 + 2 * (i + 1) / n
            k = math.sqrt(max(0.0, 1 - ((t0 + t1) / 2) ** 2))
            if along:
                cz, hz, a0, a1 = (Z0 + Z1) / 2, (Z1 - Z0) / 2 * k, X0 + (t0 + 1) / 2 * (X1 - X0), X0 + (t1 + 1) / 2 * (X1 - X0)
                emit(h, "B", "wood", rgb, a0, F + top - 0.035, cz - hz, a1, F + top, cz + hz)
            else:
                cx, hx, a0, a1 = (X0 + X1) / 2, (X1 - X0) / 2 * k, Z0 + (t0 + 1) / 2 * (Z1 - Z0), Z0 + (t1 + 1) / 2 * (Z1 - Z0)
                emit(h, "B", "wood", rgb, cx - hx, F + top - 0.035, a0, cx + hx, F + top, a1)
        for f in (0.28, 0.72):                      # two pedestals with feet
            px = X0 + (X1 - X0) * (f if along else 0.5)
            pz = Z0 + (Z1 - Z0) * (0.5 if along else f)
            emit(h, "B", "wood", rgb, px - 0.06, F, pz - 0.06, px + 0.06, F + top - 0.035, pz + 0.06)
            emit(h, "B", "wood", rgb, px - (0.05 if along else 0.32), F, pz - (0.32 if along else 0.05),
                 px + (0.05 if along else 0.32), F + 0.06, pz + (0.32 if along else 0.05))
        emit(h, "C", X0 + 0.1, F, Z0 + 0.1, X1 - 0.1, F + top, Z1 - 0.1)
    elif kind in ("table", "desk"):
        emit(h, "B", "wood", rgb, X0, F + top - 0.04, Z0, X1, F + top, Z1)
        for lx, lz in ((X0, Z0), (X1 - 0.06, Z0), (X0, Z1 - 0.06), (X1 - 0.06, Z1 - 0.06)):
            emit(h, "B", "plain", rgb, lx, F, lz, lx + 0.06, F + top - 0.04, lz + 0.06)
        emit(h, "C", X0, F, Z0, X1, F + top, Z1)
    elif kind in ("counter", "island", "sideboard", "vanity"):
        emit(h, code, "panel", rgb, X0, F, Z0, X1, F + top - 0.04, Z1)
        emit(h, "B", "plain", hexrgb(item.get("top"), "3a3634" if kind != "sideboard" else rgb), X0 - 0.02, F + top - 0.04, Z0 - 0.02,
             X1 + 0.02, F + top, Z1 + 0.02)
    elif kind == "shelves":
        levels = int(item.get("levels", 5))
        post = "8a8e92"
        for px in (X0, X1 - 0.04):
            for pz in (Z0, Z1 - 0.04):
                emit(h, "B", "metal", post, px, F, pz, px + 0.04, F + top, pz + 0.04)
        emit(h, "C", X0, F, Z0, X1, F + top, Z1)
        goods = ["c84a3a", "e8b040", "3a7ac8", "f0ece0", "5a9a4a", "b86a3a"]
        for k in range(levels):
            sy = F + 0.1 + k * (top - 0.2) / max(1, levels - 1)
            emit(h, "B", "plain", rgb, X0, sy, Z0, X1, sy + 0.025, Z1)
            if k < levels - 1:
                n = int(max(X1 - X0, Z1 - Z0) / 0.32)
                for i in range(n):
                    if (i * 7 + k * 3) % 5 == 0:
                        continue
                    gw = 0.1 + 0.05 * ((i + k) % 3)
                    gh = 0.15 + 0.08 * ((i * 3 + k) % 3)
                    along_x = X1 - X0 >= Z1 - Z0
                    if along_x:
                        gx0 = X0 + 0.05 + i * 0.32
                        emit(h, "B", "plain", goods[(i + k) % 6], gx0, sy + 0.025, Z0 + 0.06, gx0 + gw * 2, sy + 0.025 + gh, Z1 - 0.06)
                    else:
                        gz0 = Z0 + 0.05 + i * 0.32
                        emit(h, "B", "plain", goods[(i + k) % 6], X0 + 0.06, sy + 0.025, gz0, X1 - 0.06, sy + 0.025 + gh, gz0 + gw * 2)
    elif kind == "toilet":
        emit(h, code, "plain", rgb, X0 + 0.08, F, Z0 + 0.08, X1 - 0.08, F + 0.42, Z1 - 0.08)
        back(0.2, F + 0.42, F + 0.8, rgb)
    elif kind == "tub":
        emit(h, code, "plain", rgb, X0, F, Z0, X1, F + top, Z1)
        emit(h, "B", "plain", "a8c8d8", X0 + 0.08, F + top - 0.08, Z0 + 0.08, X1 - 0.08, F + top + 0.002, Z1 - 0.08)
    elif kind in ("washer", "dryer"):
        emit(h, code, "plain", rgb, X0, F, Z0, X1, F + top, Z1)
        door = {"S": (1, X0 + 0.15, X1 - 0.15, Z1 + 0.005), "N": (0, X0 + 0.15, X1 - 0.15, Z0 - 0.005),
                "E": (3, Z0 + 0.15, Z1 - 0.15, X1 + 0.005), "W": (2, Z0 + 0.15, Z1 - 0.15, X0 - 0.005)}[fac]
        emit(h, "F", "G", door[0], "plain", "3a4450" if kind == "washer" else "50504c", door[1], door[2], door[3], F + 0.2, F + 0.65)
    elif kind in ("stove", "range"):
        emit(h, code, "plain", rgb, X0, F, Z0, X1, F + top, Z1)
        for i in range(4):
            bx = X0 + 0.12 + (i % 2) * (X1 - X0 - 0.4)
            bz = Z0 + 0.12 + (i // 2) * (Z1 - Z0 - 0.4)
            emit(h, "B", "plain", "111111", bx, F + top, bz, bx + 0.16, F + top + 0.01, bz + 0.16)
        face(h, fac, X0, Z0, X1, Z1, F + 0.12, F + 0.68, "121214", 0.06)           # oven door glass
        face(h, fac, X0, Z0, X1, Z1, F + 0.72, F + 0.75, "b8bcc0", 0.1, 0.02)      # handle
        face(h, fac, X0, Z0, X1, Z1, F + 0.8, F + top - 0.02, "3a3a3e", 0.04)      # control strip
        back(0.06, F + top, F + top + 0.18, rgb)
    elif kind == "sink":
        emit(h, code, "panel", rgb, X0, F, Z0, X1, F + top - 0.04, Z1)
        emit(h, "B", "plain", hexrgb(item.get("top"), "3a3634"), X0 - 0.02, F + top - 0.04, Z0 - 0.02, X1 + 0.02, F + top, Z1 + 0.02)
        cx, cz = (X0 + X1) / 2, (Z0 + Z1) / 2
        bw, bd = (0.33, 0.2) if along else (0.2, 0.33)
        emit(h, "B", "metal", "9ca2a6", cx - bw, F + top, cz - bd, cx + bw, F + top + 0.004, cz + bd)
        fx, fz = {"S": (cx, Z0 + 0.06), "N": (cx, Z1 - 0.06), "E": (X0 + 0.06, cz), "W": (X1 - 0.06, cz)}[fac]
        emit(h, "B", "metal", "c8ccd0", fx - 0.015, F + top, fz - 0.015, fx + 0.015, F + top + 0.3, fz + 0.015)
        tx, tz = {"S": (0, 0.14), "N": (0, -0.14), "E": (0.14, 0), "W": (-0.14, 0)}[fac]
        emit(h, "B", "metal", "c8ccd0", min(fx, fx + tx) - 0.012, F + top + 0.27, min(fz, fz + tz) - 0.012,
             max(fx, fx + tx) + 0.012, F + top + 0.3, max(fz, fz + tz) + 0.012)
    elif kind == "dishwasher":
        emit(h, code, "plain", rgb, X0, F, Z0, X1, F + top - 0.04, Z1)
        emit(h, "B", "plain", hexrgb(item.get("top"), "3a3634"), X0 - 0.02, F + top - 0.04, Z0 - 0.02, X1 + 0.02, F + top, Z1 + 0.02)
        face(h, fac, X0, Z0, X1, Z1, F + 0.1, F + top - 0.12, "b4b8bc", 0.02)
        face(h, fac, X0, Z0, X1, Z1, F + top - 0.2, F + top - 0.16, "6a6e72", 0.08, 0.02)
    elif kind == "microwave":
        emit(h, code, "plain", rgb, X0, F, Z0, X1, F + top, Z1)
        face(h, fac, X0, Z0, X1, Z1, F + 0.06, F + top - 0.06, "0e1012", 0.05)
    elif kind == "upper":
        emit(h, "B", "panel", rgb, X0, F, Z0, X1, F + top, Z1)
    elif kind == "barrister":
        # stacked sections, each with a glass door that lifts up, books behind the glass
        n = int(item.get("sections", 4))
        emit(h, code, "wood", rgb, X0, F, Z0, X1, F + 0.12, Z1)
        sec = (top - 0.2) / n
        books = ["8a2a2a", "2a4a6a", "c8a060", "3a5a3a", "6a3a5a", "d8c8a0"]
        for k in range(n):
            y0 = F + 0.12 + k * sec
            emit(h, "B", "wood", rgb, X0, y0, Z0, X1, y0 + sec - 0.02, Z1)
            face(h, fac, X0, Z0, X1, Z1, y0 + 0.04, y0 + sec - 0.06, "8aa0ac", 0.05, 0.006)          # glass
            along_x = fac in ("N", "S")
            span = (X1 - X0) if along_x else (Z1 - Z0)
            m = int(span / 0.06)
            for i in range(1, m - 1):
                if (i * 5 + k) % 7 == 0:
                    continue
                bh = sec * (0.55 + 0.1 * ((i + k) % 3))
                col = books[(i + 2 * k) % 6]
                if along_x:
                    bxx = X0 + i * 0.06
                    pz = Z1 + 0.008 if fac == "S" else Z0 - 0.008
                    emit(h, "B", "plain", col, bxx, y0 + 0.05, min(pz, pz - 0.002), bxx + 0.045, y0 + 0.05 + bh, max(pz, pz + 0.002))
                else:
                    bzz = Z0 + i * 0.06
                    px = X1 + 0.008 if fac == "E" else X0 - 0.008
                    emit(h, "B", "plain", col, min(px, px - 0.002), y0 + 0.05, bzz, max(px, px + 0.002), y0 + 0.05 + bh, bzz + 0.045)
        emit(h, "B", "wood", rgb, X0 - 0.02, F + top - 0.08, Z0 - 0.02, X1 + 0.02, F + top, Z1 + 0.02)
    elif kind == "plant_stand":
        # three tiers stepping up toward the back, a potted plant on each
        greens = ["4f7a3a", "6a9a44", "3f6a34", "7aa050"]
        pots = ["b0603a", "d8c8b0", "8a5a3a"]
        for k in range(3):
            fr = 1 - k / 3
            if fac in ("N", "S"):
                tz0, tz1 = (Z0 + (Z1 - Z0) * (1 - fr), Z0 + (Z1 - Z0) * (1 - fr) + (Z1 - Z0) / 3) if fac == "S" else (Z1 - (Z1 - Z0) * (1 - fr) - (Z1 - Z0) / 3, Z1 - (Z1 - Z0) * (1 - fr))
                tx0, tx1 = X0, X1
            else:
                tx0, tx1 = (X0 + (X1 - X0) * (1 - fr), X0 + (X1 - X0) * (1 - fr) + (X1 - X0) / 3) if fac == "E" else (X1 - (X1 - X0) * (1 - fr) - (X1 - X0) / 3, X1 - (X1 - X0) * (1 - fr))
                tz0, tz1 = Z0, Z1
            ty = F + top * (0.3 + 0.33 * (2 - k) / 2) if False else F + top * (0.25 + 0.3 * k)
            emit(h, "B", "wood", rgb, tx0, ty - 0.03, tz0, tx1, ty, tz1)
            cx_, cz_ = (tx0 + tx1) / 2, (tz0 + tz1) / 2
            for j in (-1, 1):
                ox, oz = (j * (tx1 - tx0) * 0.25, 0) if fac in ("N", "S") else (0, j * (tz1 - tz0) * 0.25)
                px, pz = cx_ + ox, cz_ + oz
                emit(h, "B", "plain", pots[(k + j) % 3], px - 0.08, ty, pz - 0.08, px + 0.08, ty + 0.16, pz + 0.08)
                g = greens[(k * 2 + j) % 4]
                emit(h, "B", "leaf", g, px - 0.14, ty + 0.16, pz - 0.14, px + 0.14, ty + 0.36, pz + 0.14)
                emit(h, "B", "leaf", g, px - 0.06, ty + 0.36, pz - 0.2, px + 0.06, ty + 0.52, pz + 0.2)
        for lx, lz in ((X0, Z0), (X1 - 0.04, Z0), (X0, Z1 - 0.04), (X1 - 0.04, Z1 - 0.04)):
            emit(h, "B", "wood", rgb, lx, F, lz, lx + 0.04, F + top * 0.85, lz + 0.04)
        emit(h, "C", X0, F, Z0, X1, F + top, Z1)
    elif kind == "chest":
        # a blanket chest: a lift lid on top, drawers below (an old New England mule chest)
        drawers = int(item.get("drawers", 3))
        emit(h, code, "wood", rgb, X0, F + 0.06, Z0, X1, F + top - 0.04, Z1)
        emit(h, "B", "wood", rgb, X0 - 0.02, F + top - 0.04, Z0 - 0.02, X1 + 0.02, F + top, Z1 + 0.02)       # the lid
        emit(h, "B", "wood", hexrgb(item.get("trim"), "b89860"), X0 + 0.02, F, Z0 + 0.02, X1 - 0.02, F + 0.06, Z1 - 0.02)
        lower = (top - 0.1) * 0.55
        dh = lower / max(1, drawers)
        for k in range(drawers):
            y0 = F + 0.08 + k * dh
            face(h, fac, X0, Z0, X1, Z1, y0 + 0.02, y0 + dh - 0.02, "b89860", 0.05, 0.004)
            face(h, fac, X0, Z0, X1, Z1, y0 + dh / 2 - 0.015, y0 + dh / 2 + 0.015, "3a2a1a",
                 ((X1 - X0) if fac in ("N", "S") else (Z1 - Z0)) / 2 - 0.03, 0.012)          # a knob
    elif kind == "china_cabinet":
        lower = 2.7 * FT
        emit(h, code, "wood", rgb, X0, F, Z0, X1, F + lower, Z1)
        face(h, fac, X0, Z0, X1, Z1, F + 0.1, F + lower - 0.12, "3a2014", 0.06)
        # the hutch: narrower, glass doors, plates standing inside
        dz = 0.4
        hb = {"S": (X0, Z0, X1, Z0 + dz), "N": (X0, Z1 - dz, X1, Z1), "E": (X0, Z0, X0 + dz, Z1), "W": (X1 - dz, Z0, X1, Z1)}[fac]
        emit(h, "B", "wood", rgb, hb[0], F + lower, hb[1], hb[2], F + top, hb[3])
        emit(h, "B", "wood", rgb, hb[0] - 0.03, F + top, hb[1] - 0.03, hb[2] + 0.03, F + top + 0.06, hb[3] + 0.03)
        face(h, fac, *hb, F + lower + 0.08, F + top - 0.1, "6e7f8c", 0.07)
        n = 5
        for row in range(2):
            py = F + lower + 0.22 + row * 0.5
            for i in range(n):
                t = (i + 0.5) / n
                if fac in ("S", "N"):
                    px = hb[0] + 0.12 + t * (hb[2] - hb[0] - 0.24)
                    pz = hb[3] + 0.006 if fac == "S" else hb[1] - 0.006
                    emit(h, "B", "plain", "f4f2ea", px - 0.1, py, pz - 0.003, px + 0.1, py + 0.2, pz + 0.003)
                else:
                    pz = hb[1] + 0.12 + t * (hb[3] - hb[1] - 0.24)
                    px = hb[2] + 0.006 if fac == "E" else hb[0] - 0.006
                    emit(h, "B", "plain", "f4f2ea", px - 0.003, py, pz - 0.1, px + 0.003, py + 0.2, pz + 0.1)
    elif kind == "buffet":
        legs = 0.32
        emit(h, code, "wood", rgb, X0 + 0.03, F + legs, Z0 + 0.03, X1 - 0.03, F + top - 0.05, Z1 - 0.03)
        emit(h, "B", "wood", rgb, X0 - 0.03, F + top - 0.05, Z0 - 0.03, X1 + 0.03, F + top, Z1 + 0.03)
        back(0.04, F + top, F + top + 0.12, rgb)                                   # the carved gallery
        for k in range(3):                                                          # drawers and carved doors
            if along:
                a0, a1 = X0 + (X1 - X0) * k / 3, X0 + (X1 - X0) * (k + 1) / 3
                face(h, fac, a0, Z0, a1, Z1, F + top - 0.22, F + top - 0.09, "2a180e", 0.04, 0.035)
                face(h, fac, a0, Z0, a1, Z1, F + legs + 0.06, F + top - 0.28, "301a10", 0.06, 0.035)
            else:
                a0, a1 = Z0 + (Z1 - Z0) * k / 3, Z0 + (Z1 - Z0) * (k + 1) / 3
                face(h, fac, X0, a0, X1, a1, F + top - 0.22, F + top - 0.09, "2a180e", 0.04, 0.035)
                face(h, fac, X0, a0, X1, a1, F + legs + 0.06, F + top - 0.28, "301a10", 0.06, 0.035)
        lx = [X0 + 0.03, (X0 + X1) / 2 - 0.035, X1 - 0.1] if along else [X0 + 0.03, X1 - 0.1]
        lz = [Z0 + 0.03, Z1 - 0.1] if along else [Z0 + 0.03, (Z0 + Z1) / 2 - 0.035, Z1 - 0.1]
        for px in lx:                                                               # turned legs: bulb, neck, foot
            for pz in lz:
                emit(h, "B", "wood", rgb, px, F, pz, px + 0.07, F + 0.05, pz + 0.07)
                emit(h, "B", "wood", rgb, px + 0.015, F + 0.05, pz + 0.015, px + 0.055, F + 0.12, pz + 0.055)
                emit(h, "B", "wood", rgb, px - 0.01, F + 0.12, pz - 0.01, px + 0.08, F + 0.24, pz + 0.08)
                emit(h, "B", "wood", rgb, px + 0.015, F + 0.24, pz + 0.015, px + 0.055, F + legs, pz + 0.055)
        emit(h, "B", "wood", rgb, X0 + 0.06, F + 0.05, Z0 + 0.06, X1 - 0.06, F + 0.08, Z1 - 0.06)       # stretcher
    else:
        emit(h, code, "plain", rgb, X0, F, Z0, X1, F + top, Z1)


def floor_default(floor: str) -> str:
    return {"wood": "a8784c", "tile": "d8d2c6", "carpet": "8a8478", "concrete": "a8a49c", "vinyl": "b89a74"}.get(floor, "d0c8b8")


def floor_layer(floor: str) -> str:
    return {"wood": "wood", "tile": "tile", "carpet": "plain", "concrete": "concrete", "vinyl": "panel"}.get(floor, "plain")


def norm_side(side) -> str:
    """N, north, North, n... -> N."""
    text = str(side or "S").strip().upper()[:1]
    if text not in "NSEW" or not text:
        raise ConfigError(f"a window side must be N, E, S or W, not {side!r}")
    return text


def blinds_of(w: dict, r: Room) -> dict | None:
    b = w.get("blinds")
    if isinstance(b, str):
        b = as_bool(b)
    if not b:
        return None
    b = {} if b is True else dict(b)
    b.setdefault("name", f"{r.name} blinds")
    b["room"] = r.name
    return b


def outside_runs(h: House, axis: str, c: float, lo: float, hi: float) -> list[tuple[float, float]]:
    """Parts of a room edge with no room on the far side."""
    cuts = {lo, hi}
    for r in h.rooms:
        for v in ((r.x0, r.x1) if axis == "h" else (r.y0, r.y1)):
            if lo < v < hi:
                cuts.add(v)
    pts = sorted(cuts)
    out = []
    for a, b in zip(pts, pts[1:]):
        m = (a + b) / 2
        p1 = (m, c - 0.05) if axis == "h" else (c - 0.05, m)
        p2 = (m, c + 0.05) if axis == "h" else (c + 0.05, m)
        if (h.at(*p1) is None) != (h.at(*p2) is None):
            out.append((a, b))
    return merge(out)


def build_walls(h: House, ext_layer: str, ext_rgb: str, trim_rgb: str) -> None:
    lines: dict[tuple[str, float], list[tuple[float, float]]] = {}
    for r in h.rooms:
        for axis, c, lo, hi in (room_side(r, s) for s in "NSWE"):
            lines.setdefault((axis, round(c, 4)), []).append((lo, hi))
    for (axis, c), spans in lines.items():
        for lo, hi in merge(spans):
            cuts = {lo, hi}
            for r in h.rooms:
                if abs((r.y0 if axis == "h" else r.x0) - c) > 1e-4 and abs((r.y1 if axis == "h" else r.x1) - c) > 1e-4:
                    continue                                # only rooms along this wall split it
                for v in ((r.x0, r.x1) if axis == "h" else (r.y0, r.y1)):
                    if lo < v < hi:
                        cuts.add(v)
            ops = [o for o in h.openings if o.axis == axis and abs(o.c - c) < 1e-4]
            for o in ops:
                cuts.update(v for v in (o.a0, o.a1) if lo < v < hi)   # only openings in this run of wall
            pts = sorted(cuts)
            for a, b in zip(pts, pts[1:]):
                if b - a < 1e-4:
                    continue
                m = (a + b) / 2
                ra = h.at(*((m, c - 0.05) if axis == "h" else (c - 0.05, m)))    # north / west side
                rb = h.at(*((m, c + 0.05) if axis == "h" else (c + 0.05, m)))    # south / east side
                if not ra and not rb:
                    continue
                if ra and rb and (ra is rb or frozenset((ra.name, rb.name)) in h.open):
                    continue                                # inside one room, or an open plan: no wall
                opening = next((o for o in ops if o.a0 <= a + 1e-6 and b <= o.a1 + 1e-6), None)
                wall_piece(h, axis, c, a, b, ra, rb, opening, ext_layer, ext_rgb, trim_rgb)


def wall_piece(h: House, axis: str, c: float, a: float, b: float, ra, rb, o: Opening | None,
               ext_layer: str, ext_rgb: str, trim_rgb: str) -> None:
    outside = ra is None or rb is None
    t = EXT_T if outside else INT_T
    layer, rgb = (ext_layer, ext_rgb) if outside else ("plain", (ra or rb).wall_rgb)
    bands = [(0.0, WALL_H)]
    if o:
        bands = [(o.head, WALL_H)] + ([(0.0, o.sill)] if o.sill > 0 else [])
    for y0, y1 in bands:
        if y1 - y0 < 1e-3:
            continue
        box = (h.gx(a), y0, h.gz(c) - t / 2, h.gx(b), y1, h.gz(c) + t / 2) if axis == "h" else \
              (h.gx(c) - t / 2, y0, h.gz(a), h.gx(c) + t / 2, y1, h.gz(b))
        h.indoor = not outside
        emit(h, "S", layer, rgb, *box)
        h.indoor = True
        if outside and getattr(h, "lap", False):     # horizontal lap boards on the outside face
            sgn = -1 if ra is None else 1
            side = (0 if sgn < 0 else 1) if axis == "h" else (2 if sgn < 0 else 3)
            lo, hi = (h.gx(a), h.gx(b)) if axis == "h" else (h.gz(a), h.gz(b))
            cc = (h.gz(c) if axis == "h" else h.gx(c)) + sgn * (t / 2 + 0.006)
            h.indoor = False
            emit(h, "X", side, rgb, lo, hi, cc, y0, y1)
            h.indoor = True
        # paint each room's side of the wall in that room's colour
        for room, sgn in ((ra, -1), (rb, 1)):
            if not room:
                continue
            side = (0 if sgn < 0 else 1) if axis == "h" else (2 if sgn < 0 else 3)
            cc = (h.gz(c) if axis == "h" else h.gx(c)) + sgn * (t / 2 + 0.006)
            lo, hi = (h.gx(a), h.gx(b)) if axis == "h" else (h.gz(a), h.gz(b))
            emit(h, "F", "G", side, "plain", room.wall_rgb, lo, hi, cc, max(y0, FLOOR_Y), y1)
    h.indoor = False
    if not o:
        return
    lo, hi = (h.gx(a), h.gx(b)) if axis == "h" else (h.gz(a), h.gz(b))
    cc = h.gz(c) if axis == "h" else h.gx(c)
    if o.kind == "window":
        side = 1 if axis == "h" else 3
        emit(h, "W", side, lo, hi, cc, o.sill, o.head)
        # sill and frame
        frame = 0.05
        if axis == "h":
            emit(h, "B", "plain", trim_rgb, lo - frame, o.sill - 0.04, cc - t / 2 - 0.04, hi + frame, o.sill, cc + t / 2 + 0.04)
            emit(h, "B", "plain", trim_rgb, lo - frame, o.head, cc - t / 2 - 0.01, hi + frame, o.head + 0.05, cc + t / 2 + 0.01)
            emit(h, "B", "plain", trim_rgb, lo - frame, o.sill, cc - 0.02, lo, o.head, cc + 0.02)
            emit(h, "B", "plain", trim_rgb, hi, o.sill, cc - 0.02, hi + frame, o.head, cc + 0.02)
            emit(h, "B", "plain", trim_rgb, (lo + hi) / 2 - 0.02, o.sill, cc - 0.02, (lo + hi) / 2 + 0.02, o.head, cc + 0.02)
        else:
            emit(h, "B", "plain", trim_rgb, cc - t / 2 - 0.04, o.sill - 0.04, lo - frame, cc + t / 2 + 0.04, o.sill, hi + frame)
            emit(h, "B", "plain", trim_rgb, cc - t / 2 - 0.01, o.head, lo - frame, cc + t / 2 + 0.01, o.head + 0.05, hi + frame)
            emit(h, "B", "plain", trim_rgb, cc - 0.02, o.sill, lo - frame, cc + 0.02, o.head, lo)
            emit(h, "B", "plain", trim_rgb, cc - 0.02, o.sill, hi, cc + 0.02, o.head, hi + frame)
            emit(h, "B", "plain", trim_rgb, cc - 0.02, o.sill, (lo + hi) / 2 - 0.02, cc + 0.02, o.head, (lo + hi) / 2 + 0.02)
        if o.blinds is not None:
            inside = ra if rb is None else rb
            sgn = 1 if inside is rb else -1
            room_name = (inside or ra or rb).name
            dev = dict(o.blinds, kind="blinds", room=room_name)
            dev["_box"] = (lo, hi, cc + sgn * (t / 2 + 0.05), o.sill, o.head, axis)
            h.openings_blinds = getattr(h, "openings_blinds", []) + [dev]
    elif o.device:
        o.device["_box"] = (lo, hi, cc, 0.0, o.head, axis, 1 if rb is None else -1)
        h.door_devices = getattr(h, "door_devices", []) + [o.device]
    # trim around doorways
    if o.kind != "window" and o.kind != "arch":
        if axis == "h":
            emit(h, "B", "plain", trim_rgb, lo - 0.06, FLOOR_Y, cc - t / 2 - 0.015, lo, o.head + 0.06, cc + t / 2 + 0.015)
            emit(h, "B", "plain", trim_rgb, hi, FLOOR_Y, cc - t / 2 - 0.015, hi + 0.06, o.head + 0.06, cc + t / 2 + 0.015)
            emit(h, "B", "plain", trim_rgb, lo, o.head, cc - t / 2 - 0.015, hi, o.head + 0.06, cc + t / 2 + 0.015)
        else:
            emit(h, "B", "plain", trim_rgb, cc - t / 2 - 0.015, FLOOR_Y, lo - 0.06, cc + t / 2 + 0.015, o.head + 0.06, lo)
            emit(h, "B", "plain", trim_rgb, cc - t / 2 - 0.015, FLOOR_Y, hi, cc + t / 2 + 0.015, o.head + 0.06, hi + 0.06)
            emit(h, "B", "plain", trim_rgb, cc - t / 2 - 0.015, o.head, lo, cc + t / 2 + 0.015, o.head + 0.06, hi)


def roof(h: House, rgb: str, pitch: float) -> None:
    """One gable per band of the footprint: rows of rooms that span the same x range."""
    ys = sorted({r.y0 for r in h.rooms} | {r.y1 for r in h.rooms})
    bands: list[list[float]] = []
    for a, b in zip(ys, ys[1:]):
        xs = merge([(r.x0, r.x1) for r in h.rooms if r.y0 < (a + b) / 2 < r.y1])
        for x0, x1 in xs:
            if bands and abs(bands[-1][0] - x0) < 1e-6 and abs(bands[-1][1] - x1) < 1e-6 and abs(bands[-1][3] - a) < 1e-6:
                bands[-1][3] = b
            else:
                bands.append([x0, x1, a, b])
    over = 0.45
    for x0, x1, y0, y1 in bands:
        w, d = x1 - x0, y1 - y0
        along_x = w >= d
        rise = (d if along_x else w) * 0.5 * pitch
        emit(h, "G", "shingle", rgb, 1 if along_x else 0, h.gx(x0) - over, h.gx(x1) + over, h.gz(y0) - over, h.gz(y1) + over,
             WALL_H, round(rise, 3))


def yard(h: House, y: dict, s: float, hx0: float, hx1: float, hy0: float, hy1: float) -> None:
    lw, ld = h.lot_w, h.lot_d
    emit(h, "Q", "F", "grass", hexrgb(y.get("lawn"), "6f8f4e"), 0.0, -ld, lw, 0.0, 0.104)
    fence = y.get("fence")
    if fence:
        rgb = hexrgb(fence.get("color"), "c8b08a")
        fh = float(fence.get("height", 6)) * s
        west_y = float(fence.get("west_at", (hy0 + hy1) / 2 / s)) * s
        east_y = float(fence.get("east_at", (hy0 + hy1) / 2 / s)) * s
        gates = [g.upper() for g in fence.get("gates", ["W"])]
        back = -ld + 0.3
        fence_run(h, rgb, fh, (0.15, back), (lw - 0.15, back))
        fence_run(h, rgb, fh, (0.15, back), (0.15, h.gz(west_y)))
        fence_run(h, rgb, fh, (lw - 0.15, back), (lw - 0.15, h.gz(east_y)))
        for side, py, x_house in (("W", west_y, hx0), ("E", east_y, hx1)):
            z = h.gz(py)
            xa, xb = (0.15, h.gx(x_house)) if side == "W" else (h.gx(x_house), lw - 0.15)
            if side in gates and xb - xa > 1.6:
                g0 = xa + (xb - xa) / 2 - 0.55
                fence_run(h, rgb, fh, (xa, z), (g0, z))
                fence_run(h, rgb, fh, (g0 + 1.1, z), (xb, z))
                emit(h, "B", "plain", rgb, g0 + 1.05, 0.1, z, g0 + 1.1, fh - 0.05, z + 1.05)   # the gate, swung open
            else:
                fence_run(h, rgb, fh, (xa, z), (xb, z))
    for item in y.get("items") or []:
        yard_item(h, item, s)


def fence_run(h: House, rgb: str, fh: float, a: tuple[float, float], b: tuple[float, float]) -> None:
    (x0, z0), (x1, z1) = a, b
    if abs(x1 - x0) < 1e-3 and abs(z1 - z0) < 1e-3:
        return
    if abs(z1 - z0) < 1e-3:
        lo, hi = sorted((x0, x1))
        emit(h, "S", "plain", rgb, lo, 0.1, z0 - 0.03, hi, fh, z0 + 0.03)
        x = lo
        while x <= hi + 1e-3:
            emit(h, "B", "plain", rgb, x - 0.06, 0.1, z0 - 0.06, x + 0.06, fh + 0.08, z0 + 0.06)
            x += 2.44
    else:
        lo, hi = sorted((z0, z1))
        emit(h, "S", "plain", rgb, x0 - 0.03, 0.1, lo, x0 + 0.03, fh, hi)
        z = lo
        while z <= hi + 1e-3:
            emit(h, "B", "plain", rgb, x0 - 0.06, 0.1, z - 0.06, x0 + 0.06, fh + 0.08, z + 0.06)
            z += 2.44


def yard_item(h: House, item: dict, s: float) -> None:
    kind = str(item.get("kind", "")).lower()
    x, y = float(item.get("x", 0)) * s, float(item.get("y", 0)) * s
    w, d = float(item.get("w", 0)) * s, float(item.get("d", 0)) * s
    X0, Z0, X1, Z1 = h.gx(x), h.gz(y), h.gx(x + w), h.gz(y + d)
    if kind in ("patio", "driveway", "walk"):
        emit(h, "Q", "F", "concrete", hexrgb(item.get("color"), "b4ada2" if kind != "walk" else "bdb6aa"), X0, Z0, X1, Z1, 0.112)
        if kind == "driveway" and item.get("car", True):
            emit(h, "P", "park", round(X0 + (X1 - X0) * 0.3, 3), round((Z0 + Z1) / 2, 3), 3.1416)
    elif kind == "garden":
        emit(h, "Q", "F", "gravel", hexrgb(item.get("color"), "5a4030"), X0, Z0, X1, Z1, 0.113)
        n = max(3, int((X1 - X0) * (Z1 - Z0) / 3))
        for i in range(n):
            u, v = ((i * 0.618) % 1), ((i * 0.381 + 0.17) % 1)
            px, pz = X0 + 0.4 + u * (X1 - X0 - 0.8), Z0 + 0.4 + v * (Z1 - Z0 - 0.8)
            r = 0.18 + 0.12 * ((i * 7) % 3)
            emit(h, "B", "leaf", ["4f7a3a", "6a8f3e", "3f6a34"][i % 3], px - r, 0.1, pz - r, px + r, 0.25 + r * 1.6, pz + r)
            if i % 3 == 0:
                emit(h, "B", "plain", ["d8443a", "e8c040", "c86ad0"][i % 3 // 1 % 3], px - 0.08, 0.25 + r * 1.6, pz - 0.08,
                     px + 0.08, 0.33 + r * 1.6, pz + 0.08)
    elif kind == "tree":
        emit(h, "T", X0, Z0, float(item.get("height", 40)) * s, 1 if str(item.get("species", "oak")).lower() != "pine" else 0)
    elif kind == "shed":
        rgb = hexrgb(item.get("color"), "a9b0ae")
        hh = float(item.get("height", 7)) * s
        emit(h, "S", "metal", rgb, X0, 0.1, Z0, X1, hh, Z1)
        emit(h, "G", "metal", rgb, 0 if w <= d else 1, X0 - 0.1, X1 + 0.1, Z0 - 0.1, Z1 + 0.1, hh, round(min(w, d) * 0.18, 3))
        door = item.get("door", "S").upper()
        cx, cz = (X0 + X1) / 2, (Z0 + Z1) / 2
        if door in ("S", "N"):
            emit(h, "F", "S", 1 if door == "S" else 0, "metal", "7c8482", cx - 0.7, cx + 0.7, (Z1 if door == "S" else Z0) +
                 (0.01 if door == "S" else -0.01), 0.1, hh * 0.85)
        else:
            emit(h, "F", "S", 3 if door == "E" else 2, "metal", "7c8482", cz - 0.7, cz + 0.7, (X1 if door == "E" else X0) +
                 (0.01 if door == "E" else -0.01), 0.1, hh * 0.85)
    elif kind == "bins":
        along_z = str(item.get("facing", "S")).upper() in ("E", "W")     # lined up along a north-south fence
        for i, rgb in enumerate(item.get("colors") or ["2f3a33", "2f5aa0"]):
            col = pet_color(rgb, "333333")
            bx, bz = (X0, Z0 + i * 0.8) if along_z else (X0 + i * 0.75, Z0)
            ex, ez = (0.72, 0.62) if along_z else (0.62, 0.72)
            emit(h, "S", "plain", col, bx, 0.1, bz, bx + ex, 1.1, bz + ez)
            emit(h, "B", "plain", col, bx - 0.02, 1.1, bz - 0.02, bx + ex + 0.02, 1.15, bz + ez + 0.02)
            wx = bx + (ex if str(item.get("facing", "S")).upper() == "E" else 0) - 0.03 if along_z else bx + 0.1
            if along_z:      # the wheels, on the side away from the fence
                emit(h, "B", "plain", "1a1a1a", wx - 0.03, 0.1, bz + 0.05, wx + 0.03, 0.26, bz + 0.18)
                emit(h, "B", "plain", "1a1a1a", wx - 0.03, 0.1, bz + ez - 0.18, wx + 0.03, 0.26, bz + ez - 0.05)
    elif kind == "ac":
        X1, Z1 = X0 + 0.9, Z0 + 0.9
        emit(h, "Q", "F", "concrete", "a8a49c", X0 - 0.1, Z0 - 0.1, X1 + 0.1, Z1 + 0.1, 0.16)     # the pad
        emit(h, "S", "metal", hexrgb(item.get("color"), "b8bcbe"), X0, 0.16, Z0, X1, 0.95, Z1)
        emit(h, "B", "plain", "2a2c2e", X0 + 0.12, 0.95, Z0 + 0.12, X1 - 0.12, 0.97, Z1 - 0.12)        # the fan grille
        emit(h, "B", "plain", "5a5c5e", (X0 + X1) / 2 - 0.05, 0.97, (Z0 + Z1) / 2 - 0.05, (X0 + X1) / 2 + 0.05, 0.99,
             (Z0 + Z1) / 2 + 0.05)
    else:
        raise ConfigError(f"yard item kind must be patio, driveway, walk, garden, tree, shed, bins or ac, not {kind!r}")


def devices(h: House, items: list, s: float) -> None:
    out: list[dict] = []
    for d in items:
        kind = str(d.get("kind", "")).lower()
        if kind not in KINDS or kind in ("blinds", "door"):
            raise ConfigError(f"device kind must be one of {', '.join(sorted(KINDS - {'blinds', 'door'}))}, not {kind!r}"
                              " (blinds belong on a window, door sensors on a door)")
        out.append(dict(d, kind=kind))
    out += getattr(h, "openings_blinds", []) + getattr(h, "door_devices", [])
    for d in out:
        kind = d["kind"]
        entity = d.get("entity") or "-"
        if entity != "-" and ("." not in entity or any(c.isspace() for c in entity)):
            raise ConfigError(f"entity {entity!r} should look like light.kitchen")
        room = h.room(d["room"]) if d.get("room") else None
        name = clean(d.get("name") or (f"{room.name} {kind}" if room else kind))
        rid = room.index if room else -1
        cx, cy = ((room.x0 + room.x1) / 2, (room.y0 + room.y1) / 2) if room else (0.0, 0.0)
        spots = []
        if "at" in d and d["at"] and isinstance(d["at"][0], (list, tuple)):   # several fixtures on one switch
            spots = [(float(a[0]) * s, float(a[1]) * s) for a in d["at"]][:8]
            cx, cy = spots[0]
        elif "at" in d:
            cx, cy = float(d["at"][0]) * s, float(d["at"][1]) * s
        X, Z = h.gx(cx), h.gz(cy)
        yaw, a, b, c, y = 0.0, 0.0, 0.0, 0.0, WALL_H
        if kind in ("light", "fan"):
            if kind == "light" and room and "at" not in d and any(
                    o.get("kind") == "fan" and o.get("room") == d.get("room") for o in out):
                X = h.gx(room.x0 + (room.x1 - room.x0) * 0.25)     # beside the fan, not under it
            style = str(d.get("style", "flush")).lower()
            if kind == "light" and style not in ("flush", "pendant", "tube", "can"):
                raise ConfigError(f"light style must be flush, pendant, tube or can, not {style!r}")
            b = {"flush": 0.0, "pendant": 1.0, "tube": 2.0, "can": 3.0}.get(style, 0.0)
            if kind == "fan" and d.get("color"):
                c = float(int(hexrgb(d["color"], "6a4a30"), 16))      # the fan's colour, as a number
            y = WALL_H
        elif kind == "lamp":
            style = str(d.get("style", "table")).lower()
            if style not in ("table", "floor", "porch"):
                raise ConfigError(f"lamp style must be table, floor or porch, not {style!r}")
            b = {"table": 0.0, "floor": 1.0, "porch": 2.0}[style]
            y = {"table": FLOOR_Y + float(d.get("base", 2.0)) * s, "floor": FLOOR_Y, "porch": 2.0}[style]
            a = float(d.get("height", {"table": 1.5, "floor": 5.0, "porch": 1.0}[style])) * s
            yaw = facing(d.get("facing", "W")) if style == "porch" else 0.0
        elif kind == "fishtank":
            a, b, c = 0.508, 0.305, 0.254             # a 10 gallon tank: 20 x 12 x 10 in (w, h, d)
            if "base" in d:                           # on top of furniture: no stand of its own (depth < 0 says so)
                y, c = FLOOR_Y + float(d["base"]) * s, -c
            else:
                y = float(d.get("stand", 2.5)) * s + FLOOR_Y
            yaw = facing(d.get("facing", "S"))
        elif kind == "tv":
            size = float(d.get("size", 55)) * 0.0254
            a, b = size * 0.872, size * 0.49
            y = float(d.get("mount", 4.0)) * s
            yaw = facing(d.get("facing", "W"))
            if room and "at" not in d:
                side = {0.0: "S", 3.1416: "N", 1.5708: "W", -1.5708: "E"}.get(round(yaw, 4), "E")
                axis, cc, lo, hi = room_side(room, {"S": "N", "N": "S", "W": "E", "E": "W"}[side])
                mid = (lo + hi) / 2
                X, Z = (h.gx(mid), h.gz(cc)) if axis == "h" else (h.gx(cc), h.gz(mid))
                off = INT_T / 2 + 0.06
                X += off * math.sin(yaw)
                Z += off * math.cos(yaw)
        elif kind == "string_lights":
            w, dd = float(d.get("w", 10)) * s, float(d.get("d", 10)) * s
            X, Z = h.gx(cx), h.gz(cy)
            a, b, c = round(w, 3), round(dd, 3), float(d.get("height", 8)) * s
            y = 0.1
        elif kind == "xmas":
            y, a = FLOOR_Y + float(d.get("base", 2.8)) * s, float(d.get("height", 1.5)) * s
        elif kind == "blinds":
            lo, hi, cc, sill, head, axis = d["_box"]
            if axis == "h":
                X, Z, yaw = (lo + hi) / 2, cc, 0.0
            else:
                X, Z, yaw = cc, (lo + hi) / 2, 1.5708
            a, b, y = hi - lo + 0.1, head - sill + 0.08, head + 0.06
        elif kind == "door":
            lo, hi, cc, _, head, axis, outward = d["_box"]
            if axis == "h":
                X, Z, yaw = lo, cc, 0.0 if outward > 0 else 3.1416
            else:
                X, Z, yaw = cc, lo, 1.5708 if outward > 0 else -1.5708
            a, b, c, y = hi - lo, head, 1.0 if d.get("french") else 0.0, FLOOR_Y
        emit(h, "D", kind, round(X, 3), round(y, 3), round(Z, 3), round(yaw, 4), round(a, 3), round(b, 3), round(c, 3), rid,
             entity, name)
        for sx, sy in spots:                          # Y: one more fixture on the device just above
            emit(h, "Y", round(h.gx(sx), 3), round(y, 3), round(h.gz(sy), 3))


def facing(side: str) -> float:
    """The game's yaw for something whose front faces that compass side (+z is south)."""
    return {"S": 0.0, "N": 3.1416, "E": 1.5708, "W": -1.5708}[str(side).upper()]


def extras(h: House, home: dict, s: float) -> None:
    # the switch panel by each room's first doorway, the house link by the front door
    for r in h.rooms:
        best = None
        for o in h.openings:
            if o.kind == "window":
                continue
            for side in "NSWE":
                axis, c, lo, hi = room_side(r, side)
                if o.axis == axis and abs(o.c - c) < 1e-4 and lo - 1e-6 <= o.a0 and o.a1 <= hi + 1e-6:
                    best = best or (o, side)
        if not best:
            # an open room (no doorway of its own): the plate goes on its first real wall
            for side in "NSWE":
                axis, c, lo, hi = room_side(r, side)
                m = lo + 0.4
                far = h.at(*((m, c - 0.05) if axis == "h" else (c - 0.05, m)))
                if far is r:
                    far = h.at(*((m, c + 0.05) if axis == "h" else (c + 0.05, m)))
                if far is None or frozenset((r.name, far.name)) not in h.open:
                    best = (Opening(axis, c, lo, lo + 0.15, "plate", device={} if far is None else None), side)
                    break
        if not best:
            continue
        o, side = best
        inward = {"N": 1, "S": -1, "W": 1, "E": -1}[side]
        t = (EXT_T if o.device is not None else INT_T) / 2 + 0.02
        a = o.a1 + 0.25 if o.a1 + 0.3 < (r.x1 if o.axis == "h" else r.y1) else o.a0 - 0.25
        if o.axis == "h":
            X, Z, yaw = h.gx(a), h.gz(o.c) + inward * t, 0.0 if inward > 0 else 3.1416
        else:
            X, Z, yaw = h.gx(o.c) + inward * t, h.gz(a), 1.5708 if inward > 0 else -1.5708
        emit(h, "K", r.index, round(X, 3), 1.25, round(Z, 3), yaw)
        h.indoor = True
        plate(h, X, 1.25, Z, yaw, 0.08, 0.12, "f4f2ec")
        h.indoor = False
    front = home.get("front_door_room")
    link = next((o for o in h.openings if o.device and (not front or o.device["room"] == front)), None)
    if link:
        out_sgn = link.device["_box"][6]
        t = EXT_T / 2 + 0.02
        if link.axis == "h":
            X, Z, yaw = h.gx(link.a1) + 0.3, h.gz(link.c) - out_sgn * t, 0.0 if out_sgn < 0 else 3.1416
            sx, sz = h.gx((link.a0 + link.a1) / 2), h.gz(link.c) + out_sgn * 3.0
        else:
            X, Z, yaw = h.gx(link.c) - out_sgn * t, h.gz(link.a1) + 0.3, 1.5708 if out_sgn < 0 else -1.5708
            sx, sz = h.gx(link.c) + out_sgn * 3.0, h.gz((link.a0 + link.a1) / 2)
        emit(h, "P", "link", round(X, 3), 1.35, round(Z, 3), yaw)
        plate(h, X, 1.35, Z, yaw, 0.15, 0.22, "26282c")
        emit(h, "P", "spawn", round(sx, 3), round(sz, 3), yaw)
    office = home.get("laptop_room")
    if office:
        r = h.room(office)
        emit(h, "P", "desk", round(h.gx(r.x0) + 1.3, 3), round(h.gz(r.y0) + INT_T / 2, 3))
    cab = home.get("cabinet_room") or office
    if cab:
        r = h.room(cab)
        emit(h, "P", "cabinet", round(h.gx(r.x0) + INT_T / 2, 3), round(h.gz(r.y1) - 1.2, 3))
    if home.get("fish"):
        emit(h, "P", "fish", max(1, min(int(home["fish"]), 8)))
    pets = home.get("_pets")
    if pets is None:
        pets = [dict(home["dog"], kind="dog")] if home.get("dog") else (home.get("pets") if isinstance(home.get("pets"), list) else [])
    if len(pets) > MAX_PETS:
        h.warnings.append(f"only the first {MAX_PETS} pets come along; the list has {len(pets)}")
    for pet in pets[:MAX_PETS]:
        kind = str(pet.get("kind") or "dog").strip().lower()
        if kind not in PET_KINDS:
            raise ConfigError(f"pet {pet.get('name')!r}: kind must be dog or cat, not {kind!r}")
        color = pet_color(pet.get("color"), "161616" if kind == "dog" else "8a6a4a")
        patch = pet_color(pet.get("patch"), color)
        try:
            weight = float(pet.get("weight_lb") or (50 if kind == "dog" else 10))
        except (TypeError, ValueError):
            raise ConfigError(f"pet {pet.get('name')!r}: weight_lb should be a number of pounds") from None
        emit(h, "P", "pet", kind, color, patch, round(max(2.0, min(weight, 200.0)), 1),
             clean(pet.get("name") or f"the {kind}"))


def plate(h: House, x: float, y: float, z: float, yaw: float, w: float, hh: float, rgb: str) -> None:
    """A thin panel on a wall, facing yaw."""
    if abs(math.sin(yaw)) < 0.5:
        emit(h, "B", "plain", rgb, x - w / 2, y - hh / 2, z - 0.008, x + w / 2, y + hh / 2, z + 0.008)
    else:
        emit(h, "B", "plain", rgb, x - 0.008, y - hh / 2, z - w / 2, x + 0.008, y + hh / 2, z + w / 2)


# ---------------------------------------------------------------- entry points


def load(cfg: Path | None = None, cache: Path | None = None, prefer_cache: bool = False) -> tuple[dict, dict]:
    cfg = cfg or config_dir()
    cache = cache or DEFAULT_CACHE
    home_path = cfg / "home.json"
    if not home_path.is_file():
        raise FileNotFoundError(home_path)
    home = json.loads(home_path.read_text())
    ref = home.get("style")
    style = {}
    if ref:
        style = fetch_style(str(ref), cfg, cache)
    elif (cfg / "style.json").is_file():
        style = json.loads((cfg / "style.json").read_text())
    control, notes = fetch_control(home.get("control"), cfg, cache, prefer_cache)
    if control:
        apply_control(home, style, control, notes)
    home["_notes"] = notes
    home["_pets"] = resolve_pets(home, cfg, cache)
    return home, style


def compile_to(out: Path, cfg: Path | None = None, cache: Path | None = None) -> House:
    home, style = load(cfg, cache)
    house = compile_home(home, style)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text("\n".join(house.lines) + "\n")
    tmp.replace(out)
    return house


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, help="config folder (default: $OOP_CONFIG or ~/.config/outonparole)")
    ap.add_argument("--out", type=Path, help="write the compiled house here")
    args = ap.parse_args()
    cache = DEFAULT_CACHE
    try:
        if args.out:
            house = compile_to(args.out, args.config, cache)
        else:
            home, style = load(args.config, cache)
            house = compile_home(home, style)
    except FileNotFoundError as error:
        print(f"no home config at {error}. Copy examples/home.example.json there to start.", file=sys.stderr)
        return 2
    except (ConfigError, ValueError, KeyError) as error:
        print(f"home config: {error}", file=sys.stderr)
        return 1
    kinds: dict[str, int] = {}
    for line in house.lines:
        if line.startswith("D\t"):
            k = line.split("\t")[1]
            kinds[k] = kinds.get(k, 0) + 1
    linked = sum(1 for line in house.lines if line.startswith("D\t") and line.split("\t")[10] != "-")
    pets = [line.split("\t") for line in house.lines if line.startswith("P\tpet\t")]
    if pets:
        print("pets: " + ", ".join(f"{p[6]} ({p[2]})" for p in pets))
    for w in house.warnings:
        print(f"warning: {w}")
    print(f"{len(house.rooms)} rooms, lot {house.lot_w / FT:.0f} x {house.lot_d / FT:.0f} ft, "
          f"devices: {', '.join(f'{n} {k}' for k, n in sorted(kinds.items())) or 'none'} ({linked} linked to Home Assistant)")
    if args.out:
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
