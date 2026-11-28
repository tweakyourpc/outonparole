#!/bin/sh
# Record trailer footage on the build worker. Builds a capture-only binary with the COPS_TEST hooks
# (OOP_AUTO autopilot, OOP_HEAT wanted level, OOP_GOD) and records each script to media/<name>.mp4 at 1080p.
#   trailer/record.sh [name...]      (run from the checkout root, under xvfb-run)
set -eu
cd "$(dirname "$0")/.."
bin=build/oop-trailer
if [ ! -x "$bin" ] || [ -n "$(find src -newer "$bin" -name '*.[ch]' | head -1)" ]; then
    make build/oop-test >/dev/null
    gcc -std=gnu11 -O2 -g -w -DCOPS_TEST -Isrc -Iraw/raylib/src \
        $(ls src/*.c | grep -v -e src/render.c -e src/fx.c) build/rel/render.c build/rel/fx.c build/rel/shaders.c \
        build/assets.c build/sfx.c build/rl-linuxtest/libraylib.a -o "$bin" -no-pie -lm -lpthread -ldl -lrt
fi
mkdir -p trailer/media
manhattan=assets/osm/manhattan.osmcity
london=${OOP_LONDON:-trailer/london.osmcity}
clip() {   # clip NAME SECONDS CITY [ENV...]
    name=$1 secs=$2 city=$3; shift 3
    [ $# -gt 0 ] && export "$@"
    echo "recording $name ($secs s)"
    "$bin" --seed 7 --no-hud --size 1920x1080 --require-city --city "$city" --script "trailer/scripts/$name.txt" \
        --seconds "$secs" --record "trailer/media/$name.mp4" > "trailer/media/$name.log" 2>&1
    unset OOP_AUTO OOP_HEAT OOP_GOD 2>/dev/null || true
}
all="$*"
run() { case " $all " in *" $1 "*|"  ") return 0;; esac; [ -z "$all" ]; }
run aerial-day && clip aerial-day 10 $manhattan
run drive-day && clip drive-day 11 $manhattan OOP_AUTO=r
run junction && clip junction 9 $manhattan
run timelapse && clip timelapse 10 $manhattan
run rain-night && clip rain-night 10 $manhattan OOP_AUTO=r
run chase && clip chase 13 $manhattan OOP_AUTO=r OOP_HEAT=3 OOP_GOD=1
run views && clip views 13 $manhattan OOP_AUTO=r
run skyline-cyber && clip skyline-cyber 9 $manhattan
run london && clip london 9 "$london"
run onfoot && clip onfoot 8 $manhattan
exit 0
