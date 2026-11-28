#include "osm_city.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void u32(unsigned char *p, uint32_t v) { memcpy(p, &v, 4); }
static void u16(unsigned char *p, uint16_t v) { memcpy(p, &v, 2); }
static void f32(unsigned char *p, float v) { memcpy(p, &v, 4); }

int main(void)
{
    unsigned char blob[256] = {0};
    memcpy(blob, "OPC1", 4);
    u32(blob + 4, 1); u32(blob + 80, 1);
    blob[88] = 5;
    f32(blob + 92, 6); u16(blob + 96, 2); f32(blob + 106, 20);
    OsmCity city;
    assert(osm_city_parse(blob, 114, &city));
    assert(!osm_city_street_name(&city, 10, 1, 20));
    osm_city_free(&city);
    u32(blob + 4, 2); u16(blob + 114, 9); memcpy(blob + 116, "Test Road", 9);
    assert(osm_city_parse(blob, 125, &city));
    assert(!strcmp(osm_city_street_name(&city, 10, 1, 20), "Test Road"));
    assert(!osm_city_street_name(&city, 300, 300, 20));
    osm_city_free(&city);
    for (size_t n = 0; n < 125; n++) assert(!osm_city_parse(blob, n, &city));
    assert(!osm_city_parse(blob, 126, &city));
    u16(blob + 114, 64);
    assert(!osm_city_parse(blob, 180, &city));
    u16(blob + 114, 9); blob[117] = 1;
    assert(!osm_city_parse(blob, 125, &city));
    puts("city-names-ok: v1, v2, truncation, length and character checks");
}
