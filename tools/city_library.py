"""Download bounded OSM districts once; launch the native game entirely offline."""
from __future__ import annotations

import hashlib
from datetime import datetime, time, timezone, timedelta
import json
import math
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import urllib.parse
import urllib.request
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from osm_city_pack import pack

ROOT = Path(__file__).resolve().parents[1]
USER_AGENT = "OutOnParole-CityPicker/1.0 (local desktop game; OpenStreetMap district import)"
GEOCODER = os.environ.get("OOP_GEOCODER", "https://geocoding-api.open-meteo.com/v1/search")
OVERPASS = os.environ.get("OOP_OVERPASS", "https://maps.mail.ru/osm/tools/overpass/api/interpreter,https://overpass-api.de/api/interpreter,https://overpass.kumi.systems/api/interpreter").split(",")
PRESETS = [
    {"name": "Manhattan · Midtown", "latitude": 40.7521, "longitude": -73.9825, "timezone": "America/New_York"},
    {"name": "London · The City", "latitude": 51.5155, "longitude": -0.0840, "timezone": "Europe/London"},
    {"name": "Paris · Louvre", "latitude": 48.8635, "longitude": 2.3380, "timezone": "Europe/Paris"},
    {"name": "Chicago · The Loop", "latitude": 41.8806, "longitude": -87.6298, "timezone": "America/Chicago"},
    # Puente Hills Mall, City of Industry: the film's Twin Pines Mall; the district is centred on its south lot
    {"name": "Hill Valley · Twin Pines Mall", "latitude": 33.9918, "longitude": -117.9280, "timezone": "America/Los_Angeles"},
    {"name": "Tokyo · Shinjuku", "latitude": 35.6925, "longitude": 139.7045, "timezone": "Asia/Tokyo"},
]
ATTRIBUTION = "© OpenStreetMap contributors · ODbL. City search: Open-Meteo / GeoNames."


def library_path() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "outonparole/cities"


def request_json(url: str, data: bytes | None = None):
    request = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=65) as response:
        body = response.read(32 * 1024 * 1024 + 1)
    if len(body) > 32 * 1024 * 1024:
        raise ValueError("District response is too large. Choose another nearby location.")
    return json.loads(body)


def location(lat: float, lon: float) -> tuple[float, float]:
    lat, lon = float(lat), float(lon)
    if not math.isfinite(lat + lon) or not (-84 < lat < 84 and -179.8 < lon < 179.8):
        raise ValueError("Choose coordinates between 84°S and 84°N, away from the date line.")
    return lat, lon


def search(query: str, cache: Path) -> list[dict]:
    query = query.strip()
    try:
        lat, lon = query.split(",")
        lat, lon = location(float(lat), float(lon))
        return [{"name": f"{lat:.5f}, {lon:.5f}", "latitude": lat, "longitude": lon}]
    except (ValueError, TypeError):
        pass
    if len(query) < 2 or len(query) > 120:
        raise ValueError("Enter a city name or latitude, longitude.")
    key = hashlib.sha256(query.casefold().encode()).hexdigest()[:20]
    cached = cache / f"search-{key}.json"
    if cached.exists():
        return json.loads(cached.read_text())
    data = request_json(GEOCODER + "?" + urllib.parse.urlencode({"name": query, "count": 8, "language": "en", "format": "json"}))
    if data.get("error"):
        raise ValueError(data.get("reason") or "City search is unavailable. Saved cities still work offline.")
    results = []
    for row in data.get("results", []):
        lat, lon = location(row["latitude"], row["longitude"])
        name = ", ".join(dict.fromkeys(filter(None, (row["name"], row.get("admin1"), row.get("country")))))
        results.append({"name": name, "latitude": lat, "longitude": lon, "timezone": row.get("timezone")})
    cache.mkdir(parents=True, exist_ok=True)
    atomic_write(cached, json.dumps(results).encode())
    return results


def district_bounds(lat: float, lon: float) -> tuple[float, float, float, float]:
    lat, lon = location(lat, lon)
    dy = 600 / 111132
    dx = 600 / (111320 * math.cos(math.radians(lat)))
    return lat - dy, lon - dx, lat + dy, lon + dx


def cache_key(city: dict) -> str:
    lat, lon = location(city["latitude"], city["longitude"])
    return hashlib.sha256(f"district-v2:{lat:.6f},{lon:.6f}:1200".encode()).hexdigest()[:20]


def atomic_write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temporary = Path(out.name)
        try:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
            out.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def saved_cities(cache: Path) -> list[dict]:
    cities = [{"name": "Lower Manhattan", "path": str(ROOT / "assets/osm/manhattan.osmcity"),
               "latitude": 40.7128, "longitude": -74.006, "timezone": "America/New_York"}]
    for meta in sorted(cache.glob("city-*.json")):
        try:
            city = json.loads(meta.read_text())
            blob = cache / (meta.stem + ".osmcity")
            if blob.exists() and blob.read_bytes()[:4] == b"OPC1":
                cities.append({**city, "path": str(blob)})
        except (OSError, ValueError, TypeError):
            continue
    return cities


def download(city: dict, cache: Path, progress=lambda message: None) -> dict:
    key = cache_key(city)
    target = cache / f"city-{key}.osmcity"
    meta = target.with_suffix(".json")
    if target.exists() and meta.exists():
        return {**city, "path": str(target)}
    lat, lon = location(city["latitude"], city["longitude"])
    bounds = district_bounds(lat, lon)
    bbox = ",".join(f"{v:.7f}" for v in bounds)
    query = (f'[out:json][timeout:50];(way["building"]({bbox});way["highway"]({bbox});way["amenity"="parking"]({bbox});'
             f'node["highway"="traffic_signals"]({bbox}););out geom;')
    errors = []
    for endpoint in OVERPASS:
        progress("Downloading streets and footprints… this can take a minute.")
        try:
            data = request_json(endpoint.strip() + "?" + urllib.parse.urlencode({"data": query}))
            if data.get("remark"):
                raise ValueError("Map provider could not finish this district. Try again later.")
            progress("Drawing buildings and connecting roads…")
            blob, stats = pack(data, SimpleNamespace(center_lat=lat, center_lon=lon, bbox=bbox, max_points=96))
            if stats[3] == 0:
                raise ValueError("No drivable roads here. Try a nearby district or different coordinates.")
            atomic_write(target, blob)
            record = {**city, "bounds": bounds, "buildings": stats[2], "roads": stats[3], "attribution": ATTRIBUTION}
            atomic_write(meta, json.dumps(record, indent=2).encode())
            return {**record, "path": str(target)}
        except (OSError, ValueError) as error:
            errors.append(str(error))
    raise ValueError("Download failed; your saved cities are still available offline. " + errors[-1])


RADIO_HOSTS = os.environ.get("OOP_RADIO", "https://de1.api.radio-browser.info,https://fi1.api.radio-browser.info,https://nl1.api.radio-browser.info").split(",")
RADIO_RADIUS_KM = 150
RADIO_LIMIT = 12
RADIO_MAX_AGE = 7 * 24 * 3600


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres."""
    rad = math.pi / 180
    h = (math.sin((lat2 - lat1) * rad / 2) ** 2
         + math.cos(lat1 * rad) * math.cos(lat2 * rad) * math.sin((lon2 - lon1) * rad / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(h))


def select_stations(raw: list, lat: float, lon: float) -> list[tuple[str, float, str]]:
    """Nearest playable stations inside the radius: (name, km, url), one per name."""
    picked, names = [], set()
    candidates = []
    for s in raw if isinstance(raw, list) else []:
        try:
            url = str(s.get("url_resolved") or "")
            slat, slon = float(s["geo_lat"]), float(s["geo_long"])
        except (KeyError, TypeError, ValueError):
            continue
        if not url.startswith(("http://", "https://")) or ".m3u8" in url.lower() or not math.isfinite(slat + slon):
            continue
        name = unicodedata.normalize("NFKD", str(s.get("name") or "")).encode("ascii", "ignore").decode()
        name = " ".join(name.replace("\t", " ").split())[:40]
        if name:
            candidates.append((distance_km(lat, lon, slat, slon), name, url))
    for km, name, url in sorted(candidates):
        if km > RADIO_RADIUS_KM or len(picked) >= RADIO_LIMIT or name.lower() in names:
            continue
        names.add(name.lower())
        picked.append((name, km, url))
    return picked


def radio_stations(city: dict, cache: Path) -> Path | None:
    """Nearby Radio Browser stations as name<TAB>km<TAB>url, cached for a week; None if there are none."""
    if city.get("procedural"):
        city = {**city, "latitude": 40.7128, "longitude": -74.006}   # the procedural sky is sited in Manhattan
    if city.get("latitude") is None or city.get("longitude") is None:
        return None
    lat, lon = float(city["latitude"]), float(city["longitude"])
    key = hashlib.sha256(f"radio-v1:{lat:.1f},{lon:.1f}".encode()).hexdigest()[:20]
    path = cache / f"radio-{key}.tsv"
    try:
        if datetime.now().timestamp() - path.stat().st_mtime < RADIO_MAX_AGE:
            return path if path.stat().st_size else None
    except OSError:
        pass
    query = urllib.parse.urlencode({"geo_lat": lat, "geo_long": lon, "geo_distance": RADIO_RADIUS_KM * 1000,
                                    "has_geo_info": "true", "hidebroken": "true", "order": "clickcount",
                                    "reverse": "true", "limit": 300})
    for host in RADIO_HOSTS:
        try:
            request = urllib.request.Request(host.strip() + "/json/stations/search?" + query,
                                             headers={"User-Agent": "OutOnParole/1.0", "Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=10) as response:
                stations = select_stations(json.loads(response.read(8 * 1024 * 1024)), lat, lon)
        except (OSError, ValueError):
            continue
        cache.mkdir(parents=True, exist_ok=True)
        atomic_write(path, "".join(f"{n}\t{km:.1f}\t{u}\n" for n, km, u in stations).encode())
        return path if stations else None
    return path if path.exists() and path.stat().st_size else None


def game_command(binary: Path, city: dict, hours: float, weather: str = "clear", clock_rate: float = 60,
                 drone: bool = False, view: str = "auto", driving: str = "easy", radio: Path | None = None, steer: str = "mouse",
                 home: Path | None = None) -> list[str]:
    settings = ["--weather", weather, "--time-scale", str(clock_rate), "--view", view, "--driving", driving, "--steer", steer]
    if radio:
        settings += ["--radio", str(radio)]
    if home and city.get("country"):
        settings += ["--home", str(home), "--home-bridge", str(ROOT / "tools" / "home_bridge.py")]
    if drone:
        settings.append("--drone")
    if city.get("country"):
        return [str(binary.resolve()), "--world", "country", "--hours", str(hours)] + settings
    if not city.get("path"):
        return [str(binary.resolve()), "--world", "procedural", "--hours", str(hours)] + settings
    try:
        zone = ZoneInfo(city.get("timezone") or "")
    except (ZoneInfoNotFoundError, ValueError):
        zone = timezone(timedelta(hours=round(float(city.get("longitude", 0)) / 15)))
    midnight = datetime.combine(datetime.now(zone).date(), time(), zone)
    name = unicodedata.normalize("NFKD", city["name"]).encode("ascii", "ignore").decode()
    name = name.replace("  ", " ").strip()
    return [str(binary.resolve()), "--city", city["path"], "--city-name", name,
            "--realdate", str(int(midnight.timestamp())), "--hours", str(hours), "--size", "1600x900", "--require-city"] + settings
