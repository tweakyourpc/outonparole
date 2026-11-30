<p align="center">
  <img src="docs/media/hero.jpg" alt="Out on Parole: Cash Calloway, in a red shirt, stands on farmland facing a tornado that is tearing through a row of houses. Title: One rule: stay out of trouble." width="100%">
</p>

<p align="center">
  <b>One man. One farm. Every city on Earth.</b><br>
  A small open-world crime game in C and raylib, built to fit on a floppy disk.<br>
  <a href="https://www.youtube.com/watch?v=WmqnmewPjt8">▶ Watch the promo on YouTube</a>
</p>

<p align="center">
  <a href="#play">Play</a> ·
  <a href="#the-countryside">Countryside</a> ·
  <a href="#any-city-on-earth">Cities</a> ·
  <a href="#staying-sober">Staying sober</a> ·
  <a href="#the-laptop">The laptop</a> ·
  <a href="#your-own-house">Your own house</a> ·
  <a href="#the-promo">Promo</a> ·
  <a href="#build">Build</a> ·
  <a href="#credits">Credits</a>
</p>

---

Cash Calloway did eight years. The parole board gave him his late uncle's farm
and one rule: **stay out of trouble.**

Out here it's quiet. Corn. Cows. A combine nobody is watching. And past the corn,
any city on Earth, built from real OpenStreetMap streets, under the real sky for
that place and date. Steal a tractor, ride a cow, outrun a tornado, rob a corner
store, or sit at the laptop and use real programs. Whether he keeps the rule is up
to you.

## The countryside

<img src="docs/media/countryside.jpg" alt="Three game frames: a green combine harvester driving through tall corn at sunset; Cash riding a cow across a pasture; a tornado funnel touching down beside farm buildings." width="100%">

The default world is open farmland with towns, livestock and fields of corn that
cars mow down. Press **F** by a tractor or combine to steal it (a driven combine
cuts the corn as it goes), or climb onto a horse or cow and gallop off.

Switch the weather to **tornado** and a roaring funnel touches down a few hundred
metres away and wanders across the map. It flattens corn, scatters livestock,
knocks people down and throws cars. The minimap tells you where it is. Whether you
run is your call.

## Any city on Earth

<img src="docs/media/cities.jpg" alt="Four game frames: sunlit towers in London; a Manhattan junction with traffic signals and green Broadway street signs; Manhattan at night under stars; a street chase with a police car." width="100%">

Search any city, or type coordinates, and the picker turns real
[OpenStreetMap](https://www.openstreetmap.org/copyright) streets and building
footprints into a playable 1.2 km district. Downloaded districts work offline,
and Lower Manhattan comes bundled.

- **Real street names** on green boards at junctions, with traffic signals where
  OSM maps them, and traffic that stops on red.
- **A real sky.** The Sun, the Moon (with its phase) and the bright stars sit where
  they would for that city and date.
- **Weather that matters.** Clear, overcast, rain, fog and tornado. Rain means wet
  roads and less grip.
- **Local radio.** Tab tunes internet stations within 150 km of the city, from
  [Radio Browser](https://www.radio-browser.info/).
- **The heat.** Every crime raises the wanted level, and the police respond with
  cars and, eventually, a helicopter.

## Staying sober

<img src="docs/media/sobriety.png" alt="The same Manhattan street corner in four views. Sober: the normal view. Buzzed: the pixel view. Drunk or high: the ASCII view. Super stoned: the cyber view." width="100%">

The game's four views are how sober Cash is. Drinks and smoke break his one rule
and change how he sees the world:

| how he is | view | what does it |
|---|---|---|
| sober | normal | |
| buzzed | pixel | a beer, a joint, anything |
| drunk or high | ASCII | a few drinks or a couple of joints |
| super stoned | cyber | weed only, and a lot of it |

<p align="center">
  <img src="docs/media/sober-up.gif" alt="Gameplay recording: a Manhattan street starts in the neon cyber view, then flickers to ASCII, then to pixel, then back to the normal view as the buzz wears off." width="720">
</p>

The buzz wears off over time and the view steps back down **one level at a time**,
flickering between the two views as it changes (above: real gameplay). While he's
under the influence his reactions lag, he weaves on foot and drifts at the wheel.
Super stoned, he also drives slowly.

He can get it from his late uncle's liquor cabinet by the farmhouse door (free),
from the general stores in country towns, and in cities from Lucky Liquor, The
Salty Dog and Green Leaf. But a cop who sees him driving drunk or high adds to the
wanted level, and every few minutes his parole officer calls for a random check.
Fail it and the ankle monitor tells the police where he is.

**F6** toggles between this automatic view and a fixed normal, pixel, ASCII,
cyber or cinematic view, for anyone who just likes the look. The ASCII view puts bold glyphs
over dimmed colour, the cyber view (inspired by Grow Now! Games' *ASCII City*)
draws neon outlines on black, with data streams falling through the sky, and the
cinematic view keeps a ~1/3-resolution colour field with glyph windows and edges
over it. `--view cinematic` and `--cell 8x12|6x9` set the view and glyph cell size.

## The laptop

<img src="docs/media/laptop.jpg" alt="Left: over Cash's shoulder as he types on a silver laptop with a glowing RGB keyboard. Right: the real word processor that the in-game screen is showing, with the text The Story of Cash Calloway." width="100%">

Cash's house is beside the starting road, and the laptop on his desk is real. Press
**F** at the chair and it runs real programs from your computer (Chrome, and any
AppImage in `~/Applications`) on the in-game screen, with your mouse and keyboard
passed through. Files they save are real files, in `~/Documents/Out on Parole`.
This needs Linux with Xvfb.

## Your own house

Describe your own home in a private file and Cash lives there instead: your rooms,
furniture, yard and pets (from a list or a Google Sheet), with a working switch for every light and ceiling fan. Link the
switches to Home Assistant, and the game's house and your real one switch each other. The
living-room TV plays your Jellyfin library. Your house, keys and devices stay in
`~/.config/outonparole`, never in the game or this repository. See
[docs/smart-home.md](docs/smart-home.md).

## A day off in Chicago

Put *Ferris Bueller's Day Off* on the house TV (it has to be in your Jellyfin
library) and stay in the room with it. After two minutes Cash can't stop thinking
about the red convertible. From then on, every trip to Chicago starts next to a
1961 short-wheelbase California spyder with the keys in it. The picker has a
"Chicago · The Loop" preset, and any Chicago neighbourhood you search works too.
The car is borrowed, not stolen, so taking it is no crime, and its odometer runs
backwards in reverse. The car is modelled in code on the 1961 Ferrari 250 GT SWB
California Spyder, without badges: `tools/spyder.py` builds it in Blender from
the real car's proportions, exports the game mesh, and renders studio shots.
The unlock is saved in `~/.local/share/outonparole/unlocks.txt`.

## Hill Valley, 1:20 a.m.

Watch *Back to the Future* the same way and the stainless-steel time machine
waits in Hill Valley. The picker's "Hill Valley · Twin Pines Mall" preset is
Puente Hills Mall in City of Industry, where the film shot its Twin Pines Mall
scenes, and any Los Angeles district works too. You start in the mall's south
lot with the gullwings up, and Doc's van sits behind with its back doors open and
the ramp down. The doors shut once you're in. The time circuits glow on the
console and the flux capacitor glows behind the seats. Past 70 mph it charges;
at 88 the car jumps. You get a flash and two trails of fire on the lot, the clock
lands at another hour, and the police have lost you. Easy driving still lets this
one car reach 88.

The first time you find it there, it's a side mission. A letterboxed cutscene
opens on "Twin Pines Mall, 1:20 A.M." The DeLorean backs down the ramp out of
Doc's van in a cloud of exhaust, the gullwings lift, and Doc briefs Cash with
Einstein at his heel. Then a van full of gunmen swings into the lot. Get in,
outrun them and hit 88. A closing cutscene holds on the fire trails until
6:00 a.m., and then MISSION PASSED pays $1,210. Enter skips a cutscene. Fail and
you can try again the next time you pick Hill Valley. Parking lots now keep
traffic out, and their aisles aren't roads. `tools/delorean.py` and `tools/docvan.py` build both vehicles
in Blender. The `.blend` keys the doors shut at frame 1 and open at frame 40.

Real cities now draw surface parking lots from OpenStreetMap, with asphalt,
painted bays and light poles round the edge. Cities saved before this change
show lots after you download them again.

## The promo

<a href="https://www.youtube.com/watch?v=WmqnmewPjt8">
  <img src="docs/media/promo.jpg" alt="Watch the promo: Cash Calloway Makes a Trailer. Cash at his laptop with a video editor on screen." width="100%">
</a>

In **Cash Calloway Makes a Trailer**, the game's hero walks into his farmhouse,
opens real creative apps on the in-game laptop, scrubs his own edit back to the
day he arrived, and exports the over-the-top trailer you're watching. Every shot
is the real game and every screen is a real app session; the narration is offline
text-to-speech. [Watch it on YouTube (4 min)](https://www.youtube.com/watch?v=WmqnmewPjt8).
The scripts that made it are in [`trailer/promo/`](trailer/promo/).

## Play

Open **Out on Parole** from the desktop shortcut or Applications menu to show the
city picker (or run `./play` in a development checkout). Choose **The Countryside**,
the original procedural city, the bundled Lower Manhattan, a preset (London,
Paris, Tokyo), or search anywhere and press **Download & play**. Pick the time of
day, weather, view and driving style, then play. **F2** returns to the picker.

The picker starts in drone mode, so you can fly over the place first. **F5**
switches to Cash. [docs/PLAYING.md](docs/PLAYING.md) covers the picker, radio,
weather, clock, driving modes and district limits in full.

### Controls

| Key | Action |
|---|---|
| **WASD** | walk / drive |
| **Mouse** | look, aim; in a car it steers (hold right button to look) |
| **F** | get in or out, steal a farm machine, mount an animal, use the laptop, buy at a counter, sit on the sofa |
| **LMB** / **R** | shoot / reload |
| **Q** / **E** | weapons, or pick at a counter |
| **Shift** / **Space** / **C** | sprint (gallop) / jump or handbrake / crouch |
| **H** / **L** | horn / headlights on or off (automatic at night until you use it) |
| **M** / **V** | map / camera |
| **Tab** | local radio |
| **N** | his phone: switch the lights and fans at home from anywhere (with [your own house](docs/smart-home.md)) |
| **F11** | full screen, and back |
| **F3** / **F4** / **[ ]** | weather / clock speed / shift the hour |
| **F5** / **F6** | drone flight / view (auto, normal, pixel, ASCII, cyber, cinematic) |
| **F7** / **F8** | mouse or key steering / easy or classic driving |
| **F10** / **F12** | at the laptop: lean in / stand up |
| **Esc** / **Ctrl+Q** | pause menu / quit |

A gamepad works too.

## Build

Needs clang, python3 + numpy, raylib source in `raw/raylib` and the model and
sound packs below in `raw/`.

    make         # dev build (mac)
    make dist    # release builds for mac, windows and linux -> dist/

The release builds have to fit on a 1.44 MB floppy disk: `make dist` fails if
any of them is over 1,474,560 bytes.

### Linux

raylib 6.2 source goes in `raw/raylib`. The Quaternius packs go in `raw/ual`, `raw/ubc` and `raw/guns` (from itch.io), and the helicopter in `raw/heli/heli.glb`. Without the Sketchfab car pack, `tools/carforge.py` builds the eight cars from dimensions (`SPECS` in that file).

    tools/cars_on_legion.sh                         # carforge + prep_cars + contact sheets on legion's GPU
    blender -b --python tools/carforge.py           # or locally: raw/cars/car_*.glb
    blender -b --python tools/prep_cars.py          # build/cars.npz (also prep_chars.py, prep_guns.py)
    tools/rl.sh linuxtest                           # static raylib with gcc
    make build/oop-test                             # packs assets, builds ./build/oop-test

`pack.py` reruns any missing Blender step itself; set `BLENDER` to the Blender binary.

    ./build/oop-test                               # the countryside
    ./build/oop-test --world procedural            # the original procedural city
    ./build/oop-test --world city                  # bundled Lower Manhattan

[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) explains the real-city packer and lane
graph, the views, and the test tools. `tools/readme_media.py` rebuilds this page's
graphics from game captures.

## How it was made

Out on Parole is [shaydex](https://github.com/shaydex-codes/outonparole)'s game.
This fork adds the countryside, real cities, the laptop, the radio and the sobriety
views. It was directed by Christopher Davis and written with AI coding assistants
(OpenAI Codex and Anthropic's Claude). There are no generated images, models or
music: characters and props come from the CC0 and CC BY packs credited below or
are modelled in code, engines and sirens are synthesised in `src/audio.c`, and
every picture on this page is a real game frame or a real
app screen captured from it.

## Credits

The full list, including libraries, data and tools, is in [`CREDITS.md`](CREDITS.md)
and in the game under **Esc → Credits**.

- Original game: shaydex
- Characters, animations, guns: Quaternius (CC0)
- Cars: [Generic passenger car pack](https://sketchfab.com/3d-models/20f9af9b8a404d5cb022ac6fe87f21f5) by comrade1280, CC BY 4.0, simplified and repainted
- Linux-build cars: modelled procedurally in `tools/carforge.py` (Kenney Car Kit stand-ins, CC0, via `tools/prep_kenney_cars.py`)
- Police helicopter: kazuma, Poly Pizza (CC0)
- Sounds: Kenney and OpenGameArt (Tabasco / Vincent Sevedge, kurt, rubberduck, StarNinjas, Joth, TinyWorlds, Till Behrend, Nocturnal_Vanguard, WuxiaScrub), CC0. Engines, sirens and ambience are synthesized in `src/audio.c`.
- Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors (ODbL); city search by Open-Meteo and GeoNames (CC BY 4.0); radio directory by Radio Browser
- The real-city design draws on [Vertex City](https://github.com/tweakyourpc/vertex-city) (MIT; see `REALCITY-CREDITS.md`)
