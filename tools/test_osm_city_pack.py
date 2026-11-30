#!/usr/bin/env python3
"""Small hermetic checks for the OSM city packer."""
import json
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PACKER = os.path.join(HERE, "osm_city_pack.py")


def sample():
    return {
        "elements": [
            {"type": "way", "tags": {"building": "yes", "building:levels": "4"},
             "geometry": [{"lon": -74.0, "lat": 40.7}, {"lon": -73.999, "lat": 40.7},
                          {"lon": -73.999, "lat": 40.701}, {"lon": -74.0, "lat": 40.701},
                          {"lon": -74.0, "lat": 40.7}]},
            {"type": "way", "tags": {"highway": "residential", "oneway": "yes", "name": "Rue de l'École"},
             "geometry": [{"lon": -74.001, "lat": 40.699}, {"lon": -73.998, "lat": 40.699}]},
            {"type": "way", "tags": {"highway": "motorway"},
             "geometry": [{"lon": -74.001, "lat": 40.700}, {"lon": -73.998, "lat": 40.700}]},
            {"type": "node", "lat": 40.7005, "lon": -74.0005,
             "tags": {"highway": "traffic_signals"}},
            {"type": "way", "tags": {"amenity": "parking"},
             "geometry": [{"lon": -74.0015, "lat": 40.7012}, {"lon": -74.0005, "lat": 40.7012},
                          {"lon": -74.0005, "lat": 40.7018}, {"lon": -74.0015, "lat": 40.7018},
                          {"lon": -74.0015, "lat": 40.7012}]},
            {"type": "way", "tags": {"highway": "service", "service": "parking_aisle"},
             "geometry": [{"lon": -74.0014, "lat": 40.7015}, {"lon": -74.0006, "lat": 40.7015}]},
            {"type": "way", "tags": {"highway": "service"},
             "geometry": [{"lon": -74.0012, "lat": 40.7013}, {"lon": -74.0008, "lat": 40.7017}]},
            {"type": "way", "tags": {"amenity": "parking", "parking": "multi-storey"},
             "geometry": [{"lon": -73.9995, "lat": 40.7012}, {"lon": -73.9985, "lat": 40.7012},
                          {"lon": -73.9985, "lat": 40.7018}, {"lon": -73.9995, "lat": 40.7012}]},
        ]
    }


def pack_file(tmp, name, data, bbox="40.699,-74.002,40.702,-73.997"):
    src = os.path.join(tmp, name + ".json")
    dst = os.path.join(tmp, name + ".osmcity")
    with open(src, "w", encoding="utf-8") as f:
        json.dump(data, f)
    subprocess.run([sys.executable, PACKER, "--input", src, "--bbox", bbox,
                    "--output", dst], check=True, capture_output=True)
    return dst


def parse(path):
    blob = open(path, "rb").read()
    assert blob[:4] == b"OPC1", blob[:4]
    version, _ = struct.unpack_from("<II", blob, 4)
    assert version == 3
    lat, lon = struct.unpack_from("<dd", blob, 12)
    nb, nr, ns = struct.unpack_from("<III", blob, 12 + 8 * 8)
    off = 12 + 8 * 8 + 12
    for _ in range(nb):
        _, n = struct.unpack_from("<fH", blob, off)
        off += 6 + 8 * n
    roads = []
    names = []
    for _ in range(nr):
        kind, oneway, _, width, n = struct.unpack_from("<BbHfH", blob, off)
        off += 10 + 8 * n
        roads.append((kind, oneway, width))
        length, = struct.unpack_from("<H", blob, off)
        off += 2
        names.append(blob[off:off + length].decode("ascii"))
        off += length
    phases = []
    for _ in range(ns):
        _, _, phase, _, _, _ = struct.unpack_from("<ffBBBB", blob, off)
        off += 12
        phases.append(phase)
    nl, = struct.unpack_from("<I", blob, off)
    off += 4
    lots = []
    for _ in range(nl):
        n, = struct.unpack_from("<H", blob, off)
        off += 2 + 8 * n
        lots.append(n)
    assert off == len(blob), (off, len(blob))
    return {"center": (lat, lon), "counts": (nb, nr, ns), "lots": lots,
            "roads": roads, "names": names, "phases": phases, "size": len(blob)}


def main():
    with tempfile.TemporaryDirectory() as tmp:
        parsed = parse(pack_file(tmp, "small", sample()))
        assert parsed["counts"] == (1, 2, 1), parsed["counts"]
        # residential=5 and motorway=1 in sorted(ROAD_WIDTH); C speeds must match.
        assert parsed["roads"] == [(5, 1, 6.0), (1, 0, 16.0)], parsed["roads"]
        assert parsed["phases"] == [0], parsed["phases"]
        assert parsed["lots"] == [4], parsed["lots"]      # the surface lot, closed point dropped; no garage
        assert parsed["names"] == ["Rue de l'Ecole", ""]
        assert parsed["center"] == ((40.699 + 40.702) / 2, (-74.002 - 73.997) / 2)
        from osm_city_pack import clip_roads
        assert clip_roads([(-100, 0), (100, 0)], (-5, -5, 5, 5)) == [[(-5, 0), (5, 0)]]
        assert clip_roads([(-100, 10), (100, 10)], (-5, -5, 5, 5)) == []

        many = {"elements": [
            {"type": "node", "lat": 40.7005 + i * 0.00001, "lon": -74.0005,
             "tags": {"highway": "traffic_signals"}}
            for i in range(8300)
        ]}
        capped = parse(pack_file(tmp, "manysignals", many))
        assert capped["counts"][2] == 8192, capped["counts"]
    print("osm-city-pack-ok")


if __name__ == "__main__":
    main()
