#!/usr/bin/env python3
"""Set up the house link: where Home Assistant and Jellyfin are, and their keys.

Everything goes in the config folder ($OOP_CONFIG or ~/.config/outonparole), never in
the repository: secrets.json is written with mode 600 and the folder with mode 700.
Keys are typed without echo, or read from a file, and never printed.

    python3 tools/home_setup.py                 ask for everything
    python3 tools/home_setup.py --entities      list switchable Home Assistant devices by room
    python3 tools/home_setup.py --ha-url URL --ha-token-file FILE
    python3 tools/home_setup.py --jellyfin-url URL --jellyfin-key-file FILE

A token file holds just the key, or JSON with "access_token"/"token"/"api_key".
Make a Home Assistant token under your profile, Security, Long-lived access tokens,
and a Jellyfin key under Dashboard, API Keys. Name both "Out on Parole" so you can
revoke them on their own.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from home_config import config_dir  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TOOLS = Path(__file__).resolve().parent


def cmd(script: str, *args: str) -> str:
    """A command line that works from any folder."""
    return " ".join(["python3", str(TOOLS / script), *args])


def read_key(path: str) -> str:
    text = Path(path).expanduser().read_text().strip()
    if text.startswith("{"):
        data = json.loads(text)
        for k in ("access_token", "token", "api_key", "key"):
            if data.get(k):
                return str(data[k])
        raise SystemExit(f"{path}: no access_token, token or api_key in it")
    return text


def get(url: str, headers: dict) -> object:
    req = urllib.request.Request(url, headers={**headers, "User-Agent": "OutOnParole-setup"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def save(cfg: Path, secrets: dict) -> None:
    cfg.mkdir(parents=True, exist_ok=True)
    os.chmod(cfg, 0o700)
    path = cfg / "secrets.json"
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(secrets, f, indent=2)
    os.replace(tmp, path)
    os.chmod(path, 0o600)
    print(f"Saved {path} (only you can read it).")


def entities(ha: dict) -> None:
    head = {"Authorization": f"Bearer {ha['token']}", "Content-Type": "application/json"}
    states = get(ha["url"].rstrip("/") + "/api/states", head)
    tpl = '{% for s in states %}{{ s.entity_id }}|{{ area_name(s.entity_id) or "" }}\n{% endfor %}'
    req = urllib.request.Request(ha["url"].rstrip("/") + "/api/template", data=json.dumps({"template": tpl}).encode(),
                                 headers={**head, "User-Agent": "OutOnParole-setup"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            areas = dict(line.split("|", 1) for line in r.read().decode().splitlines() if "|" in line)
    except (OSError, urllib.error.URLError):
        areas = {}
    rows = []
    for s in states:
        eid = s["entity_id"]
        dom = eid.split(".")[0]
        if dom not in ("light", "switch", "fan", "cover", "media_player", "binary_sensor"):
            continue
        if dom == "binary_sensor" and (s.get("attributes") or {}).get("device_class") not in ("door", "window", "opening"):
            continue
        if dom == "switch" and any(w in eid for w in ("_led", "auto_update", "do_not_disturb", "shuffle", "repeat", "kids", "pre_release")):
            continue
        rows.append((areas.get(eid) or "(no room)", eid, s["state"], (s.get("attributes") or {}).get("friendly_name", "")))
    for area in sorted({r[0] for r in rows}):
        print(f"\n{area}")
        for _, eid, state, name in sorted(r for r in rows if r[0] == area):
            print(f"  {eid:52} {state:12} {name}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path)
    ap.add_argument("--ha-url")
    ap.add_argument("--ha-token-file")
    ap.add_argument("--jellyfin-url")
    ap.add_argument("--jellyfin-key-file")
    ap.add_argument("--jellyfin-user")
    ap.add_argument("--entities", action="store_true", help="list Home Assistant devices you can link, by room")
    ap.add_argument("--control", help="your control sheet: a Google Sheets or Apps Script address, a folder, or 'none'")
    args = ap.parse_args()
    cfg = args.config or config_dir()
    path = cfg / "secrets.json"
    secrets = json.loads(path.read_text()) if path.is_file() else {}

    if not (cfg / "home.json").is_file():
        cfg.mkdir(parents=True, exist_ok=True)
        os.chmod(cfg, 0o700)
        shutil.copy(ROOT / "examples" / "home.example.json", cfg / "home.json")
        print(f"Started {cfg / 'home.json'} from the example house. Edit it to match yours.")

    if args.control:
        home_path = cfg / "home.json"
        home = json.loads(home_path.read_text())
        if args.control.lower() == "none":
            home.pop("control", None)
        else:
            home["control"] = args.control
        home_path.write_text(json.dumps(home, indent=2) + "\n")
        print(f"Control sheet {'removed' if args.control.lower() == 'none' else 'set'} in {home_path}. "
              f"Check it with: {cmd('home_config.py')}")
        return 0

    if args.entities:
        ha = secrets.get("home_assistant")
        if not ha:
            print("Set up Home Assistant first.")
            return 1
        entities(ha)
        return 0

    interactive = not any((args.ha_url, args.ha_token_file, args.jellyfin_url, args.jellyfin_key_file))
    ha = dict(secrets.get("home_assistant") or {})
    if args.ha_url or args.ha_token_file or interactive:
        url = args.ha_url or (input(f"Home Assistant URL [{ha.get('url', 'http://homeassistant.local:8123')}]: ").strip()
                              if interactive else "") or ha.get("url") or "http://homeassistant.local:8123"
        token = read_key(args.ha_token_file) if args.ha_token_file else \
            (getpass.getpass("Home Assistant long-lived token (Enter keeps the saved one): ").strip() if interactive else "")
        token = token or ha.get("token", "")
        if token:
            try:
                msg = get(url.rstrip("/") + "/api/", {"Authorization": f"Bearer {token}"})
                print(f"Home Assistant: {msg.get('message', 'connected')}")
                secrets["home_assistant"] = {"url": url.rstrip("/"), "token": token}
            except (OSError, ValueError, urllib.error.URLError) as error:
                print(f"Home Assistant did not accept that ({error}). Not saved.")
    jf = dict(secrets.get("jellyfin") or {})
    if args.jellyfin_url or args.jellyfin_key_file or interactive:
        url = args.jellyfin_url or (input(f"Jellyfin URL [{jf.get('url', 'http://jellyfin.local:8096')}] (blank to skip): ").strip()
                                    if interactive else "") or jf.get("url", "")
        key = read_key(args.jellyfin_key_file) if args.jellyfin_key_file else \
            (getpass.getpass("Jellyfin API key (Enter keeps the saved one): ").strip() if interactive and url else "")
        key = key or jf.get("api_key", "")
        if url and not key:
            print("Jellyfin skipped: no API key was entered and none is saved.\n"
                  "  Make one in Jellyfin: Dashboard, API Keys, + (name it Out on Parole), then run this again\n"
                  f"  and paste it at the key prompt, or: {cmd('home_setup.py', '--jellyfin-url', url, '--jellyfin-key-file', 'FILE')}")
        if url and key:
            try:
                users = get(url.rstrip("/") + "/Users", {"X-Emby-Token": key})
                print(f"Jellyfin: connected, {len(users)} users")
                entry = {"url": url.rstrip("/"), "api_key": key}
                if args.jellyfin_user or jf.get("user"):
                    entry["user"] = args.jellyfin_user or jf.get("user")
                secrets["jellyfin"] = entry
            except (OSError, ValueError, urllib.error.URLError) as error:
                print(f"Jellyfin did not accept that ({error}). Not saved.")
    if secrets:
        save(cfg, secrets)
    print(f"Next: {cmd('home_bridge.py', '--check')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
