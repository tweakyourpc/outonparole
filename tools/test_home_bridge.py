#!/usr/bin/env python3
"""Tests for the house link against fake Home Assistant and Jellyfin servers.

    python3 -m pytest -q tools/test_home_bridge.py
    python3 tools/test_home_bridge.py --serve DIR [VIDEO]   run the fakes and write a config to DIR,
                                                             for trying the game against them
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOKEN = "test-token"
KEY = "test-jellyfin-key"


# ---------------------------------------------------------------- fake Home Assistant


class FakeHA:
    def __init__(self):
        self.states = {
            "light.kitchen": {"state": "on", "attributes": {"brightness": 128}},
            "switch.aquarium": {"state": "off", "attributes": {}},
            "fan.living_room": {"state": "on", "attributes": {"percentage": 66}},
            "binary_sensor.back_door": {"state": "off", "attributes": {}},
            "light.offline": {"state": "unavailable", "attributes": {}},
        }
        self.calls: list[dict] = []
        self.clients: list = []
        ha = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                sock = self.request
                head = b""
                while b"\r\n\r\n" not in head:
                    head += sock.recv(4096)
                key = next(line.split(":", 1)[1].strip() for line in head.decode().split("\r\n")
                           if line.lower().startswith("sec-websocket-key"))
                accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
                sock.sendall(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                             f"Sec-WebSocket-Accept: {accept}\r\n\r\n".encode())
                lock = threading.Lock()

                def send(obj):
                    data = json.dumps(obj).encode()
                    n = len(data)
                    hdr = bytes([0x81]) + (bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n) if n < 65536
                                           else bytes([127]) + struct.pack(">Q", n))
                    with lock:
                        sock.sendall(hdr + data)

                buf = b""

                def read(n):
                    nonlocal buf
                    while len(buf) < n:
                        c = sock.recv(65536)
                        if not c:
                            raise ConnectionError
                        buf += c
                    out, buf = buf[:n], buf[n:]
                    return out

                def recv():
                    b0, b1 = read(2)
                    n = b1 & 0x7F
                    if n == 126:
                        n = struct.unpack(">H", read(2))[0]
                    elif n == 127:
                        n = struct.unpack(">Q", read(8))[0]
                    mask = read(4)
                    data = bytes(b ^ mask[i & 3] for i, b in enumerate(read(n)))
                    return json.loads(data)

                send({"type": "auth_required"})
                try:
                    msg = recv()
                    if msg.get("access_token") != TOKEN:
                        send({"type": "auth_invalid"})
                        return
                    send({"type": "auth_ok"})
                    ha.clients.append(send)
                    while True:
                        msg = recv()
                        if msg["type"] == "get_states":
                            send({"id": msg["id"], "type": "result", "success": True,
                                  "result": [{"entity_id": e, **s} for e, s in ha.states.items()]})
                        elif msg["type"] == "subscribe_events":
                            send({"id": msg["id"], "type": "result", "success": True, "result": None})
                        elif msg["type"] == "call_service":
                            ha.calls.append(msg)
                            send({"id": msg["id"], "type": "result", "success": True, "result": None})
                            ent = msg["target"]["entity_id"]
                            new = "on" if msg["service"] in ("turn_on", "set_percentage") else \
                                "closed" if msg["service"] == "close_cover" else "open" if msg["service"] == "open_cover" else "off"
                            attrs = {"percentage": msg["service_data"].get("percentage")} if msg["service"] == "set_percentage" else {}
                            ha.states[ent] = {"state": new, "attributes": attrs}
                            ha.event(ent)
                except (ConnectionError, OSError, ValueError):
                    pass

        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def event(self, ent: str) -> None:
        msg = {"id": 2, "type": "event", "event": {"event_type": "state_changed",
                                                     "data": {"entity_id": ent, "new_state": {"entity_id": ent, **self.states[ent]}}}}
        for send in list(self.clients):
            try:
                send(msg)
            except OSError:
                self.clients.remove(send)

    def flip(self, ent: str, state: str) -> None:
        self.states[ent] = {"state": state, "attributes": {}}
        self.event(ent)


# ---------------------------------------------------------------- fake Jellyfin


class FakeJellyfin:
    def __init__(self, video: bytes):
        self.sessions: list = []
        self.commands: list = []
        jf = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, obj):
                data = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.headers.get("X-Emby-Token") != KEY:
                    self.send_error(401)
                    return
                path = self.path.split("?")[0]
                query = dict(urllib.parse.parse_qsl(self.path.split("?", 1)[1])) if "?" in self.path else {}
                m1 = {"Id": "m1", "Name": "Test Movie", "Type": "Movie", "ProductionYear": 1999}
                m2 = {"Id": "m2", "Name": "Halfway", "Type": "Movie", "ProductionYear": 2020,
                      "UserData": {"PlaybackPositionTicks": 720 * 10**7}}
                if path == "/Users":
                    self.reply([{"Id": "u1", "Name": "player", "Policy": {"IsAdministrator": True}}])
                elif path == "/Users/u1/Views":
                    self.reply({"Items": [{"Id": "v1", "Name": "Movies", "CollectionType": "movies", "Type": "CollectionFolder"}]})
                elif path.endswith("/Items/Resume"):
                    self.reply({"Items": [m2]})
                elif path.endswith("/Items/Latest"):
                    self.reply([m1, m2])
                elif path == "/Users/u1/Items/v1":
                    self.reply({"Id": "v1", "Name": "Movies", "CollectionType": "movies", "Type": "CollectionFolder"})
                elif path in ("/Users/u1/Items/m1", "/Users/u1/Items/m2"):
                    self.reply(m1 if path.endswith("m1") else m2)
                elif path == "/Users/u1/Items":
                    items = [m1, m2]
                    self.reply({"Items": [] if query.get("Limit") == "0" else items, "TotalRecordCount": len(items)})
                elif path == "/Sessions":
                    self.reply(jf.sessions)
                elif path.startswith("/Videos/") and path.endswith("/stream"):
                    rng = self.headers.get("Range")
                    start = int(rng.split("=")[1].split("-")[0]) if rng else 0
                    body = video[start:]
                    self.send_response(206 if rng else 200)
                    self.send_header("Content-Type", "video/mp4")
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Length", str(len(body)))
                    if rng:
                        self.send_header("Content-Range", f"bytes {start}-{len(video) - 1}/{len(video)}")
                    self.end_headers()
                    try:
                        self.wfile.write(body)
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                else:
                    self.send_error(404)

            def do_POST(self):
                if self.headers.get("X-Emby-Token") != KEY:
                    self.send_error(401)
                    return
                jf.commands.append(self.path)
                self.send_response(204)
                self.end_headers()

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


# ---------------------------------------------------------------- helpers


def write_config(d: Path, ha_port: int, jf_port: int, play_on_real_tv: bool = False) -> None:
    d.mkdir(parents=True, exist_ok=True)
    home = {"devices": [
        {"kind": "light", "room": "Kitchen", "entity": "light.kitchen"},
        {"kind": "fishtank", "room": "Kitchen", "entity": "switch.aquarium"},
        {"kind": "fan", "room": "Kitchen", "entity": "fan.living_room"},
        {"kind": "light", "room": "Kitchen", "entity": "light.offline"},
    ], "doors": [{"room": "Kitchen", "side": "N", "entity": "binary_sensor.back_door"}],
        "jellyfin": {"mirror_device": "Fire TV", "play_on_real_tv": play_on_real_tv}}
    (d / "home.json").write_text(json.dumps(home))
    sec = d / "secrets.json"
    sec.write_text(json.dumps({"home_assistant": {"url": f"http://127.0.0.1:{ha_port}", "token": TOKEN},
                               "jellyfin": {"url": f"http://127.0.0.1:{jf_port}", "api_key": KEY}}))
    os.chmod(sec, 0o600)


class Bridge:
    def __init__(self, cfg: Path):
        self.p = subprocess.Popen([sys.executable, "-I", str(HERE / "home_bridge.py"), "--game", "--config", str(cfg)],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1)
        self.lines: list[str] = []
        threading.Thread(target=self.pump, daemon=True).start()

    def pump(self):
        for line in self.p.stdout:
            self.lines.append(line.rstrip("\n"))

    def send(self, line: str) -> None:
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def wait(self, pred, secs: float = 5) -> str:
        end = time.time() + secs
        while time.time() < end:
            for line in self.lines:
                if pred(line):
                    return line
            time.sleep(0.02)
        raise AssertionError(f"timed out; bridge said: {self.lines}; stderr: {self.p.stderr.read() if self.p.poll() is not None else ''}")

    def close(self):
        self.p.stdin.close()
        self.p.wait(5)


# ---------------------------------------------------------------- tests


def test_nothing_contacted_until_sync():
    ha = FakeHA()
    with tempfile.TemporaryDirectory() as t:
        write_config(Path(t), ha.port, 1)
        b = Bridge(Path(t))
        b.send("watch light.kitchen")
        b.send("set light.kitchen off")
        time.sleep(0.5)
        assert not ha.clients and not ha.calls
        b.close()


def test_two_way_sync():
    ha = FakeHA()
    with tempfile.TemporaryDirectory() as t:
        write_config(Path(t), ha.port, 1)
        b = Bridge(Path(t))
        for e in ("light.kitchen", "switch.aquarium", "fan.living_room", "binary_sensor.back_door", "light.offline"):
            b.send(f"watch {e}")
        b.send("sync on")
        assert b.wait(lambda s: s == "state light.kitchen on 128")
        assert b.wait(lambda s: s == "state fan.living_room on 66")
        assert b.wait(lambda s: s == "state light.offline unavailable ")
        assert b.wait(lambda s: s.startswith("status Linked to Home Assistant. 4 of 5"))
        # real -> game
        ha.flip("binary_sensor.back_door", "on")
        assert b.wait(lambda s: s == "state binary_sensor.back_door on ")
        # game -> real
        b.send("set switch.aquarium on")
        b.wait(lambda s: s == "state switch.aquarium on ")
        b.send("set fan.living_room level 3")
        b.wait(lambda s: s == "state fan.living_room on 100")
        b.send("set fan.living_room level 0")
        b.wait(lambda s: s == "state fan.living_room off ")
        services = [(c["domain"], c["service"], c["target"]["entity_id"], c["service_data"]) for c in ha.calls]
        assert services == [("switch", "turn_on", "switch.aquarium", {}),
                            ("fan", "set_percentage", "fan.living_room", {"percentage": 100}),
                            ("fan", "turn_off", "fan.living_room", {})]
        # sensors and unknown entities are never switched
        b.send("set binary_sensor.back_door off")
        b.send("set light.not_in_home_json on")
        time.sleep(0.4)
        assert len(ha.calls) == 3
        # the master switch off: no more writes
        b.send("sync off")
        time.sleep(0.2)
        b.send("set light.kitchen off")
        time.sleep(0.4)
        assert len(ha.calls) == 3
        b.close()


def test_bad_token_is_reported():
    ha = FakeHA()
    with tempfile.TemporaryDirectory() as t:
        write_config(Path(t), ha.port, 1)
        sec = Path(t) / "secrets.json"
        data = json.loads(sec.read_text())
        data["home_assistant"]["token"] = "wrong"
        sec.write_text(json.dumps(data))
        b = Bridge(Path(t))
        b.send("sync on")
        assert b.wait(lambda s: s.startswith("status Home Assistant refused the token"))
        b.close()


def test_readable_secrets_are_refused():
    with tempfile.TemporaryDirectory() as t:
        write_config(Path(t), 1, 1)
        os.chmod(Path(t) / "secrets.json", 0o644)
        b = Bridge(Path(t))
        assert b.wait(lambda s: s.startswith("status") and "chmod 600" in s)
        b.close()


def test_jellyfin_library_and_proxy():
    video = bytes(range(256)) * 64
    jf = FakeJellyfin(video)
    with tempfile.TemporaryDirectory() as t:
        write_config(Path(t), 1, jf.port)
        b = Bridge(Path(t))
        b.send("media list")                         # the top: continue watching, recently added, the libraries
        b.wait(lambda s: s == "media end")
        top = [s for s in b.lines if s.startswith("media item")]
        assert top == ["media item @resume\tdir\t0\tContinue watching", "media item @latest\tdir\t0\tRecently added",
                       "media item v1\tdir\t0\tMovies"]
        b.lines.clear()
        b.send("media list v1")                      # the whole library, not just the newest
        b.wait(lambda s: s == "media end")
        assert "media begin MOVIES" in b.lines
        assert [s for s in b.lines if s.startswith("media item")] == ["media item m1\tvideo\t0\tTest Movie (1999)",
                                                                      "media item m2\tvideo\t720\tHalfway (2020)"]
        b.lines.clear()
        b.send("media play m2")                      # no start: from the saved spot
        line = b.wait(lambda s: s.startswith("tv play "))
        url, start, title, item = line[len("tv play "):].split("\t")
        assert url.startswith("http://127.0.0.1:") and KEY not in url
        assert float(start) == 720.0 and title == "Halfway (2020)" and item == "m2"
        b.lines.clear()
        b.send("media play m2 0")                    # from the beginning
        line = b.wait(lambda s: s.startswith("tv play "))
        assert float(line.split("\t")[1]) == 0.0
        with urllib.request.urlopen(url) as r:
            assert r.read() == video
        req = urllib.request.Request(url, headers={"Range": "bytes=100-"})
        with urllib.request.urlopen(req) as r:
            assert r.status == 206 and r.read() == video[100:]
        bad = url.rsplit("/", 2)[0] + "/wrong/m2"
        try:
            urllib.request.urlopen(bad)
            raise AssertionError("the proxy served a request without its token")
        except urllib.error.HTTPError as error:
            assert error.code == 404
        b.close()


def test_real_tv_mirror_and_cast():
    ha = FakeHA()
    jf = FakeJellyfin(b"x" * 1000)
    with tempfile.TemporaryDirectory() as t:
        write_config(Path(t), ha.port, jf.port, play_on_real_tv=True)
        b = Bridge(Path(t))
        jf.sessions = [{"Id": "s1", "DeviceName": "Living room Fire TV", "SupportsRemoteControl": True,
                        "NowPlayingItem": {"Id": "m1", "Name": "Test Movie", "Type": "Movie"},
                        "PlayState": {"PositionTicks": 60 * 10**7, "IsPaused": False}}]
        b.send("sync on")
        line = b.wait(lambda s: s.startswith("tv play "), 8)
        assert line.split("\t")[1] == "61.5" and line.split("\t")[2] == "Test Movie"
        jf.sessions[0].pop("NowPlayingItem")
        b.wait(lambda s: s == "tv stop", 8)
        b.send("media play m2")
        b.wait(lambda s: s.startswith("tv play ") and "Halfway" in s, 5)
        time.sleep(5)                                   # a mirror poll while the real TV is still starting
        assert b.lines[-1].startswith("tv play ") and "Halfway" in b.lines[-1], b.lines
        assert any(c.startswith("/Sessions/s1/Playing") and "itemIds=m2" in c for c in jf.commands)
        b.close()


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--serve":
        video = Path(sys.argv[3]).read_bytes() if len(sys.argv) > 3 else b""
        ha, jf = FakeHA(), FakeJellyfin(video)
        write_config(Path(sys.argv[2]), ha.port, jf.port)
        print(f"fake Home Assistant on {ha.port}, fake Jellyfin on {jf.port}; config in {sys.argv[2]}", flush=True)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
    else:
        sys.exit(subprocess.call([sys.executable, "-m", "pytest", "-q", __file__]))
