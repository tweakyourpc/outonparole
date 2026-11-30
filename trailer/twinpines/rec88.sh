#!/bin/sh
# Record one take of the Twin Pines promo with the synced game build on legion.
#   rec88.sh NAME SECONDS SCRIPT [GAME ARGS...]   ->  media/g-NAME.mp4 (+ .log)
# Each take starts from a fresh save with only the time machine unlocked, so the mission plays from the top.
set -eu
W=$(cd "$(dirname "$0")" && pwd)
name=$1 secs=$2 script=$3; shift 3
C=$(ls ~/.local/share/outonparole/cities/city-bcb6d61076073d5a5b93.osmcity)
d=$(mktemp -d); mkdir -p "$d/outonparole"; echo delorean > "$d/outonparole/unlocks.txt"
cd ~/Projects/OutOnParole-NeoForge
XDG_DATA_HOME=$d nice xvfb-run -a -s "-screen 0 1920x1080x24" build/oop-test --seed 7 --city "$C" --city-name Hill_Valley \
    --hours 13 --size 1920x1080 --require-city --weather clear --view auto --driving easy "$@" \
    --script "$W/scripts/$script.txt" --seconds "$secs" --record "$W/media/g-$name.mp4" > "$W/media/g-$name.log" 2>&1 || true
rm -rf "$d"
echo "$name: $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$W/media/g-$name.mp4") s; $(grep -E 'twinpines|timejump' "$W/media/g-$name.log" | tr '\n' ' ')"
