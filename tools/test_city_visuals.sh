#!/bin/sh
# Run under an existing display or xvfb-run. Review the images after this passes.
set -eu
binary=${1:-./build/oop-test}
output=${2:-runs/city-review}
mkdir -p "$output/osm" "$output/procedural"
for mode in osm procedural; do
    set --
    if [ "$mode" = procedural ]; then set -- --city none; fi
    "$binary" --fast --seed 1 --size 1600x900 --script tools/city_review.txt \
        --shots "$output/$mode" "$@" > "$output/$mode.log" 2>&1
    for shot in day-street day-enter day-drive night-street night-map night-skyline day-skyline; do
        test -s "$output/$mode/$shot.png" || { echo "Missing $mode/$shot.png" >&2; exit 1; }
    done
    if [ "$mode" = osm ]; then
        rg -q 'osm city: assets/osm/manhattan.osmcity' "$output/$mode.log"
    else
        if rg -q 'osm city:' "$output/$mode.log"; then echo 'Procedural mode loaded OSM' >&2; exit 1; fi
    fi
done
echo "city-visual-captures-ok: $output (human or image review still required)"
