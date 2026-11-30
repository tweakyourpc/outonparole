#!/usr/bin/env python3
"""Pack a bounded Overpass JSON extract into a compact runtime city blob.

The game never fetches OSM at play time. This tool is a build-time converter:
it takes `out geom` JSON from Overpass and writes `assets/osm/<name>.osmcity`.
Coordinates are projected locally around the extract centre into metres; x is
east and z is north. The C loader is responsible for mapping that into the
game's world axes.

Source data: © OpenStreetMap contributors, ODbL. Keep the attribution file
next to the generated blob.
"""
import argparse
import json
import math
import struct
import sys
import unicodedata
import urllib.parse
import urllib.request

MAGIC = b"OPC1"
VERSION = 3          # v3: surface parking lots after the signals
MAX_LOT_POINTS = 240

# Signal nodes only mark junctions as signalised; the game derives groups from
# its junction graph. Keep this in sync with OSM_MAX_SIGNALS in src/osm_city.h.
MAX_SIGNALS = 8192

# Carrying widths, not photographic dimensions. These are gameplay clearances.
ROAD_WIDTH = {
    "motorway": 16.0,
    "motorway_link": 8.0,
    "trunk": 14.0,
    "trunk_link": 8.0,
    "primary": 12.0,
    "primary_link": 7.0,
    "secondary": 10.0,
    "secondary_link": 6.0,
    "tertiary": 8.0,
    "tertiary_link": 5.0,
    "residential": 6.0,
    "living_street": 5.0,
    "unclassified": 6.0,
    "service": 4.0,
}
CAR_ROADS = set(ROAD_WIDTH)
ROAD_KINDS = sorted(ROAD_WIDTH)  # kind byte in the packed blob; C table matches this order


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", help="Overpass out geom JSON; use - for stdin")
    ap.add_argument("--fetch", action="store_true", help="fetch from Overpass using --bbox")
    ap.add_argument("--bbox", default="40.7038,-74.0180,40.7218,-73.9940",
                    help="south,west,north,east (default: lower Manhattan)")
    ap.add_argument("--endpoint", default="https://overpass.kumi.systems/api/interpreter")
    ap.add_argument("--center-lat", type=float)
    ap.add_argument("--center-lon", type=float)
    ap.add_argument("--output", required=True)
    ap.add_argument("--max-points", type=int, default=96,
                    help="drop an outline with more points than this")
    return ap.parse_args()


def fetch(bbox, endpoint):
    query = (
        "[out:json][timeout:180];"
        f'(way["building"]({bbox});way["highway"]({bbox});way["amenity"="parking"]({bbox});'
        f'node["highway"="traffic_signals"]({bbox}););out geom;'
    )
    req = urllib.request.Request(
        endpoint + "?" + urllib.parse.urlencode({"data": query}),
        headers={"User-Agent": "OutOnParole-RealCity/0.1 (local build tool)"},
    )
    with urllib.request.urlopen(req, timeout=240) as response:
        return json.load(response)


def projection(center_lat, center_lon):
    # Local metres. At city scale the equirectangular error is well below a
    # gameplay cell and the inverse is simple enough for a C port.
    lat_to_m = 111_132.0
    lon_to_m = 111_320.0 * math.cos(math.radians(center_lat))
    return lat_to_m, lon_to_m


def project(lat, lon, center_lat, center_lon, lat_to_m, lon_to_m):
    return ((lon - center_lon) * lon_to_m, (lat - center_lat) * lat_to_m)


def height_of(tags):
    for key in ("height", "building:height"):
        raw = tags.get(key)
        if not raw:
            continue
        try:
            value = float(str(raw).replace("m", "").strip())
            if 1.0 <= value <= 400.0:
                return value
        except ValueError:
            pass
    levels = tags.get("building:levels")
    if levels:
        try:
            value = float(str(levels).split(";")[0])
            if 1.0 <= value <= 120.0:
                return min(400.0, value * 3.2 + float(tags.get("roof:levels", 0) or 0) * 2.0)
        except ValueError:
            pass
    return 9.0


def oneway_of(tags):
    value = str(tags.get("oneway", "no")).lower()
    if value in ("yes", "true", "1"):
        return 1
    if value in ("-1", "reverse", "backward"):
        return -1
    return 0


def geometry(e):
    if e.get("type") == "node" and e.get("lat") is not None and e.get("lon") is not None:
        return [(e["lon"], e["lat"])]
    pts = e.get("geometry") or []
    return [(p.get("lon"), p.get("lat")) for p in pts if p.get("lon") is not None and p.get("lat") is not None]


def clip_roads(points, bounds):
    """Clip polylines to the district, retaining roads that cross its boundary."""
    x0, z0, x1, z1 = bounds
    paths, path = [], []
    for a, b in zip(points, points[1:]):
        dx, dz = b[0] - a[0], b[1] - a[1]
        lo, hi = 0.0, 1.0
        for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dz, a[1] - z0), (dz, z1 - a[1])):
            if p == 0:
                if q < 0:
                    lo, hi = 1, 0
                    break
            elif p < 0:
                lo = max(lo, q / p)
            else:
                hi = min(hi, q / p)
        if lo > hi:
            if path:
                paths.append(path)
                path = []
            continue
        start, end = (a[0] + dx * lo, a[1] + dz * lo), (a[0] + dx * hi, a[1] + dz * hi)
        if math.dist(start, end) < 0.1:
            continue
        if path and math.dist(path[-1], start) > 0.01:
            paths.append(path)
            path = []
        if not path:
            path.append(start)
        path.append(end)
    if path:
        paths.append(path)
    return paths


def inside(poly, x, z):
    hit = False
    for (ax, az), (bx, bz) in zip(poly, poly[1:] + poly[:1]):
        if (az > z) != (bz > z) and x < (bx - ax) * (z - az) / (bz - az) + ax:
            hit = not hit
    return hit


def in_lot(tags, projected, lots):
    # traffic stays out of parking lots: their aisles, and any service road that runs through one, are not roads
    if tags.get("highway") != "service":
        return False
    if tags.get("service") in ("parking_aisle", "drive-through"):
        return True
    x, z = projected[len(projected) // 2]
    return any(inside(lot, x, z) for lot in lots)


def pack(data, args):
    elements = data.get("elements") or []
    south, west, north, east = (float(v) for v in args.bbox.split(","))
    if not all(math.isfinite(v) for v in (south, west, north, east)) or not (-85 < south < north < 85 and -180 <= west < east <= 180):
        raise ValueError("invalid district bounds")
    center_lat = (south + north) / 2 if args.center_lat is None else args.center_lat
    center_lon = (west + east) / 2 if args.center_lon is None else args.center_lon
    lat_to_m, lon_to_m = projection(center_lat, center_lon)

    bounds = (*project(south, west, center_lat, center_lon, lat_to_m, lon_to_m),
              *project(north, east, center_lat, center_lon, lat_to_m, lon_to_m))
    buildings, roads, signals, lots = [], [], [], []
    road_names = []
    for e in elements:       # lots first: the road pass needs them
        tags = e.get("tags") or {}
        pts = geometry(e)
        if e["type"] != "way" or tags.get("amenity") != "parking" or "building" in tags or len(pts) < 4:
            continue
        if tags.get("parking") in ("multi-storey", "underground", "rooftop"):    # garages are buildings
            continue
        projected = [project(lat, lon, center_lat, center_lon, lat_to_m, lon_to_m) for lon, lat in pts]
        if len(projected) <= MAX_LOT_POINTS and any(south <= lat <= north and west <= lon <= east for lon, lat in pts):
            lots.append(projected[:-1] if projected[0] == projected[-1] else projected)
    for e in elements:
        tags = e.get("tags") or {}
        pts = geometry(e)
        if e["type"] == "node" and tags.get("highway") == "traffic_signals" and pts:
            x, z = project(pts[0][1], pts[0][0], center_lat, center_lon, lat_to_m, lon_to_m)
            if len(signals) < MAX_SIGNALS:
                signals.append((x, z))
            continue
        if len(pts) < 2:
            continue
        projected = [project(lat, lon, center_lat, center_lon, lat_to_m, lon_to_m) for lon, lat in pts]
        if e["type"] == "way" and tags.get("amenity") == "parking" and "building" not in tags:
            continue
        if e["type"] == "way" and "building" in tags:
            if len(projected) < 4 or len(projected) > args.max_points:
                continue
            if not any(south <= lat <= north and west <= lon <= east for lon, lat in pts):
                continue
            buildings.append((height_of(tags), projected))
        elif e["type"] == "way" and tags.get("highway") in CAR_ROADS and not in_lot(tags, projected, lots):
            name = unicodedata.normalize("NFKD", tags.get("name:en") or tags.get("name") or "")
            name = name.encode("ascii", "ignore")
            name = bytes(c for c in name if 32 <= c <= 126)[:63]
            for path in clip_roads(projected, bounds):
                for start in range(0, len(path) - 1, args.max_points - 1):
                    roads.append((tags["highway"], oneway_of(tags), ROAD_WIDTH[tags["highway"]], path[start:start + args.max_points]))
                    road_names.append(name)

    out = bytearray()
    out += struct.pack("<4sII", MAGIC, VERSION, 0)
    out += struct.pack("<8d", center_lat, center_lon, south, west, north, east, lat_to_m, lon_to_m)
    out += struct.pack("<III", len(buildings), len(roads), len(signals))
    for height, pts in buildings:
        out += struct.pack("<fH", height, len(pts))
        for x, z in pts:
            out += struct.pack("<ff", x, z)
    for (kind, oneway, width, pts), name in zip(roads, road_names):
        encoded = ROAD_KINDS.index(kind) if kind in ROAD_KINDS else 255
        out += struct.pack("<BbHfH", encoded, oneway, 0, width, len(pts))
        for x, z in pts:
            out += struct.pack("<ff", x, z)
        out += struct.pack("<H", len(name)) + name
    for i, (x, z) in enumerate(signals):
        out += struct.pack("<ffBBBB", x, z, i % 32, 0, 0, 0)
    out += struct.pack("<I", len(lots))
    for pts in lots:
        out += struct.pack("<H", len(pts))
        for x, z in pts:
            out += struct.pack("<ff", x, z)
    return bytes(out), (center_lat, center_lon, len(buildings), len(roads), len(signals))


def main():
    args = parse_args()
    if args.fetch:
        data = fetch(args.bbox, args.endpoint)
    elif args.input:
        data = json.load(sys.stdin) if args.input == "-" else json.load(open(args.input, encoding="utf-8"))
    else:
        raise SystemExit("need --input or --fetch")
    blob, stats = pack(data, args)
    with open(args.output, "wb") as f:
        f.write(blob)
    center_lat, center_lon, nb, nr, ns = stats
    print(f"wrote {args.output}: {len(blob)} bytes, centre {center_lat:.5f},{center_lon:.5f}, "
          f"{nb} buildings, {nr} roads, {ns} signals")


if __name__ == "__main__":
    main()
