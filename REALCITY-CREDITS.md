# Real City fork credits

This branch keeps OutOnParole as the host game and adds an offline real-city
substrate inspired by Vertex City.

- Vertex City: MIT License, Copyright (c) 2026 Christopher Davis.
  The OSM local projection, road-graph/traffic-signal discipline, provenance
  model, simulation clock, weather concepts, named-star catalog and lunar
  calculation were studied from that project and
  reimplemented here for C/raylib. Source: https://github.com/tweakyourpc/vertex-city
- OpenStreetMap contributors: ODbL 1.0. See `assets/osm/OSM-ATTRIBUTION.md`.
- City-name lookup: [Open-Meteo geocoding](https://open-meteo.com/en/docs/geocoding-api),
  using [GeoNames](https://www.geonames.org/) data (CC BY 4.0).
  The desktop picker downloads a district before launching; the native game
  never needs network access. Downloaded map metadata retains OSM attribution.
- OutOnParole original source: © shaydex. No licence file was present in the
  source checkout; this branch is for local development until distribution
  rights are clarified.

No Cloudflare Worker, browser renderer, DOM UI, live API key or hosted endpoint
from Vertex City is used. The real-city pack is offline and deterministic.

The lunar calculation follows Paul Schlyter's
[orbital-elements method](https://stjarnhimlen.se/comp/ppcomp.html), through
Vertex City's implementation. Pixel and ASCII modes use native OpenGL
post-processing with raylib's built-in font; they do not embed a browser renderer.

## Vertex City MIT notice

MIT License

Copyright (c) 2026 Christopher Davis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Radio

Nearby stations come from the community-run [Radio Browser](https://www.radio-browser.info/)
directory (station data is public domain; streams belong to their stations). The
discovery rules (150 km radius, nearest 12, no HLS) follow Vertex City's `src/radio.js`.
