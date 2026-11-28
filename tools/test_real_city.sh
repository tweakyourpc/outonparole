#!/bin/sh
set -eu

python3 tools/test_osm_city_pack.py
python3 tools/test_city_library.py

tmpdir=$(mktemp -d)
trap 'rm -rf "$tmpdir"' EXIT

gcc -std=c11 -Wall -Wextra -Isrc -o "$tmpdir/real-sky" \
    src/real_sky.c tools/test_real_sky.c -lm
"$tmpdir/real-sky"

gcc -std=gnu11 -Wall -Wextra -Isrc -Iraw/raylib/src src/environment.c tools/test_environment.c -lm -o "$tmpdir/environment"
"$tmpdir/environment"

gcc -std=gnu11 -Wall -Wextra -Isrc src/osm_city.c tools/test_city_names.c -lm -o "$tmpdir/city-names"
"$tmpdir/city-names"

gcc -std=gnu11 -Wall -Wextra -Wno-unused-parameter -Isrc -o "$tmpdir/osm-city" \
    src/osm_city.c -xc - -lm <<'C'
#include <stdio.h>
#include "osm_city.h"
int main(int argc, char **argv)
{
    OsmCity c;
    OsmLane *lanes = NULL;
    uint32_t count = 0;
    uint32_t linked = 0;
    float max_speed = 0.0f;
    static uint8_t seen[65536];
    if (argc != 2 || !osm_city_load_file(argv[1], &c)) return 1;
    if (!osm_city_build_graph(&c, &lanes, &count) || !count) return 2;
    for (uint32_t i = 0; i < count; i++) {
        if (lanes[i].nnext) linked++;
        if (lanes[i].speed > max_speed) max_speed = lanes[i].speed;
        if (lanes[i].group != OSM_NO_GROUP) seen[lanes[i].group] = 1;
    }
    if (linked < count / 4) return 3;
    if (c.signal_count > OSM_MAX_SIGNALS) return 4;
    for (uint32_t g = OSM_MAX_GROUPS; g < 65536; g++) if (seen[g]) return 5;
    if (max_speed < 21.5f) return 6; /* motorway must decode to 22 m/s */
    printf("osm-city-ok: %u buildings, %u roads, %u signals, %u lanes, %u linked, max speed %.1f m/s\n",
           c.building_count, c.road_count, c.signal_count, count, linked, max_speed);
    osm_lanes_free(lanes);
    osm_city_free(&c);
    return 0;
}
C
"$tmpdir/osm-city" assets/osm/manhattan.osmcity
