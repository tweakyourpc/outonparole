# Out on Parole

Small open-world crime game in C and raylib. 

## play and choose a city

Open **Out on Parole** from the desktop shortcut or the Applications menu to
show the city picker. The launcher opens the graphical application directly.
For development, `./play` opens the same picker (Python 3 with Tk, plus the
native game at `build/oop-test`). Search a city name, enter `latitude, longitude`, or
choose Manhattan, London, Paris or Tokyo. **Download & play** turns real OSM
streets and building footprints into a playable 1.2 km district. Saved districts
and the bundled Lower Manhattan map work offline. Press **F2** in the game to
return to the picker. **The Countryside** is the default offline world: towns,
farmland, livestock, tractors and corn that cars can mow down. The original
procedural city is also available there.

The picker starts in **Drone** mode. Fly with **WASD** and the mouse, **Space**
to rise, **Ctrl** to descend, and **Shift** to boost. **F5** switches between
flight and your parked character. The view follows how sober Cash is (see
**staying sober** below); **F6** switches between that and a fixed normal, pixel,
ASCII or cyber view. The HUD stays sharp in every view. Mode and view can also be
chosen before launch.

**Tab** tunes local internet radio. When you press Play, the picker asks
[Radio Browser](https://www.radio-browser.info/) for stations within 150 km of
the city. It keeps the 12 nearest and caches the list for a week. Tab cycles
through them and then Off. Streams play through `ffmpeg`, which must be
installed: full volume in a car, quieter on foot or in the drone, and lowered
under police dispatch. This is the only network use during play, and only after
you tune in. Stations, and whether they are on air, are up to their operators.
Scripted and recorded runs keep the radio silent. `OOP_RADIO` overrides the
directory hosts. `tools/test_radio.c` checks the audio pipeline without the game.

**Esc** opens a pause menu with **Resume**, **Choose city** and **Quit** buttons.
**Quit**, **Ctrl+Q**, or the window's close button exits the game and its picker.
**Choose city** and **F2** return to the picker. Arrow keys and Enter operate
the pause buttons too.

On foot, you start on a clear road beside a compact car. **F** enters or exits it;
**WASD** walks or drives. Pick day, dusk or night before launching. Facades,
windows, storefront signs, pavement and lights are generated; they are artistic
interpretations rather than surveyed businesses or textures. Street names come
from OSM. Building collisions approximate each footprint with one-metre strips
so rotated city blocks do not block their adjacent roads with oversized boxes.

**Easy driving** is the default: gentler steering, progressive acceleration,
a lower cruising speed and stronger stability assistance. **F8** switches to
the original classic handling. Rain still reduces grip in either mode.

**Mouse steering** is on by default: in a car, moving the mouse left or right
turns the wheel, which holds its angle while the mouse rests and then eases back
to centre. A/D still steer and take over while held. Hold the right mouse button
to look around instead. **F7** (or the picker's Steer setting) switches to keys
only, where the mouse orbits the camera. Scripted runs and replays use keys
unless `--steer mouse` is given.

The picker also offers weather and clock settings. During play or while paused:

- **F3** cycles clear, overcast, rain, fog and tornado, with gradual transitions.
- **F4** cycles 60x, 600x, 6000x, frozen and real-time 1x clock speeds.
- **[ / ]** shifts the clock backward or forward by one hour, including midnight.

Rain adds falling drops, rain ambience, wet pavement and reduced tyre grip.
Fog reduces visibility; headlights turn on in rain and fog. Tornado weather
brings rain and a roaring funnel that touches down a few hundred metres away and
wanders across the map. It flattens corn, scatters livestock, knocks people down,
and lifts and throws cars. The minimap and weather panel show its distance and
direction. These are simulated
offline presets. They do not fetch current weather observations. Clock freeze
holds the sun and clock while walking, driving and weather continue normally.
The native command line also accepts `--weather rain --time-scale 0`.
At 6000x, one real second advances the sky by 100 simulated minutes.

Movement, respawns and the map now use the loaded district's actual bounds.
The bundled Manhattan hospital lies beyond the original procedural map limit;
its spawn no longer snaps onto an invisible boundary. A dashed border and an
on-screen message identify the final edge of the downloaded district.

This is a bounded district, not a streamed copy of an entire metropolitan area.
Terrain is flat, water is not yet imported, and the original crime missions have
not been adapted to every location. Walking, driving and simulated traffic work
in imported districts.

Search uses [Open-Meteo / GeoNames](https://open-meteo.com/en/docs/geocoding-api).
Downloads use public Overpass services and can take a minute or fail when those
services are busy; the picker reports failures and keeps saved cities usable.
There are no API calls during gameplay apart from radio streams you tune in to. `OOP_GEOCODER` and `OOP_OVERPASS`
(comma-separated endpoints) override providers without changing code.
Packs, metadata and the last game log live under
`${XDG_DATA_HOME:-~/.local/share}/outonparole/cities/`.

## build

Needs clang, python3 + numpy, raylib source in `raw/raylib` and the model/sound packs below in `raw/`.

    make         # dev build (mac)
    make dist    # release builds -> dist/

### linux

raylib 6.2 source goes in `raw/raylib`. The Quaternius packs go in `raw/ual`, `raw/ubc` and `raw/guns` (from itch.io), and the helicopter in `raw/heli/heli.glb`. Without the Sketchfab car pack, `tools/carforge.py` builds the eight cars from dimensions (`SPECS` in that file).

    tools/cars_on_legion.sh                         # carforge + prep_cars + contact sheets on legion's GPU
    blender -b --python tools/carforge.py           # or locally: raw/cars/car_*.glb
    blender -b --python tools/prep_cars.py          # build/cars.npz (also prep_chars.py, prep_guns.py)
    tools/rl.sh linuxtest                           # static raylib with gcc
    make build/oop-test                             # packs assets, builds ./build/oop-test

`pack.py` reruns any missing Blender step itself; set `BLENDER` to the Blender binary.

## controls

In the countryside, F also steals a tractor or combine harvester (a driven combine
cuts corn) or climbs onto a horse or cow; ride with WASD, Shift to gallop, F to get off.

Your house is beside the starting road. Press F at its desk chair to use the laptop:
it runs real programs from this computer (Chrome and any AppImage in `~/Applications`)
on the in-game screen, with your mouse and keyboard passed through. F10 moves in
close; F12 stands up. Programs start in `~/Documents/Out on Parole`, so files they
save are real files. Chrome uses its own profile in `~/.local/share/outonparole`.
Laptop keystrokes are never written to session recordings. This needs Linux with
Xvfb; programs close when the game quits.

WASD move / drive, mouse aim, LMB shoot, F get in/out, shift sprint, space jump / handbrake,
R reload, Q/E weapons, C crouch, H horn, M map, V camera, tab radio, esc pause. Gamepad works too.
F3 changes weather, F4 changes clock speed, and [ / ] shifts the hour.
F5 toggles drone flight, F6 changes the view (auto, normal, pixel, ASCII, cyber), F7 switches mouse / key steering, F8 changes driving assistance,
and Ctrl+Q quits the game and picker.

### staying sober

Cash's one parole rule is to stay out of trouble. Drinks and smoke break it, and
they change how he sees the world:

| how he is | view | from |
|---|---|---|
| sober | normal | |
| buzzed | pixel | a beer, a joint, anything |
| drunk or high | ASCII | a few drinks or a couple of joints |
| super stoned | cyber | only weed: edibles or a lot of joints |

The buzz wears off with time and the view steps back down one level at a time,
flickering between the two views as it changes. The HUD shows the level and how
long until it eases. Drinking slows his reactions and makes him weave on foot and
drift at the wheel; super stoned he also drives slowly.

Get it from your late uncle's liquor cabinet by the farmhouse door (free), the
general stores in country towns, and in cities Lucky Liquor, The Salty Dog bar
and Green Leaf. Stand at the counter: Q/E pick, F buys.

A cop who sees him driving drunk or high adds to the wanted level, and every few
minutes his parole officer calls for a random check. Fail it and the ankle monitor
tells the police where he is. A night in the cells or the hospital sobers him up.
With F6 set to a fixed view, the view stays put whatever he has had.

## real city fork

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

## credits

The full list, including libraries, data and tools, is in `CREDITS.md` and in the game under **Esc → Credits**.


- Characters, animations, guns: Quaternius (CC0)
- Cars: [Generic passenger car pack](https://sketchfab.com/3d-models/20f9af9b8a404d5cb022ac6fe87f21f5) by comrade1280, CC BY 4.0, simplified and repainted
- Linux-build cars: modelled procedurally in `tools/carforge.py` (Kenney Car Kit stand-ins, CC0, via `tools/prep_kenney_cars.py`)
- Police helicopter: kazuma, Poly Pizza (CC0)
- Sounds: Kenney and OpenGameArt (Tabasco / Vincent Sevedge, kurt, rubberduck, StarNinjas, Joth, TinyWorlds, Till Behrend, Nocturnal_Vanguard, WuxiaScrub), CC0. Engines, sirens and ambience are synthesized in `src/audio.c`.
