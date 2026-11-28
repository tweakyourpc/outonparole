# Development notes

How the real-city mode, the retro views and the test tools work. Build steps are in
the [README](../README.md#build).

## real city mode

This branch adds an offline OSM-backed city on top of the original procedural world.

    ./build/oop-test                              # new procedural countryside by default
    ./build/oop-test --world procedural            # original procedural city
    ./build/oop-test --world city                  # bundled lower Manhattan
    ./build/oop-test --city assets/osm/manhattan.osmcity --hours 17.5
    ./build/oop-test --world city --realdate 1795669200  # real sun date

The runtime never fetches map data. `assets/osm/manhattan.osmcity` is a build-time
pack from OpenStreetMap (© OpenStreetMap contributors, ODbL); see
`assets/osm/OSM-ATTRIBUTION.md`. Regenerate it with:

    python3 tools/osm_city_pack.py --fetch --bbox SOUTH,WEST,NORTH,EAST \
        --output assets/osm/<name>.osmcity

The game converts OSM ways into a directed lane graph (one-way rules, junction
links, paired signal groups) and extrudes building footprints for collision.
Junctions are found where three or more road directions meet. OSM signal nodes
mark the nearest junction as signalised. Each inbound approach gets a pole on
its near-right sidewalk corner, with a mast-arm head over the lane and a second
head at eye level. Traffic halts at that approach's stop line. Named junctions
get green cross-street boards on corner posts, abbreviated (ST, AVE, BLVD).
Packs built before this change keep only 127 signal nodes, so re-download a
district to signalise all of its junctions. `OOP_SIGNAL_TRACE=1` prints stop-line
crossings, and `tools/test_city_signals.sh` renders junction review shots and
checks that traffic waits at red lights.

ASCII view backs every character cell with a dimmed version of its colour and
draws bold glyphs, with outline characters where brightness changes, so shapes
stay readable. Cyber view is inspired by Grow Now! Games' *ASCII City*: a black
background, neon outlines, magenta and amber lit windows, distance fading to
dark, and data streams falling through the sky. As in that game's video,
nearby surfaces use larger, brighter character clusters (16x24 within 16 m) and
distant ones use smaller characters (4x6 beyond 220 m). Cyber resolves the depth buffer for this. It is a post-process over the
normal renderer, not a port of that game. `tools/views_review.txt` captures
both views by day and night. Sun
and Moon positions come from low-precision astronomy for the configured date
and location, including lunar phase and parallax. A catalog of 36 bright stars
rotates with local sidereal time. The picker uses the selected city's local date;
direct launches choose today's date. Procedural mode uses Manhattan as its sky
site unless `--sky-site LAT,LON` is supplied. Lunar motion follows the
[Schlyter orbital method](https://stjarnhimlen.se/comp/ppcomp.html), ported from
Vertex City's implementation. This is a compact visual sky rather than a full
precision planetarium or complete star catalog.
`tools/test_real_city.sh` runs the hermetic packer/graph/sky tests. See
`REALCITY-CREDITS.md` for MIT notice and provenance.

The packer writes OPC1 version 2 with bounded ASCII street names; the game still
reads version 1 packs. Projection is centred on the requested bounding box and
roads are clipped to it. The picker passes the selected city's local midnight
for the sun calculation; coordinate-only locations use a longitude-based offset.

With a display, `tools/test_city_gameplay.sh` verifies movement, car entry and
driving using recorded position/speed checks. Pass a binary, city pack and
output directory as optional arguments. `tools/test_city_visuals.sh` captures
day/night street, map and skyline frames in both OSM and procedural modes;
those frames require separate visual inspection. On this workspace, run build
and render checks on Legion and wrap capture jobs in `workspace-storage run`.

`python3 tools/test_environment_gameplay.py` checks escaping the Manhattan
hospital, midnight/hour shifts, clock freeze and speeds, wet-road grip, and exact
weather/clock state across input recording and replay. It also captures weather
presets for inspection. `OOP_MOVEMENT_TRACE=1` logs intended versus actual
movement and distinguishes world collisions, cars and district-edge clamps.

`python3 tools/test_explorer.py` checks flight and view state across recording
and replay, accelerated sky motion and an easy/classic steering comparison.
For actual pause-menu clicks, run the worker-only check on an isolated display:

    OOP_ISOLATED_X11=1 xvfb-run -a -s "-screen 0 1280x720x24 -nolisten tcp" \
        python3 tools/test_explorer.py --menu-only

`python3 tools/refresh_play.py` gracefully closes game/picker windows belonging
to this checkout and opens the current picker. Use it after replacing the local
binary to avoid continuing in an obsolete window. It does not stop other apps.
