# Your own house

Out on Parole can build your own home in place of Cash's farmhouse: your rooms, doors,
windows, furniture and yard, with a light switch for every light. Link those switches to
[Home Assistant](https://www.home-assistant.io/), and the game's house and your real one
follow each other. Point the living-room TV at [Jellyfin](https://jellyfin.org/), and it
plays your library.

Nothing about your house goes into the game or this repository. Everything stays in your
config folder, `~/.config/outonparole` (or wherever `OOP_CONFIG` points):

| file | what it holds | who can read it |
|---|---|---|
| `home.json` | rooms, doors, furniture, yard, devices and which real entity each follows | you |
| `style.json` | wall colours and floors, by room | you |
| `secrets.json` | Home Assistant and Jellyfin addresses and keys | you only (mode 600) |

Without a `home.json` the game builds the stock farmhouse, exactly as before.

## Start

```sh
python3 tools/home_setup.py            # copies the example house, asks for your keys
python3 tools/home_config.py           # checks home.json and counts what it found
python3 tools/home_bridge.py --check   # tests the keys and lists your linked switches
./play                                 # pick Countryside
```

The game starts you on your own front walk. Your house replaces Cash's farmhouse and the
row house next to it on the starting road.

## Describe the house

`home.json` uses feet unless you set `"units": "m"`. Draw it as a floor plan with north
up: **x runs east, y runs south**, and the side with the largest y faces the street.
[examples/home.example.json](../examples/home.example.json) is a complete small house to
start from.

- **rooms**: rectangles: `{ "name": "Kitchen", "x": 16, "y": 6, "w": 20, "d": 9 }`. They
  must not overlap. Every outside wall gets a window unless the room says
  `"windows": false` or lists its own:
  `"windows": [ { "side": "S", "width": 6, "at": 0.3, "blinds": true } ]`.
- **doors**: `["Hallway", "Bedroom"]` puts a door in the middle of the wall the two rooms
  share. Use `{ "rooms": [...], "kind": "arch", "width": 8, "at": 0.4 }` for a wide
  opening, or `{ "room": "Living Room", "side": "W", "kind": "french" }` for a door to
  the outside. An outside door can follow a real door sensor with `"entity"`.
- **open**: room pairs with no wall between them, for an open kitchen and dining room:
  `"open": [["Kitchen", "Dining Room"]]`.
- **furniture**, each with `x`, `y`, an optional `w`, `d`, `h`, `color`, `facing` and
  `base` (feet off the floor, for wall cabinets):
  - living: `sofa`, `chair`, `table` (`"shape": "oval"` for an oval one), `rug`,
    `tv_stand`, `bookshelf`;
  - dining: `buffet` (carved, on turned legs), `china_cabinet` (glass hutch with plates),
    `sideboard`;
  - kitchen: `counter`, `island`, `sink`, `range`, `microwave` (over the range unless you
    set `base`), `dishwasher`, `fridge`, `upper` (wall cabinets);
  - bedrooms and baths: `bed`, `dresser`, `nightstand`, `desk`, `toilet`, `vanity`, `tub`,
    `shower`;
  - laundry and storage: `washer`, `dryer`, `shelves`.

  `python3 tools/home_config.py` warns about anything within 3 ft of a doorway, so you
  can't box yourself out of a room.
- **yard**: `lot` gives the lot's size (up to 79 by 196 ft) and where the house sits on
  it. `yard.fence` draws a privacy fence with gates. `yard.items` adds `patio`,
  `driveway` (with a parked car), `walk`, `garden`, `tree`, `shed` and `bins`.
- **laptop_room**, **cabinet_room**: where Cash's laptop desk and his uncle's cabinet go.
- **pets**: your dogs and cats (up to six). See [Pets](#pets).

## Devices

Every device is a switch in the game. Give it `"entity"` to follow a real one:

| kind | in the game | works with |
|---|---|---|
| `light` | ceiling light: `"style"` `flush`, `pendant` or `tube` | `light.*`, `switch.*` |
| `lamp` | table, floor or porch lamp: `"style"` `table`, `floor` or `porch` | `light.*`, `switch.*` |
| `fan` | ceiling fan, off, low, medium, high | `fan.*` (speed), or `switch.*`/`light.*` (on and off) |
| `fishtank` | 10-gallon tank of mollies; its light is the switch | `switch.*` |
| `tv` | the TV on the wall; plays Jellyfin | `media_player.*` (power) |
| `string_lights` | lights strung on poles over a patio | `light.*`, `switch.*` |
| `xmas` | a small ceramic Christmas tree | `switch.*` |
| blinds | `"blinds": true` on a window, or `{ "entity": "cover.x" }` | `cover.*` |

`python3 tools/home_setup.py --entities` lists your Home Assistant devices by room, so
you can copy the names.

## Pets

Each pet has a name, a kind (`dog` or `cat`), a coat colour, an optional chest patch and
a weight in pounds, which sets its size. Dogs follow you around the house and yard.
Cats follow when they feel like it. Press **F** beside one to pet it.

List them in the **Pets** tab of your control sheet (below), or under `"pets"` in
`home.json`, as a list, as a CSV file in your config folder (`"pets": "pets.csv"`), or as
the address of a sheet or script that returns them.

Colours can be hex (`#6b4428`) or words: `black`, `white`, `brown`, `chocolate`, `tan`,
`cream`, `golden`, `red`, `orange`, `ginger`, `gray`, `silver`, `blue`, `brindle`,
`fawn`, `merle`, `calico`, `tabby`, with `light` or `dark` in front if you like.

## The control sheet

One Google Sheet can run your house's settings, so you can change colours, pets and which
real switch each game switch follows from your phone, without touching JSON. Name it in
*your* config:

```sh
python3 tools/home_setup.py --control "https://docs.google.com/spreadsheets/d/YOUR_SHEET_ID/edit"
```

That address lives only in your own `~/.config/outonparole/home.json`. Anyone who clones
the game points at their own sheet (or none), so nobody's settings mix with anyone
else's. Start from the CSVs in [examples/control](../examples/control): import each into a
tab with the same name.

| tab | columns | what it sets |
|---|---|---|
| **Settings** | `key`, `value` | house-wide values; see the table below |
| **Rooms** | `room`, `wall_color`, `floor`, `floor_color` | each room's look, by the room's name in `home.json` |
| **Windows** | `room`, `side`, `count`, `width`, `blinds` | how many windows each outside wall has (0 to 4), N, E, S or W, and whether they get blinds |
| **Pets** | `name`, `kind`, `color`, `patch`, `weight_lb` | your dogs and cats |
| **Devices** | `name`, `entity` | the Home Assistant entity each switch follows (blank: the game only) |

A room listed in **Windows** gets exactly the windows listed for it: they're spread evenly
along the outside part of that wall, and a window that would cut into a door is left out
and reported. `count` works in `home.json` too:
`"windows": [ { "side": "N", "count": 2, "width": 3, "blinds": true } ]`. Use dropdowns
in the sheet (Data, Data validation) for `side`, `count` and `blinds` so nobody can mistype
them.

The sheet wins over `home.json` and `style.json` for anything it sets. The layout (rooms,
doors, furniture) stays in `home.json`.

| setting | value |
|---|---|
| `name` | the house's name |
| `exterior`, `trim`, `roof`, `ceiling`, `lawn`, `fence_color` | a colour: a word or `#hex` |
| `siding` | `stucco`, `wood`, `brick`, `plain` or `panel` |
| `roof_pitch`, `fence_height` | numbers (rise per run; feet) |
| `tv_size` | inches |
| `fish` | mollies in the tank, 1 to 8 |
| `sync_on_start` | `true` turns the house link on at start |
| `jellyfin_mirror_device`, `jellyfin_play_on_real_tv`, `jellyfin_types` | the TV's Jellyfin options |

The game reads the sheet each time it starts and keeps the last good copy for offline
play. Two ways to let it read the sheet:

- **Share it** as "Anyone with the link can view" and use its normal address. Each tab is
  read as CSV. A *Publish to web* link won't do, as it shows only one tab.
- **Keep it private** and serve it through [examples/control.gs](../examples/control.gs), an
  Apps Script web app that sends only those four tabs. Use its `/exec` address instead.

Either way, anyone with the address can read those tabs, so they hold room names, colours,
pets and entity names, and nothing else. Keys and passwords never go in the sheet. A
setting whose name looks like one (`token`, `api_key`, `password`) is refused, and a room
or device the sheet names but `home.json` lacks is reported by
`python3 tools/home_config.py`.

## The look

`style.json` sets colours by room name, with `"*"` for the rest:

```json
{ "exterior": "#5f86b5", "roof": "#4a4846", "trim": "#f4f1ea",
  "walls": { "Kitchen": "#efe6cf", "*": "#e8e0d0" },
  "floors": { "Kitchen": "tile", "Bedroom": "carpet", "*": "wood" } }
```

Floors are `wood`, `tile`, `carpet`, `concrete` or `vinyl`. `home.json`'s `"style"` can
also name an `https://` URL that returns this JSON, such as a Google Apps Script web app
published from a sheet. The game fetches it when it starts and keeps the last good copy
for when you're offline.

## In the game

- **Switch panels.** Stand at a room's switch plate (by its doorway) and the room's
  panel opens. **E**/**Q** or the mouse wheel picks a row, and **F** switches it.
- **Sync with the real house.** The dark panel inside the front door has the master
  switch. It starts **off** every time, so the game never touches your house unless you
  turn it on, or set `"sync_on_start": true`. While it's on:
  - your real lights, fans, blinds, fish tank light, TV power and door sensors show in
    the game, and change when they change;
  - switching something in the game switches the real one;
  - a device that's unplugged or offline shows **OFFLINE**.
- **The fish tank.** Stand at the tank for its light, or feed the mollies.
- **The TV.** Stand in front of it, or sit on the sofa (**F** at a seat, **Space** to get
  up) for a view of the screen and the remote. The library starts with *Continue
  watching*, *Recently added* and each of your libraries. Big ones open by first letter;
  shows open by season. Something you've started asks whether to **resume** or **play
  from the beginning**, and **Start over** restarts what's on. Sound gets louder the
  closer you are.
- **His phone.** **N** opens a home app anywhere: on foot, driving, or across town. Pick a
  room and switch its lights, fans and blinds. With the house link on, that switches the
  real ones, so the house can be ready before he gets there.
  - With `"jellyfin": { "mirror_device": "Fire TV" }` and the sync on, the game's TV
    follows whatever that Jellyfin client is playing.
  - Add `"play_on_real_tv": true` and what you pick in the game also starts on the real
    TV, if its Jellyfin app is open.

## Security

- **Keys stay in one file.** `secrets.json` is created with mode 600. The bridge refuses
  to start if other users can read it, and nothing prints a key.
- **Make keys just for the game.** Name them "Out on Parole" so you can revoke them on
  their own: a Home Assistant long-lived token (your profile, Security) and a Jellyfin
  API key (Dashboard, API Keys).
- **Nothing is contacted until you ask.** The link (`tools/home_bridge.py`) runs beside
  the game. It talks to Home Assistant only while the master switch is on, and to
  Jellyfin only when you open the library or the sync mirrors your TV.
- **Only your devices can be switched.** The bridge switches only entities named in your
  `home.json`, and never sensors.
- **The Jellyfin key never reaches the game.** The TV plays through a proxy on
  `127.0.0.1` that adds the key. The game only sees a one-time local address, so the
  key never appears in ffmpeg's command line.

## Requirements

Linux or macOS with `python3` and `ffmpeg`, launched from `./play`. Windows builds the
house and its virtual switches, but has no link or TV.

## Tests

```sh
python3 -m pytest -q tools/test_home_bridge.py   # the link against fake Home Assistant and Jellyfin servers
python3 -m pytest -q tools/test_home_config.py   # the control sheet, pets, colours and the doorway check
```
