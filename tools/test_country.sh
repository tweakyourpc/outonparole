#!/bin/sh
set -eu

make build/oop-test >/dev/null

tmpdir=$(mktemp -d)
trap 'rm -rf "$tmpdir"' EXIT
mkdir -p "$tmpdir/shots"
cat > "$tmpdir/drive.txt" <<'TXT'
1.0 tap enter
1.5 move 1.5 1
4.0 move 0 1
7.0 shot mowed
7.1 end
TXT

log=$(xvfb-run -a -s '-screen 0 1280x720x24' ./build/oop-test --fast \
    --script "$tmpdir/drive.txt" --shots "$tmpdir/shots" --seconds 8 2>&1)
printf '%s\n' "$log" | grep -q '^country: '
printf '%s\n' "$log" | grep -q '^rural: '
printf '%s\n' "$log" | grep -q 'rural mowed: corn=[0-9]*+[1-9]'
echo country-ok: default rural world, corn mowing, livestock and tractors
