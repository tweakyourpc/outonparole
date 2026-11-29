#!/usr/bin/env python3
"""The house link: connects the game's virtual house to Home Assistant and Jellyfin.

The game starts this with --game and talks to it in lines on stdin/stdout. It contacts
nothing until asked: Home Assistant only while the in-game "Sync with the real house"
switch is on, Jellyfin only when someone opens the TV's library.

Credentials stay in secrets.json in the config folder (mode 600, see tools/home_setup.py).
The Jellyfin key never reaches the game: the TV plays through a proxy on 127.0.0.1 that
adds it. Only entities named in home.json can be switched, and sensors never are.

game -> bridge                         bridge -> game
  sync on|off                            sync on              (home.json "sync_on_start")
  watch ENTITY                           status TEXT
  set ENTITY on|off|open|close           state ENTITY STATE [BRIGHTNESS|PERCENT]
  set ENTITY level 0..3                  media error TEXT
  media list [ID] | media play ID [SECONDS]   media begin TITLE / media item ID<TAB>dir|video<TAB>RESUME<TAB>NAME / media end
  media stop                                 tv play URL<TAB>START<TAB>TITLE | tv stop

    python3 tools/home_bridge.py --check     test the credentials without the game
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import http.server
import json
import os
import queue
import secrets as pysecrets
import socket
import ssl
import stat
import struct
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_config  # noqa: E402
from home_config import config_dir  # noqa: E402

CLIENT = "OutOnParole"
WRITABLE = {"light", "switch", "fan", "cover", "media_player", "input_boolean"}

out_lock = threading.Lock()


def say(*parts: str) -> None:
    line = " ".join(parts).replace("\n", " ")
    with out_lock:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()


def log(msg: str) -> None:
    sys.stderr.write(f"home bridge: {msg}\n")
    sys.stderr.flush()


# ---------------------------------------------------------------- config


def load_secrets(cfg: Path) -> dict:
    path = cfg / "secrets.json"
    if not path.is_file():
        return {}
    if os.name == "posix":
        mode = path.stat().st_mode
        if mode & (stat.S_IRWXG | stat.S_IRWXO):
            raise PermissionError(f"{path} can be read by other users; run: chmod 600 {path}")
    return json.loads(path.read_text())


def load_home(cfg: Path) -> dict:
    """home.json with the control sheet applied (its cached copy, which the launcher just fetched)."""
    try:
        home, _ = home_config.load(cfg, prefer_cache=True)
        return home
    except (OSError, ValueError, home_config.ConfigError):
        try:
            return json.loads((cfg / "home.json").read_text())
        except (OSError, ValueError):
            return {}


def allowed_entities(home: dict) -> set[str]:
    names = set()
    for d in home.get("devices") or []:
        if d.get("entity"):
            names.add(d["entity"])
    for room in home.get("rooms") or []:
        for w in room.get("windows") or [] if isinstance(room.get("windows"), list) else []:
            b = w.get("blinds")
            if isinstance(b, dict) and b.get("entity"):
                names.add(b["entity"])
    return {e for e in names if e.split(".")[0] in WRITABLE}


# ---------------------------------------------------------------- a small websocket client (RFC 6455)


class WebSocket:
    def __init__(self, url: str, timeout: float = 10):
        u = urllib.parse.urlsplit(url)
        secure = u.scheme == "wss"
        port = u.port or (443 if secure else 80)
        sock = socket.create_connection((u.hostname, port), timeout)
        if secure:
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET {u.path or '/'} HTTP/1.1\r\nHost: {u.hostname}:{port}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = sock.recv(4096)
            if not chunk:
                raise ConnectionError("closed during the handshake")
            head += chunk
        head, self.buf = head.split(b"\r\n\r\n", 1)
        lines = head.decode("latin-1").split("\r\n")
        if " 101 " not in lines[0] + " ":
            raise ConnectionError(f"websocket refused: {lines[0]}")
        accept = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        if not any(line.lower().startswith("sec-websocket-accept:") and line.split(":", 1)[1].strip() == accept for line in lines):
            raise ConnectionError("bad websocket accept")
        self.sock = sock
        self.wlock = threading.Lock()

    def _frame(self, op: int, data: bytes) -> None:
        n = len(data)
        head = bytes([0x80 | op])
        head += bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack(">H", n) if n < 65536 else \
            bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        body = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
        with self.wlock:
            self.sock.sendall(head + mask + body)

    def send(self, obj: dict) -> None:
        self._frame(1, json.dumps(obj).encode())

    def _read(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("connection closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def recv(self) -> dict:
        parts = []
        while True:
            b0, b1 = self._read(2)
            op, n = b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            mask = self._read(4) if b1 & 0x80 else b""
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
            if op == 8:
                raise ConnectionError("closed by the server")
            if op == 9:
                self._frame(10, data)
                continue
            if op == 10:
                continue
            parts.append(data)
            if b0 & 0x80:
                return json.loads(b"".join(parts).decode())

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


# ---------------------------------------------------------------- Home Assistant


class HomeAssistant:
    def __init__(self, url: str, token: str, allowed: set[str]):
        self.url, self.token, self.allowed = url.rstrip("/"), token, allowed
        self.watch: set[str] = set()
        self.ws: WebSocket | None = None
        self.on = False
        self.next_id = 10
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()

    def start(self) -> None:
        if self.on:
            return
        self.on = True
        self.stop_event.clear()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.on = False
        self.stop_event.set()
        if self.ws:
            self.ws.close()

    def report(self, s: dict) -> None:
        eid = s.get("entity_id")
        if eid not in self.watch:
            return
        attrs = s.get("attributes") or {}
        extra = ""
        if eid.startswith("light.") and attrs.get("brightness") is not None:
            extra = str(int(attrs["brightness"]))
        elif eid.startswith("fan.") and attrs.get("percentage") is not None:
            extra = str(int(attrs["percentage"]))
        say("state", eid, str(s.get("state", "unknown")).replace(" ", "_"), extra)

    def run(self) -> None:
        delay = 2.0
        while self.on and not self.stop_event.is_set():
            try:
                u = urllib.parse.urlsplit(self.url)
                ws = WebSocket(f"{'wss' if u.scheme == 'https' else 'ws'}://{u.netloc}{u.path.rstrip('/')}/api/websocket")
                hello = ws.recv()
                if hello.get("type") != "auth_required":
                    raise ConnectionError("not a Home Assistant websocket")
                ws.send({"type": "auth", "access_token": self.token})
                ok = ws.recv()
                if ok.get("type") != "auth_ok":
                    say("status", "Home Assistant refused the token. Run tools/home_setup.py again.")
                    self.on = False
                    return
                ws.sock.settimeout(None)
                self.ws = ws
                ws.send({"id": 1, "type": "get_states"})
                ws.send({"id": 2, "type": "subscribe_events", "event_type": "state_changed"})
                delay = 2.0
                while self.on:
                    msg = ws.recv()
                    if msg.get("id") == 1 and msg.get("type") == "result":
                        states = msg.get("result") or []
                        for s in states:
                            self.report(s)
                        seen = {s.get("entity_id") for s in states}
                        missing = sorted(self.watch - seen)
                        for eid in missing:
                            say("state", eid, "unavailable")
                        online = sum(1 for s in states if s.get("entity_id") in self.watch and s.get("state") not in ("unavailable", "unknown"))
                        say("status", f"Linked to Home Assistant. {online} of {len(self.watch)} switches online.")
                    elif msg.get("type") == "event":
                        data = (msg.get("event") or {}).get("data") or {}
                        if data.get("new_state"):
                            self.report(data["new_state"])
                    elif msg.get("type") == "result" and not msg.get("success", True):
                        err = (msg.get("error") or {}).get("message", "failed")
                        say("status", f"Home Assistant: {err}")
            except (OSError, ConnectionError, ValueError) as error:
                self.ws = None
                if not self.on:
                    return
                say("status", f"Can't reach Home Assistant ({type(error).__name__}). Retrying...")
                log(f"home assistant: {error}")
                self.stop_event.wait(delay)
                delay = min(delay * 2, 60)

    def set(self, entity: str, value: str, level: str | None = None) -> None:
        if not self.on or not self.ws:
            return
        if entity not in self.allowed:
            log(f"refused to switch {entity}: it is not a device in home.json")
            return
        dom = entity.split(".")[0]
        data: dict = {}
        if dom == "cover":
            service = "close_cover" if value in ("close", "on") else "open_cover"
        elif value == "level" and dom == "fan":
            n = max(0, min(3, int(level or 0)))
            if n == 0:
                service = "turn_off"
            else:
                service, data = "set_percentage", {"percentage": (33, 66, 100)[n - 1]}
        elif value == "level":
            service = "turn_on" if int(level or 0) > 0 else "turn_off"
        else:
            service = "turn_on" if value in ("on", "open") else "turn_off"
        self.next_id += 1
        self.ws.send({"id": self.next_id, "type": "call_service", "domain": dom, "service": service,
                      "service_data": data, "target": {"entity_id": entity}})


# ---------------------------------------------------------------- Jellyfin and the local proxy


class Jellyfin:
    def __init__(self, cfg: dict, opts: dict):
        self.url = str(cfg.get("url", "")).rstrip("/")
        self.key = str(cfg.get("api_key", ""))
        self.user_name = cfg.get("user")
        self.user_id: str | None = None
        self.opts = opts
        self.token = pysecrets.token_urlsafe(18)
        self.proxy_port = 0
        self.items: dict[str, dict] = {}
        self.mirrored: str | None = None
        self.mirror_started = False     # True when the game's TV is showing what the real TV started
        self.mirror_on = False

    def ready(self) -> bool:
        return bool(self.url and self.key)

    def get(self, path: str, params: dict | None = None):
        q = "?" + urllib.parse.urlencode(params) if params else ""
        req = urllib.request.Request(self.url + path + q, headers={"X-Emby-Token": self.key, "User-Agent": CLIENT})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode())

    def post(self, path: str, params: dict | None = None) -> None:
        q = "?" + urllib.parse.urlencode(params) if params else ""
        req = urllib.request.Request(self.url + path + q, data=b"", method="POST",
                                     headers={"X-Emby-Token": self.key, "User-Agent": CLIENT})
        urllib.request.urlopen(req, timeout=10).close()

    def user(self) -> str:
        if self.user_id:
            return self.user_id
        users = self.get("/Users")
        pick = next((u for u in users if self.user_name and u.get("Name", "").lower() == str(self.user_name).lower()), None)
        pick = pick or next((u for u in users if (u.get("Policy") or {}).get("IsAdministrator")), None) or (users[0] if users else None)
        if not pick:
            raise ValueError("Jellyfin has no users")
        self.user_id = pick["Id"]
        return self.user_id

    @staticmethod
    def title(it: dict) -> str:
        name = it.get("Name") or "Untitled"
        if it.get("Type") == "Episode":
            s, e = it.get("ParentIndexNumber"), it.get("IndexNumber")
            tag = f"S{s:02d}E{e:02d} " if isinstance(s, int) and isinstance(e, int) else ""
            name = f"{it.get('SeriesName', '')} {tag}{name}".strip()
        elif it.get("ProductionYear"):
            name = f"{name} ({it['ProductionYear']})"
        return name[:60].replace("\t", " ")

    PAGE = 60
    VIDEO = {"Movie", "Episode", "Video", "MusicVideo", "Trailer"}

    def emit(self, title: str, items: list, more: str | None = None) -> None:
        """media begin TITLE / media item ID<TAB>dir|video<TAB>RESUME_SECONDS<TAB>NAME ... / media end"""
        say("media", "begin", title.replace("\t", " ")[:60])
        for kind, iid, seconds, name in items:
            say("media", "item", f"{iid}\t{kind}\t{seconds:.0f}\t{name}")
        if more:
            say("media", "item", f"{more}\tdir\t0\tMore...")
        say("media", "end")

    def row(self, it: dict) -> tuple:
        self.items[it["Id"]] = it
        video = it.get("Type") in self.VIDEO or (not it.get("IsFolder") and it.get("MediaType") == "Video")
        resume = ((it.get("UserData") or {}).get("PlaybackPositionTicks") or 0) / 1e7 if video else 0
        return ("video" if video else "dir", it["Id"], resume, self.title(it))

    def page(self, title: str, params: dict, spec: str, start: int) -> None:
        uid = self.user()
        q = {"Fields": "RunTimeTicks,UserData", "EnableImages": "false", "SortBy": "SortName", "Limit": self.PAGE,
             "StartIndex": start, **params}
        data = self.get(f"/Users/{uid}/Items", q)
        rows = [self.row(it) for it in data.get("Items", [])]
        total = data.get("TotalRecordCount", len(rows))
        more = f"@page:{start + self.PAGE}:{spec}" if start + self.PAGE < total else None
        self.emit(title, rows, more)

    def list(self, spec: str = "", start: int = 0) -> None:
        """Browse: the top, Continue watching, Recently added, a library (by letter when big), a series, a season."""
        if not self.ready():
            say("media", "error", "Jellyfin is not set up. Run tools/home_setup.py.")
            self.emit("JELLYFIN", [])
            return
        try:
            uid = self.user()
            fields = {"Fields": "RunTimeTicks,UserData", "EnableImages": "false"}
            if spec.startswith("@page:"):
                _, n, rest = spec.split(":", 2)
                return self.list(rest, int(n))
            if not spec:
                views = self.get(f"/Users/{uid}/Views").get("Items", [])
                rows = [("dir", "@resume", 0, "Continue watching"), ("dir", "@latest", 0, "Recently added")]
                rows += [("dir", v["Id"], 0, v.get("Name", "Library")) for v in views
                         if v.get("CollectionType") in (None, "movies", "tvshows", "boxsets", "homevideos", "mixed", "musicvideos")]
                self.emit("JELLYFIN", rows)
            elif spec == "@resume":
                data = self.get(f"/Users/{uid}/Items/Resume", {"Limit": self.PAGE, "MediaTypes": "Video", **fields})
                self.emit("CONTINUE WATCHING", [self.row(it) for it in data.get("Items", [])])
            elif spec == "@latest":
                its = self.get(f"/Users/{uid}/Items/Latest", {"Limit": self.PAGE, "IncludeItemTypes": "Movie,Episode,Series", **fields})
                self.emit("RECENTLY ADDED", [self.row(it) for it in its])
            elif spec.startswith("@az:"):                      # @az:VIEW:TYPES:LETTER
                _, view, types, letter = spec.split(":", 3)
                q = {"ParentId": view, "Recursive": "true", "IncludeItemTypes": types}
                q.update({"NameLessThan": "A"} if letter == "#" else {"NameStartsWith": letter})
                self.page(f"{letter}", q, spec, start)
            else:
                it = self.items.get(spec) or self.get(f"/Users/{uid}/Items/{urllib.parse.quote(spec)}")
                self.items[spec] = it
                name = str(it.get("Name", "")).upper()
                kind = it.get("CollectionType")
                if it.get("Type") == "CollectionFolder" or kind in ("movies", "tvshows"):
                    types = {"movies": "Movie", "tvshows": "Series", "boxsets": "BoxSet"}.get(kind or "", "")
                    q = {"ParentId": spec, "Recursive": "true" if types else "false"}
                    if types:
                        q["IncludeItemTypes"] = types
                    total = self.get(f"/Users/{uid}/Items", {**q, "Limit": 0}).get("TotalRecordCount", 0)
                    if types and total > self.PAGE and start == 0:   # a big library: pick a letter first
                        letters = ["#"] + [chr(c) for c in range(65, 91)]
                        self.emit(name, [("dir", f"@az:{spec}:{types}:{L}", 0, L) for L in letters])
                    else:
                        self.page(name, q, spec, start)
                else:                                          # a series, a season, a box set or a folder
                    self.page(name, {"ParentId": spec, "SortBy": "ParentIndexNumber,IndexNumber,SortName"}, spec, start)
        except (OSError, ValueError, urllib.error.URLError) as error:
            log(f"jellyfin: {error}")
            say("media", "error", "Can't reach Jellyfin.")
            self.emit("JELLYFIN", [])

    def stream_url(self, item_id: str) -> str:
        self.serve()
        return f"http://127.0.0.1:{self.proxy_port}/{self.token}/{urllib.parse.quote(item_id)}"

    def play(self, item_id: str, start: float | None = None, real: object = None) -> None:
        it = self.items.get(item_id)
        if it is None:
            try:
                it = self.get(f"/Users/{self.user()}/Items/{urllib.parse.quote(item_id)}")
            except (OSError, ValueError, urllib.error.URLError):
                it = {"Id": item_id, "Name": "Jellyfin"}
        if start is None:
            ticks = ((it.get("UserData") or {}).get("PlaybackPositionTicks")) or 0
            start = ticks / 1e7
        say("tv", "play", f"{self.stream_url(item_id)}\t{start:.1f}\t{self.title(it)}\t{item_id}")
        if real:
            self.play_on_real_tv(item_id, start)

    def sessions(self) -> list:
        return self.get("/Sessions", {"ActiveWithinSeconds": 600})

    def real_session(self):
        want = str(self.opts.get("mirror_device") or "").lower()
        if not want:
            return None
        for s in self.sessions():
            if want in str(s.get("DeviceName", "")).lower() or want in str(s.get("Client", "")).lower():
                return s
        return None

    def play_on_real_tv(self, item_id: str, start: float) -> None:
        try:
            s = self.real_session()
            if not s or not s.get("SupportsRemoteControl"):
                say("status", "The real TV's Jellyfin app is not open, so it plays here only.")
                return
            self.post(f"/Sessions/{s['Id']}/Playing", {"playCommand": "PlayNow", "itemIds": item_id,
                                                         "startPositionTicks": int(start * 1e7)})
            self.mirrored = item_id
            self.mirror_started = False   # the game started this one: the real TV warming up must not stop it
        except (OSError, ValueError, urllib.error.URLError) as error:
            log(f"jellyfin remote: {error}")

    def mirror_loop(self, stop: threading.Event) -> None:
        """While synced, the game's TV follows what the real TV is playing."""
        while not stop.wait(4):
            try:
                s = self.real_session()
            except (OSError, ValueError, urllib.error.URLError):
                continue
            item = (s or {}).get("NowPlayingItem")
            paused = ((s or {}).get("PlayState") or {}).get("IsPaused")
            if item and not paused and item.get("Id") != self.mirrored:
                self.mirrored = item["Id"]
                self.mirror_started = True
                self.items[item["Id"]] = item
                pos = ((s.get("PlayState") or {}).get("PositionTicks") or 0) / 1e7
                self.play(item["Id"], pos + 1.5)
            elif not item and self.mirrored and self.mirror_started:
                self.mirrored = None
                say("tv", "stop")

    def serve(self) -> None:
        if self.proxy_port:
            return
        jf = self

        class Proxy(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                parts = self.path.strip("/").split("/")
                if len(parts) != 2 or not pysecrets.compare_digest(parts[0], jf.token):
                    self.send_error(404)
                    return
                item = urllib.parse.unquote(parts[1])
                headers = {"X-Emby-Token": jf.key, "User-Agent": CLIENT}
                if self.headers.get("Range"):
                    headers["Range"] = self.headers["Range"]
                req = urllib.request.Request(f"{jf.url}/Videos/{urllib.parse.quote(item)}/stream?static=true", headers=headers)
                try:
                    up = urllib.request.urlopen(req, timeout=20)
                except urllib.error.HTTPError as error:
                    self.send_error(error.code)
                    return
                except OSError:
                    self.send_error(502)
                    return
                with up:
                    self.send_response(up.status)
                    for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                        if up.headers.get(h):
                            self.send_header(h, up.headers[h])
                    self.end_headers()
                    try:
                        while True:
                            chunk = up.read(1 << 16)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
        server.daemon_threads = True
        self.proxy_port = server.server_address[1]
        threading.Thread(target=server.serve_forever, daemon=True).start()


# ---------------------------------------------------------------- main


def run_game(cfg: Path) -> int:
    home = load_home(cfg)
    try:
        sec = load_secrets(cfg)
    except (PermissionError, ValueError) as error:
        say("status", str(error)[:90])
        log(str(error))
        sec = {}
    ha_cfg = sec.get("home_assistant") or {}
    ha = HomeAssistant(ha_cfg.get("url", ""), ha_cfg.get("token", ""), allowed_entities(home)) if ha_cfg.get("token") else None
    jopts = home.get("jellyfin") or {}
    jf = Jellyfin(sec.get("jellyfin") or {}, jopts)
    mirror_stop = threading.Event()
    jobs: queue.Queue = queue.Queue()

    def worker():
        while True:
            fn, args = jobs.get()
            try:
                fn(*args)
            except Exception as error:  # a failed request must not take the link down
                log(f"{fn.__name__}: {error}")

    threading.Thread(target=worker, daemon=True).start()
    if home.get("sync_on_start"):
        say("sync", "on")
    synced = False
    for raw in sys.stdin:
        words = raw.strip().split(" ")
        cmd = words[0] if words else ""
        if cmd == "watch" and len(words) > 1 and ha:
            ha.watch.add(words[1])
        elif cmd == "sync":
            synced = len(words) > 1 and words[1] == "on"
            if synced:
                if not ha:
                    say("status", "No Home Assistant set up. Run tools/home_setup.py.")
                else:
                    ha.start()
                if jf.ready() and jopts.get("mirror_device"):
                    mirror_stop.clear()
                    threading.Thread(target=jf.mirror_loop, args=(mirror_stop,), daemon=True).start()
            else:
                if ha:
                    ha.stop()
                mirror_stop.set()
                jf.mirrored = None
        elif cmd == "set" and len(words) >= 3 and ha and synced:
            ha.set(words[1], words[2], words[3] if len(words) > 3 else None)
        elif cmd == "media" and len(words) >= 2:
            if words[1] == "list":
                jobs.put((jf.list, (words[2] if len(words) > 2 else "",)))
            elif words[1] == "play" and len(words) > 2:
                start = float(words[3]) if len(words) > 3 and words[3] != "-" else None    # seconds, or the saved spot
                jobs.put((jf.play, (words[2], start, synced and bool(jopts.get("play_on_real_tv")))))
            elif words[1] == "stop":
                jf.mirrored = None
    if ha:
        ha.stop()
    return 0


def check(cfg: Path) -> int:
    try:
        sec = load_secrets(cfg)
    except (PermissionError, ValueError) as error:
        print(error)
        return 1
    home = load_home(cfg)
    ok = True
    ha_cfg = sec.get("home_assistant") or {}
    if ha_cfg.get("token"):
        try:
            req = urllib.request.Request(ha_cfg["url"].rstrip("/") + "/api/states",
                                         headers={"Authorization": f"Bearer {ha_cfg['token']}", "User-Agent": CLIENT})
            with urllib.request.urlopen(req, timeout=10) as r:
                states = {s["entity_id"]: s["state"] for s in json.loads(r.read().decode())}
            wanted = [d.get("entity") for d in home.get("devices") or [] if d.get("entity")]
            for d in home.get("doors") or []:
                if isinstance(d, dict) and d.get("entity"):
                    wanted.append(d["entity"])
            print(f"Home Assistant: connected, {len(states)} entities")
            for e in wanted:
                print(f"  {e:52} {states.get(e, 'NOT FOUND')}")
        except (OSError, ValueError, KeyError, urllib.error.URLError) as error:
            print(f"Home Assistant: {error}")
            ok = False
    else:
        print("Home Assistant: not set up")
    jf = Jellyfin(sec.get("jellyfin") or {}, home.get("jellyfin") or {})
    if jf.ready():
        try:
            jf.user()
            n = jf.get(f"/Users/{jf.user_id}/Items", {"IncludeItemTypes": "Movie", "Recursive": "true", "Limit": 1}).get("TotalRecordCount")
            print(f"Jellyfin: connected, {n} movies")
        except (OSError, ValueError, urllib.error.URLError) as error:
            print(f"Jellyfin: {error}")
            ok = False
    else:
        print("Jellyfin: not set up")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", action="store_true", help="talk to the game on stdin/stdout")
    ap.add_argument("--check", action="store_true", help="test the connections and list the linked switches")
    ap.add_argument("--config", type=Path, help="config folder (default: $OOP_CONFIG or ~/.config/outonparole)")
    args = ap.parse_args()
    cfg = args.config or config_dir()
    if args.game:
        return run_game(cfg)
    return check(cfg)


if __name__ == "__main__":
    sys.exit(main())
