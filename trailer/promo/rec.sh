#!/bin/sh
# Record one promo take with the capture binary, in the legion build copy.
#   rec.sh NAME SECONDS [WORLD_ARGS...]   (script: trailer/promo/scripts/NAME.txt, out: $PROMO/media/g-NAME.mp4)
# The laptop desktop comes from a stub ~/Applications, so HOME points at $PROMO/stubhome for the take.
set -eu
name=$1 secs=$2; shift 2
PROMO=${PROMO:-$HOME/showrig-worker/inputs/oop-promo}
cd /tmp/oop-readable.31XzJv
[ $# -gt 0 ] || set -- --world country
mkdir -p "$PROMO/media"
HOME="$PROMO/stubhome" xvfb-run -a -s "-screen 0 1920x1080x24" build/oop-trailer --seed 7 --no-hud --size 1920x1080 \
    "$@" --script "trailer/promo/scripts/$name.txt" --seconds "$secs" --record "$PROMO/media/g-$name.mp4" \
    > "$PROMO/media/g-$name.log" 2>&1
echo "recorded $name: $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$PROMO/media/g-$name.mp4") s"
