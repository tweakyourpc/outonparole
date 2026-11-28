# Out on Parole trailer

A Showrig kit for an 85-second trailer. Showrig plans the cut and scores it.
EffectCraft makes the titles and the rolling credits, and FilmCraft edits and
renders the film. There is no narration: the music runs under on-screen titles.

## Footage

Every clip is recorded by the game itself from a script in `scripts/`, at
1920×1080. The capture binary is built with the `COPS_TEST` hooks: `OOP_AUTO`
drives the player's car on autopilot, `OOP_HEAT` sets a wanted level and
`OOP_GOD` keeps the player alive. The normal game binary is unchanged.
`--no-hud` gives clean frames.

    xvfb-run -a -s "-screen 0 1920x1080x24" sh trailer/record.sh           # every clip, on legion
    xvfb-run -a -s "-screen 0 1920x1080x24" sh trailer/record.sh chase     # one clip

Each clip takes about two minutes under software rendering. `london.osmcity`
is the City of London district from the picker library (© OpenStreetMap
contributors, ODbL).

## Film

`storyboard.json` holds the whole edit: scene order, titles, which part of each
clip plays, music, and the credits list. That list mirrors `CREDITS.md` and the
in-game Credits screen. Render and file it with:

    srw render trailer/storyboard.json --no-upload

The finished film is filed on legion under `~/Videos/Films/<date> Out on Parole/`
with the editable FilmCraft project. `--no-upload` keeps the small copy off Drive.

The game does not yet have a licence file, so the trailer says "built with
open-source tools" rather than calling the game open source.
