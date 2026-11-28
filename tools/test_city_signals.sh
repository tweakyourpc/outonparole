#!/bin/sh
# Junction signals and street signs in a real city: review shots plus a traffic run.
# Run under an existing display or xvfb-run, then view the images in $output.
set -eu
binary=${1:-./build/oop-test}
city=${2:-assets/osm/manhattan.osmcity}
output=${3:-runs/city-signals}
mkdir -p "$output"
"$binary" --fast --seed 1 --size 1280x720 --require-city --city "$city" \
    --script tools/signals_review.txt --shots "$output" > "$output/review.log" 2>&1
OOP_SIGNAL_TRACE=1 "$binary" --fast --seed 1 --size 640x360 --require-city --city "$city" \
    --script tools/signals_traffic.txt > "$output/traffic.log" 2>&1
python3 - "$output/review.log" "$output/traffic.log" <<'PY'
import re
import sys
review, traffic = (open(p).read() for p in sys.argv[1:3])
m = re.search(r"osm city: (\d+) junctions, (\d+) signal groups, (\d+) street-sign posts, (\d+) names", review)
assert m, "no junction summary in review log"
junctions, groups, posts, names = map(int, m.groups())
assert junctions > 0 and groups > 0 and posts > 0 and names > 0, m.group(0)
rows = re.findall(r"signals: crossed (\d+) ran_red (\d+) waiting_at_red (\d+)", traffic)
assert rows, "no signal trace in traffic log"
crossed, ran_red = int(rows[-1][0]), int(rows[-1][1])
waited = max(int(r[2]) for r in rows)
assert crossed > 0 and waited > 0, rows[-1]
print(f"city-signals-ok: {junctions} junctions, {groups} groups, {posts} sign posts, {names} names; "
      f"traffic crossed {crossed} stop lines ({ran_red} on red), up to {waited} waiting at a red")
PY
