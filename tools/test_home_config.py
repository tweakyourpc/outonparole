#!/usr/bin/env python3
"""Tests for the home compiler: pets lists, colours, doorways.   python3 -m pytest -q tools/test_home_config.py"""
from __future__ import annotations

import http.server
import json
import shutil
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import home_config as hc  # noqa: E402

SHEET_CSV = "Name,Kind,Colour,Markings,Weight\nRex,dog,black,white,60\nPip,cat,orange tabby,,9\n,,,,\n"
SCRIPT_JSON = json.dumps({"pets": [{"name": "Rex", "kind": "dog", "color": "black", "patch": "white", "weight_lb": "60"}]})


def house(tmp: Path, pets) -> Path:
    shutil.copy(HERE.parent / "examples" / "home.example.json", tmp / "home.json")
    shutil.copy(HERE.parent / "examples" / "style.example.json", tmp / "style.json")
    home = json.loads((tmp / "home.json").read_text())
    home.pop("dog", None)
    home["pets"] = pets
    (tmp / "home.json").write_text(json.dumps(home))
    return tmp


def pet_lines(h: hc.House) -> list[list[str]]:
    return [line.split("\t") for line in h.lines if line.startswith("P\tpet\t")]


def test_sheet_csv_with_loose_headers():
    pets = hc.parse_pets(SHEET_CSV)
    assert pets == [{"name": "Rex", "kind": "dog", "color": "black", "patch": "white", "weight_lb": "60"},
                    {"name": "Pip", "kind": "cat", "color": "orange tabby", "patch": "", "weight_lb": "9"}]


def test_apps_script_json():
    assert hc.parse_pets(SCRIPT_JSON)[0]["name"] == "Rex"
    assert hc.parse_pets(json.dumps([{"Name": "Rex", "Type": "dog"}])) == [{"name": "Rex", "kind": "dog"}]


def test_colour_words():
    assert hc.pet_color("black", "x") == "161616"
    assert hc.pet_color("#6B4428", "x") == "6b4428"
    assert hc.pet_color("light brown", "x") == "905b36"
    assert hc.pet_color("", "abcdef") == "abcdef"
    try:
        hc.pet_color("sparkly", "x")
        raise AssertionError("an unknown colour was accepted")
    except hc.ConfigError:
        pass


def test_pets_compile_from_a_local_csv():
    with tempfile.TemporaryDirectory() as t:
        cfg = house(Path(t), "pets.csv")
        (cfg / "pets.csv").write_text(SHEET_CSV)
        home, style = hc.load(cfg)
        lines = pet_lines(hc.compile_home(home, style))
        assert [(p[2], p[3], p[4], p[5], p[6]) for p in lines] == [("dog", "161616", "f2f1ec", "60", "Rex"),
                                                                     ("cat", "e08a3a", "e08a3a", "9", "Pip")]


def test_pets_from_a_url_are_cached_for_offline():
    body = {"text": SHEET_CSV}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            data = body["text"].encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/pub?output=csv"
    with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as c:
        cfg = house(Path(t), url)
        home, _ = hc.load(cfg, Path(c))
        assert [p["name"] for p in home["_pets"]] == ["Rex", "Pip"]
        server.shutdown()
        server.server_close()
        home, _ = hc.load(cfg, Path(c))                     # offline: the last copy
        assert [p["name"] for p in home["_pets"]] == ["Rex", "Pip"]


def test_a_web_page_instead_of_data_is_refused():
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            data = b"<!DOCTYPE html><html>sign in</html>"
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory() as t:
        cfg = house(Path(t), f"http://127.0.0.1:{server.server_address[1]}/edit")
        home, _ = hc.load(cfg, None)
        assert home["_pets"] == []
    server.shutdown()


def test_old_single_dog_still_works():
    with tempfile.TemporaryDirectory() as t:
        cfg = house(Path(t), None)
        home = json.loads((cfg / "home.json").read_text())
        home.pop("pets")
        home["dog"] = {"name": "Biscuit", "color": "#8a5a2a", "weight_lb": 45}
        (cfg / "home.json").write_text(json.dumps(home))
        home, style = hc.load(cfg)
        assert pet_lines(hc.compile_home(home, style))[0][6] == "Biscuit"


def test_example_house_doorways_are_clear():
    with tempfile.TemporaryDirectory() as t:
        cfg = house(Path(t), [])
        home, style = hc.load(cfg)
        assert hc.compile_home(home, style).warnings == []


# ---------------------------------------------------------------- the control sheet


def test_control_folder_overrides_home_and_style():
    with tempfile.TemporaryDirectory() as t:
        cfg = house(Path(t), [])
        shutil.copytree(HERE.parent / "examples" / "control", cfg / "control")
        home = json.loads((cfg / "home.json").read_text())
        home["control"] = "control"
        (cfg / "home.json").write_text(json.dumps(home))
        home, style = hc.load(cfg, Path(t) / "cache")
        assert style["exterior"] == "7d9a8c" and style["walls"]["Bedroom"] == "a4b2c7"
        assert home["fish"] == 6 and home["sync_on_start"] is False
        assert [p["name"] for p in home["_pets"]] == ["Biscuit", "Mittens"]
        living = next(d for d in home["devices"] if d["name"] == "Living room light")
        assert living["entity"] == "light.living_room"
        h = hc.compile_home(home, style)
        assert ["P", "fish", "6"] in [line.split("\t") for line in h.lines]
        assert not any("does not" in w for w in h.warnings)    # every room and device in the sheet exists


def test_control_refuses_keys_and_unknown_settings():
    home, style, notes = {"rooms": [], "devices": []}, {}, []
    hc.apply_control(home, style, {"settings": [{"key": "ha_token", "value": "abc"}, {"key": "colour_of_sky", "value": "x"},
                                                {"key": "roof", "value": "dark gray"}]}, notes)
    assert style == {"roof": "606060"}
    assert any("secrets.json" in n for n in notes) and any("colour_of_sky" in n for n in notes)


def test_sheet_tabs_need_their_headers(monkeypatch):
    """A missing tab comes back from Google as the first tab; it must not be read as another."""
    pets_csv = "name,kind\nRex,dog\n"
    monkeypatch.setattr(hc, "fetch_url", lambda url: pets_csv)
    with tempfile.TemporaryDirectory() as c:
        data, notes = hc.fetch_control("https://docs.google.com/spreadsheets/d/abc123/edit#gid=0", Path(c), Path(c))
    assert set(data) == {"pets"} and data["pets"][0]["name"] == "Rex"


def test_published_link_is_explained():
    with tempfile.TemporaryDirectory() as c:
        data, notes = hc.fetch_control("https://docs.google.com/spreadsheets/d/e/2PACX-x/pubhtml", Path(c), Path(c))
    assert data is None and "anyone with the link" in notes[0]


def test_apps_script_json_and_offline_copy():
    payload = json.dumps({"settings": [{"key": "fish", "value": "3"}], "pets": [{"name": "Rex", "kind": "dog"}]})

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload.encode())

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}/macros/s/x/exec"
    with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as c:
        cfg = house(Path(t), [])
        home = json.loads((cfg / "home.json").read_text())
        home["control"] = url
        (cfg / "home.json").write_text(json.dumps(home))
        home, _ = hc.load(cfg, Path(c))
        assert home["fish"] == 3 and home["_pets"][0]["name"] == "Rex"
        server.shutdown()
        server.server_close()
        home, _ = hc.load(cfg, Path(c))
        assert home["fish"] == 3 and any("last copy" in n for n in home["_notes"])


def test_bridge_allows_entities_linked_in_the_sheet():
    sys.path.insert(0, str(HERE))
    import home_bridge
    with tempfile.TemporaryDirectory() as t:
        cfg = house(Path(t), [])
        shutil.copytree(HERE.parent / "examples" / "control", cfg / "control")
        home = json.loads((cfg / "home.json").read_text())
        home["control"] = "control"
        (cfg / "home.json").write_text(json.dumps(home))
        hc.load(cfg)                                     # the launcher fetches and caches it first
        allowed = home_bridge.allowed_entities(home_bridge.load_home(cfg))
        assert "light.living_room" in allowed and "switch.porch" in allowed


def window_lines(h: hc.House) -> list[list[str]]:
    return [line.split("\t") for line in h.lines if line.startswith("W\t")]


def test_windows_tab_sets_count_and_sides():
    with tempfile.TemporaryDirectory() as t:
        cfg = house(Path(t), [])
        home, style = hc.load(cfg)
        before = len(window_lines(hc.compile_home(home, style)))
        notes: list[str] = []
        hc.apply_control(home, style, {"windows": [
            {"room": "Living Room", "side": "South", "count": "3", "width": "3", "blinds": "yes"},
            {"room": "Bedroom", "side": "N", "count": "0"},
            {"room": "Bedroom", "side": "e", "count": "2", "blinds": "no"},
        ]}, notes)
        assert notes == []
        h = hc.compile_home(home, style)
        living = [w for w in h.openings if w.kind == "window" and abs(w.c - 28 * hc.FT) < 1e-4 and w.a1 < 20 * hc.FT]
        assert len(living) == 3 - 1    # the front door takes the third spot on a 20 ft wall, and is reported
        assert any("cut into a door" in w for w in h.warnings)
        bedroom_e = [w for w in h.openings if w.kind == "window" and w.axis == "v" and abs(w.c - 38 * hc.FT) < 1e-4 and w.a1 < 14 * hc.FT]
        bedroom_n = [w for w in h.openings if w.kind == "window" and w.axis == "h" and abs(w.c - 0.0) < 1e-4 and w.a0 > 24 * hc.FT]
        assert len(bedroom_e) == 2 and bedroom_n == []
        blinds = [line for line in h.lines if line.startswith("D\tblinds")]
        assert len(blinds) == 2 and all("Living Room blinds S" in line for line in blinds)
        assert len(window_lines(h)) != before


def test_windows_on_an_inside_wall_are_reported():
    with tempfile.TemporaryDirectory() as t:
        cfg = house(Path(t), [])
        home, style = hc.load(cfg)
        hc.apply_control(home, style, {"windows": [{"room": "Hallway", "side": "W", "count": 1}]}, [])
        h = hc.compile_home(home, style)
        assert any("no outside wall on its W side" in w for w in h.warnings)


def test_bad_side_is_reported():
    notes: list[str] = []
    home = {"rooms": [{"name": "Den"}]}
    hc.apply_control(home, {}, {"windows": [{"room": "Den", "side": "up", "count": 1}]}, notes)
    assert "Den" in notes[0] and "N, E, S or W" in notes[0]


def test_sheet_tabs_ask_for_one_header_row(monkeypatch):
    seen = []
    monkeypatch.setattr(hc, "fetch_url", lambda url: seen.append(url) or "key,value\nfish,4\n")
    with tempfile.TemporaryDirectory() as c:
        hc.fetch_control("https://docs.google.com/spreadsheets/d/abc123/edit", Path(c), Path(c))
    assert seen and all("headers=1" in u for u in seen)


def test_sheet_script_knows_the_same_colours():
    """examples/control.gs paints and picks colours; its names must mean what the game means."""
    import re
    js = (HERE.parent / "examples" / "control.gs").read_text()
    block = js[js.index("const COLOURS = {"):js.index("};", js.index("const COLOURS = {"))]
    script = {k: v for k, v in re.findall(r"(\w+): '#([0-9a-f]{6})'", block)}
    assert script == hc.COLOR_NAMES
    assert hc.hexrgb("dark teak", "x") == "704e28"


def test_every_line_op_is_unique_to_its_meaning():
    """The header is H; nothing else may start with H (the game would take it for a header)."""
    with tempfile.TemporaryDirectory() as t:
        cfg = house(Path(t), [])
        home, style = hc.load(cfg)
        style["siding"] = "lap"
        lines = hc.compile_home(home, style).lines
    assert sum(1 for line in lines if line.startswith("H\t")) == 1
    assert any(line.startswith("X\t") for line in lines)
