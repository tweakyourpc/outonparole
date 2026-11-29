# Playing Out on Parole

The full guide to the picker, radio, weather, driving and real-city districts.
The [README](../README.md) has the short version and the controls.

## the picker and real cities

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
[staying sober](../README.md#staying-sober)); **F6** switches between that and a fixed normal, pixel,
ASCII, cyber or cinematic view. The HUD stays sharp in every view. Mode and view can also be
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
