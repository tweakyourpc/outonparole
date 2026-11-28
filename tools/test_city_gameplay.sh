#!/bin/sh
# Use an existing display or xvfb-run; the caller owns capture storage.
set -eu
binary=${1:-./build/oop-test}
city=${2:-assets/osm/manhattan.osmcity}
output=${3:-runs/city-gameplay}
mkdir -p "$output"
"$binary" --fast --require-city --city "$city" --hours 12 --seed 1 --size 1280x720 \
    --script tools/city_drive.txt --shots "$output" > "$output/game.log" 2>&1
python3 - "$output/game.log" <<'PY'
import math
import re
import sys
states = {}
for line in open(sys.argv[1]):
    match = re.fullmatch(r"state (.*): car=(-?\d+) x=(-?[\d.]+) z=(-?[\d.]+) speed=(-?[\d.]+)\n", line)
    if match:
        name, car, x, z, speed = match.groups()
        states[name] = (int(car), float(x), float(z), float(speed))
assert set(states) == {"before", "walked", "in-car", "drove"}, states
a, b, c, d = (states[k] for k in ("before", "walked", "in-car", "drove"))
walked = math.dist(a[1:3], b[1:3])
driven = math.dist(c[1:3], d[1:3])
assert a[0] == b[0] == -1 and walked > 1, states
assert c[0] >= 0 and d[0] == c[0] and driven > 5 and d[3] > 2, states
print(f"city-gameplay-ok: walked {walked:.1f} m, entered car {c[0]}, drove {driven:.1f} m at {d[3]:.1f} m/s")
PY
