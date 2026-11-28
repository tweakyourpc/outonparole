# OpenStreetMap data attribution

`manhattan.osmcity` is derived from OpenStreetMap data.

- Source: Overpass API (`https://overpass.kumi.systems/api/interpreter`)
- Extract: `way["building"]`, `way["highway"]` and `node["highway"="traffic_signals"]`
- Bounding box: `40.7038,-74.0180,40.7218,-73.9940` (lower Manhattan)
- OSM data timestamp embedded in the source extract: `2026-07-28T02:16:18Z`
- Licence: Open Database License (ODbL) 1.0
- Attribution: © OpenStreetMap contributors

The packer (`tools/osm_city_pack.py`) performs a local projection and writes a
compact runtime blob. It does not change the licence or remove the attribution
obligation. Any redistributed build containing this blob must retain this file
or an equivalent visible in-game credit.
