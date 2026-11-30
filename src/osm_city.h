#ifndef OSM_CITY_H
#define OSM_CITY_H

#include <stddef.h>
#include <stdint.h>

/* Signal nodes only mark junctions as signalised. Each signalised junction
   owns two groups (its two crossing axes); OSM_NO_GROUP means unsignalled. */
#define OSM_MAX_SIGNALS 8192
#define OSM_MAX_GROUPS 4096
#define OSM_NO_GROUP 0xFFFF
#define OSM_MAX_APPROACH 6

typedef struct { float x, z; } OsmPoint;

typedef struct {
    float height;
    OsmPoint *points;
    uint16_t count;
} OsmBuilding;

typedef struct {
    float width;
    OsmPoint *points;
    uint16_t count;
    uint8_t kind;
    int8_t oneway;
    char name[64];      /* OPC1 v2: bounded ASCII for the game's stroke font */
} OsmRoad;

typedef struct {
    float x, z;
    uint8_t phase;
} OsmSignal;

typedef struct {
    OsmPoint a, b;      /* drive from a to b */
    float speed;        /* m/s */
    float width;        /* m */
    uint16_t group;     /* traffic-signal group guarding b, OSM_NO_GROUP if none */
    float stop;         /* metres before b where traffic halts for the signal */
    int next[3];
    uint8_t nnext;
} OsmLane;

typedef struct {
    OsmPoint *points;   /* a surface parking lot's outline, open (last point != first) */
    uint16_t count;
} OsmLot;

typedef struct {
    double center_lat, center_lon;
    double south, west, north, east;
    double lat_to_m, lon_to_m;
    OsmBuilding *buildings;
    OsmRoad *roads;
    OsmSignal *signals;
    OsmLot *lots;
    uint32_t building_count, road_count, signal_count, lot_count;
} OsmCity;

/* Parse an OPC1 blob. The city owns all allocations until osm_city_free. */
int osm_city_parse(const void *blob, size_t size, OsmCity *city);
int osm_city_load_file(const char *path, OsmCity *city);
void osm_city_free(OsmCity *city);

/* Nearest point on any drivable polyline, with its unit tangent. */
int osm_city_nearest_road(const OsmCity *city, float x, float z, float radius,
                          float *out_x, float *out_z, float *out_tx, float *out_tz,
                          float *out_width);
const char *osm_city_street_name(const OsmCity *city, float x, float z, float radius);

typedef struct {
    float dx, dz;       /* outward unit vector from the junction along the road */
    float half_width;   /* m */
    float stop;         /* distance from the centre to this approach's stop line */
    int32_t road;       /* index into city->roads */
} OsmApproach;

typedef struct {
    float x, z;
    int32_t signal;     /* signalised junction ordinal (groups 2s, 2s+1), -1 if none */
    uint8_t napproach;
    OsmApproach approach[OSM_MAX_APPROACH];
} OsmJunction;

/* Places where three or more road directions meet, plus mid-block signals.
   Deterministic for a given city. Caller frees *out with osm_junctions_free. */
int osm_city_build_junctions(const OsmCity *city, OsmJunction **out, uint32_t *count);
void osm_junctions_free(OsmJunction *junctions);
/* 0 or 1: which of a signalised junction's two groups governs travel along (dx,dz). */
int osm_junction_axis(const OsmJunction *j, float dx, float dz);

/* Directed lane graph with one-way handling and junction links.
   Returns 1 on success; caller frees *lanes with osm_lanes_free. */
int osm_city_build_graph(const OsmCity *city, OsmLane **lanes, uint32_t *count);
void osm_lanes_free(OsmLane *lanes);

#endif
