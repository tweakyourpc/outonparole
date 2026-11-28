#!/bin/sh
# Start (or stop) a private Xvfb display with one ArtCraft app in it, on a clean profile, with its control port.
#   appsession.sh start DISPLAY APP PORT [ARGS...]   APP: filmcraft|wordcraft|photocraft|effectcraft
#   appsession.sh stop DISPLAY
# Run from the promo work folder on legion (apps/, sess/). Each start gets a fresh profile in sess/home-APP. Geometry matches the in-game laptop (1280x760 * 1.5).
set -eu
cmd=$1 disp=$2
here=$(pwd)
if [ "$cmd" = stop ]; then
    for p in $(cat "sess/pids.$disp" 2>/dev/null); do kill "$p" 2>/dev/null || true; done
    rm -f "sess/pids.$disp"; exit 0
fi
app=$3 port=$4; shift 4
home="$here/sess/home-$app"
rm -rf "$home"; mkdir -p "$home/Documents/Out on Parole"     # a fresh profile: no recovered drafts, no history
if [ ! -e "/tmp/.X$disp-lock" ]; then
    Xvfb ":$disp" -screen 0 1920x1140x24 -nolisten tcp >/dev/null 2>&1 &
    echo $! >> "sess/pids.$disp"
    sleep 1.5
fi
upper=$(echo "$app" | tr a-z A-Z)
tok=$(head -c32 /dev/urandom | od -An -tx1 | tr -d ' \n')
echo "$tok" > "sess/$app.token"
img=$(ls apps/$app-*.AppImage | head -1)
env HOME="$home" XDG_CONFIG_HOME="$home/.config" XDG_DATA_HOME="$home/.local/share" XDG_CACHE_HOME="$home/.cache" "${upper}_CONTROL_TOKEN=$tok" DISPLAY=":$disp" APPIMAGE_EXTRACT_AND_RUN=1 \
    "$img" --control "$port" "$@" > "sess/$app.log" 2>&1 &
echo $! >> "sess/pids.$disp"
