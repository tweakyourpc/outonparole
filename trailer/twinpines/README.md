# Twin Pines Mall, 88 mph: the side-mission promo

A 48-second promo of the Hill Valley side mission. It opens on an animated chrome title, plays the
game's own Twin Pines Mall cutscene, then cuts the chase: Cash boards under fire, outruns the gunmen
and hits 88 in the time machine. It closes on the fire trails at 6:00 a.m. and an end card. All
footage is the real game, recorded headless. The score is synthesised by `trailer/promo/score.py`
from oscillators and noise. The edit is a FilmCraft project, and FilmCraft exports it.

On legion, from a work folder holding `rec88.sh`, `cut88.py` and `scripts/`, with the game build
synced to `~/Projects/OutOnParole-NeoForge` and the Hill Valley district in the city library:

    ./rec88.sh intro 23 intro --no-hud
    ./rec88.sh chase 32 chase --no-hud
    ./rec88.sh chasehud 32 chasehud
    ../oop-promo/.venv/bin/python cut88.py      # cards, speedometer insert, score, FilmCraft project, export

`cut88.py --cards` renders only the title sequences, and `--no-export` builds the project without
exporting. `FILMCRAFT_CLI` and `CUT88_PROJECT` override the CLI and the project path.
