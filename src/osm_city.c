#include "osm_city.h"

#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    const unsigned char *base;
    size_t size;
    size_t off;
} Reader;

static int need(Reader *r, size_t n)
{
    if (r->off > r->size || n > r->size - r->off) return 0;
    return 1;
}

static uint32_t ru32(Reader *r)
{
    uint32_t v = 0;
    if (need(r, sizeof v)) memcpy(&v, r->base + r->off, sizeof v);
    r->off += sizeof v;
    return v;
}

static uint16_t ru16(Reader *r)
{
    uint16_t v = 0;
    if (need(r, sizeof v)) memcpy(&v, r->base + r->off, sizeof v);
    r->off += sizeof v;
    return v;
}

static float rf32(Reader *r)
{
    float v = 0.0f;
    if (need(r, sizeof v)) memcpy(&v, r->base + r->off, sizeof v);
    r->off += sizeof v;
    return v;
}

static double rf64(Reader *r)
{
    double v = 0.0;
    if (need(r, sizeof v)) memcpy(&v, r->base + r->off, sizeof v);
    r->off += sizeof v;
    return v;
}

static OsmPoint *read_points(Reader *r, uint16_t n)
{
    if (!n || !need(r, (size_t)n * 8)) return NULL;
    OsmPoint *pts = calloc(n, sizeof *pts);
    if (!pts) return NULL;
    for (uint16_t i = 0; i < n; i++) {
        pts[i].x = rf32(r);
        pts[i].z = rf32(r);
    }
    return pts;
}

static void free_city(OsmCity *city)
{
    if (city->buildings) for (uint32_t i = 0; i < city->building_count; i++) free(city->buildings[i].points);
    if (city->roads) for (uint32_t i = 0; i < city->road_count; i++) free(city->roads[i].points);
    free(city->buildings);
    free(city->roads);
    free(city->signals);
    if (city->lots) for (uint32_t i = 0; i < city->lot_count; i++) free(city->lots[i].points);
    free(city->lots);
    memset(city, 0, sizeof *city);
}

int osm_city_parse(const void *blob, size_t size, OsmCity *city)
{
    memset(city, 0, sizeof *city);
    Reader r = {blob, size, 0};
    if (!need(&r, 12) || memcmp(r.base, "OPC1", 4)) return 0;
    r.off = 4;
    uint32_t version = ru32(&r);
    ru32(&r);
    if (version < 1 || version > 3) return 0;

    city->center_lat = rf64(&r);
    city->center_lon = rf64(&r);
    city->south = rf64(&r);
    city->west = rf64(&r);
    city->north = rf64(&r);
    city->east = rf64(&r);
    city->lat_to_m = rf64(&r);
    city->lon_to_m = rf64(&r);
    city->building_count = ru32(&r);
    city->road_count = ru32(&r);
    city->signal_count = ru32(&r);
    if (city->building_count > 100000 || city->road_count > 100000 || city->signal_count > 100000) return 0;

    uint32_t stored_signals = city->signal_count;
    uint32_t keep_signals = stored_signals < OSM_MAX_SIGNALS ? stored_signals : OSM_MAX_SIGNALS;
    city->signal_count = keep_signals;
    city->buildings = calloc(city->building_count ? city->building_count : 1, sizeof *city->buildings);
    city->roads = calloc(city->road_count ? city->road_count : 1, sizeof *city->roads);
    city->signals = calloc(keep_signals ? keep_signals : 1, sizeof *city->signals);
    if (!city->buildings || !city->roads || !city->signals) goto fail;

    for (uint32_t i = 0; i < city->building_count; i++) {
        city->buildings[i].height = rf32(&r);
        city->buildings[i].count = ru16(&r);
        city->buildings[i].points = read_points(&r, city->buildings[i].count);
        if (!city->buildings[i].points) goto fail;
    }
    for (uint32_t i = 0; i < city->road_count; i++) {
        if (!need(&r, 10)) goto fail;
        city->roads[i].kind = r.base[r.off++];
        city->roads[i].oneway = (int8_t)r.base[r.off++];
        r.off += 2; /* flags */
        city->roads[i].width = rf32(&r);
        city->roads[i].count = ru16(&r);
        city->roads[i].points = read_points(&r, city->roads[i].count);
        if (!city->roads[i].points) goto fail;
        if (version >= 2) {
            if (!need(&r, 2)) goto fail;
            uint16_t len = ru16(&r);
            if (len >= sizeof city->roads[i].name || !need(&r, len)) goto fail;
            for (uint16_t k = 0; k < len; k++) {
                unsigned char ch = r.base[r.off++];
                if (ch < 32 || ch > 126) goto fail;
                city->roads[i].name[k] = (char)ch;
            }
        }
    }
    for (uint32_t i = 0; i < stored_signals; i++) {
        if (!need(&r, 12)) goto fail;
        float x = rf32(&r), z = rf32(&r);
        uint8_t phase = r.base[r.off];
        r.off += 4;
        if (i < keep_signals) {
            city->signals[i].x = x;
            city->signals[i].z = z;
            city->signals[i].phase = phase;
        }
    }
    if (version >= 3) {        /* surface parking lots */
        if (!need(&r, 4)) goto fail;
        uint32_t n = ru32(&r);
        if (n > 20000) goto fail;
        city->lots = calloc(n ? n : 1, sizeof *city->lots);
        if (!city->lots) goto fail;
        for (uint32_t i = 0; i < n; i++) {
            if (!need(&r, 2)) goto fail;
            city->lot_count = i + 1;
            city->lots[i].count = ru16(&r);
            city->lots[i].points = read_points(&r, city->lots[i].count);
            if (!city->lots[i].points) goto fail;
        }
    }
    if (r.off != size) goto fail;
    return 1;

fail:
    free_city(city);
    return 0;
}

int osm_city_load_file(const char *path, OsmCity *city)
{
    memset(city, 0, sizeof *city);
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    if (fseek(f, 0, SEEK_END) != 0) { fclose(f); return 0; }
    long n = ftell(f);
    if (n <= 0 || fseek(f, 0, SEEK_SET) != 0) { fclose(f); return 0; }
    void *buf = malloc((size_t)n);
    if (!buf) { fclose(f); return 0; }
    size_t got = fread(buf, 1, (size_t)n, f);
    fclose(f);
    int ok = got == (size_t)n && osm_city_parse(buf, got, city);
    free(buf);
    return ok;
}

void osm_city_free(OsmCity *city)
{
    free_city(city);
}

static int nearest_road(const OsmCity *city, float x, float z, float radius,
                          float *out_x, float *out_z, float *out_tx, float *out_tz,
                          float *out_width, const char **name, int *out_road)
{
    float best = radius * radius;
    int found = 0;
    float bx = 0, bz = 0, btx = 0, btz = 0, bw = 0;
    for (uint32_t i = 0; i < city->road_count; i++) {
        const OsmRoad *road = &city->roads[i];
        for (uint16_t j = 0; j + 1 < road->count; j++) {
            float ax = road->points[j].x, az = road->points[j].z;
            float cx = road->points[j + 1].x, cz = road->points[j + 1].z;
            float dx = cx - ax, dz = cz - az;
            float len2 = dx * dx + dz * dz;
            if (len2 < 1e-6f) continue;
            float t = ((x - ax) * dx + (z - az) * dz) / len2;
            if (t < 0.0f) t = 0.0f;
            else if (t > 1.0f) t = 1.0f;
            float px = ax + dx * t, pz = az + dz * t;
            float d2 = (x - px) * (x - px) + (z - pz) * (z - pz);
            if (d2 >= best) continue;
            best = d2;
            bx = px; bz = pz;
            float inv = 1.0f / sqrtf(len2);
            btx = dx * inv; btz = dz * inv;
            bw = road->width;
            if (name) *name = road->name;
            if (out_road) *out_road = (int)i;
            found = 1;
        }
    }
    if (found) {
        *out_x = bx; *out_z = bz;
        *out_tx = btx; *out_tz = btz;
        *out_width = bw;
    }
    return found;
}

int osm_city_nearest_road(const OsmCity *city, float x, float z, float radius,
                          float *out_x, float *out_z, float *out_tx, float *out_tz,
                          float *out_width)
{
    return nearest_road(city, x, z, radius, out_x, out_z, out_tx, out_tz, out_width, NULL, NULL);
}

const char *osm_city_street_name(const OsmCity *city, float x, float z, float radius)
{
    float rx, rz, tx, tz, w;
    const char *name = NULL;
    if (!nearest_road(city, x, z, radius, &rx, &rz, &tx, &tz, &w, &name, NULL) || !name[0]) return NULL;
    return name;
}

/* Indexed by the sorted ROAD_KINDS order in tools/osm_city_pack.py:
   living_street, motorway, motorway_link, primary, primary_link, residential,
   secondary, secondary_link, service, tertiary, tertiary_link, trunk,
   trunk_link, unclassified. */
static float speed_for_kind(uint8_t kind)
{
    static const float speeds[] = {
        5.0f, 22.0f, 8.0f, 17.0f, 11.0f, 6.0f, 10.0f, 6.0f,
        4.0f, 8.0f, 5.0f, 19.0f, 12.0f, 6.0f,
    };
    const size_t n = sizeof speeds / sizeof speeds[0];
    return kind < n ? speeds[kind] : 7.0f;
}

/* ---- junctions

   Every road vertex is a record. Records within 2.5 m form a node; a node
   where three or more distinct road directions leave is a junction candidate.
   Candidates within 10 m merge, so a dual carriageway crossing becomes one
   junction. Approach directions are measured from the junction centre to the
   first vertex outside it, so short internal links never count as approaches. */

typedef struct { float x, z; int32_t road; uint16_t vert; } VRec;
typedef struct { int64_t key; int idx; } CellKey;

static int uf_find(int *p, int i)
{
    while (p[i] != i) { p[i] = p[p[i]]; i = p[i]; }
    return i;
}

static void uf_join(int *p, int a, int b)
{
    a = uf_find(p, a); b = uf_find(p, b);
    if (a != b) { if (a < b) p[b] = a; else p[a] = b; }
}

static int64_t cell_key(int cx, int cz) { return ((int64_t)cx << 32) ^ (int64_t)(uint32_t)cz; }

static int cmp_cell(const void *a, const void *b)
{
    const CellKey *x = a, *y = b;
    if (x->key != y->key) return x->key < y->key ? -1 : 1;
    return x->idx - y->idx;
}

/* First entry with key >= k. */
static size_t cell_lower(const CellKey *keys, size_t n, int64_t k)
{
    size_t lo = 0, hi = n;
    while (lo < hi) { size_t m = (lo + hi) / 2; if (keys[m].key < k) lo = m + 1; else hi = m; }
    return lo;
}

typedef struct { CellKey *keys; size_t n; float cell; } PointGrid;

static int grid_make(PointGrid *g, const float *xs, const float *zs, size_t n, float cell)
{
    g->n = n; g->cell = cell;
    g->keys = malloc((n ? n : 1) * sizeof *g->keys);
    if (!g->keys) return 0;
    for (size_t i = 0; i < n; i++)
        g->keys[i] = (CellKey){ cell_key((int)floorf(xs[i] / cell), (int)floorf(zs[i] / cell)), (int)i };
    qsort(g->keys, n, sizeof *g->keys, cmp_cell);
    return 1;
}

/* Calls fn for every point whose cell neighbours (x,z); radius must not exceed the cell size. */
#define GRID_EACH(g, X, Z, IDX, BODY) do { \
    int gcx_ = (int)floorf((X) / (g)->cell), gcz_ = (int)floorf((Z) / (g)->cell); \
    for (int ox_ = -1; ox_ <= 1; ox_++) for (int oz_ = -1; oz_ <= 1; oz_++) { \
        int64_t k_ = cell_key(gcx_ + ox_, gcz_ + oz_); \
        for (size_t q_ = cell_lower((g)->keys, (g)->n, k_); q_ < (g)->n && (g)->keys[q_].key == k_; q_++) { \
            int IDX = (g)->keys[q_].idx; BODY \
        } \
    } } while (0)

static void approach_add(OsmJunction *j, float dx, float dz, float hw, int road, const OsmCity *city)
{
    for (int k = 0; k < j->napproach; k++) {
        OsmApproach *a = &j->approach[k];
        if (a->dx * dx + a->dz * dz > 0.94f) {
            if (hw > a->half_width) a->half_width = hw;
            if (!city->roads[a->road].name[0] && city->roads[road].name[0]) a->road = road;
            return;
        }
    }
    if (j->napproach >= OSM_MAX_APPROACH) return;
    j->approach[j->napproach++] = (OsmApproach){ dx, dz, hw, 0, road };
}

/* Approaches leaving centre (cx,cz) for the records in members[]. */
static void gather_approaches(const OsmCity *city, const VRec *recs, const int *members, int nm,
                              float cx, float cz, float rw, OsmJunction *j)
{
    j->napproach = 0;
    for (int m = 0; m < nm; m++) {
        const VRec *r = &recs[members[m]];
        const OsmRoad *road = &city->roads[r->road];
        for (int dir = -1; dir <= 1; dir += 2) {
            int k = (int)r->vert + dir;
            while (k >= 0 && k < road->count &&
                   hypotf(road->points[k].x - cx, road->points[k].z - cz) < rw) k += dir;
            if (k < 0 || k >= road->count) continue;
            float dx = road->points[k].x - cx, dz = road->points[k].z - cz;
            float len = hypotf(dx, dz);
            if (len < 0.5f) continue;
            approach_add(j, dx / len, dz / len, fmaxf(1.5f, road->width * 0.5f), r->road, city);
        }
    }
}

static void approach_stops(OsmJunction *j)
{
    for (int k = 0; k < j->napproach; k++) {
        OsmApproach *a = &j->approach[k];
        float cross = 0;
        for (int o = 0; o < j->napproach; o++) {
            const OsmApproach *b = &j->approach[o];
            if (fabsf(a->dx * b->dx + a->dz * b->dz) < 0.72f && b->half_width > cross) cross = b->half_width;
        }
        a->stop = (cross > 0 ? cross : 0.5f) + 1.5f;
    }
}

int osm_junction_axis(const OsmJunction *j, float dx, float dz)
{
    float len = hypotf(dx, dz);
    if (len < 1e-6f || !j->napproach) return 0;
    return fabsf((dx * j->approach[0].dx + dz * j->approach[0].dz) / len) >= 0.7071f ? 0 : 1;
}

void osm_junctions_free(OsmJunction *junctions) { free(junctions); }

int osm_city_build_junctions(const OsmCity *city, OsmJunction **out, uint32_t *count)
{
    *out = NULL; *count = 0;
    size_t nrec = 0;
    for (uint32_t i = 0; i < city->road_count; i++) nrec += city->roads[i].count;
    VRec *recs = malloc((nrec ? nrec : 1) * sizeof *recs);
    float *xs = malloc((nrec ? nrec : 1) * sizeof *xs), *zs = malloc((nrec ? nrec : 1) * sizeof *zs);
    int *node = malloc((nrec ? nrec : 1) * sizeof *node);
    int *order = malloc((nrec ? nrec : 1) * sizeof *order);
    int *start = malloc((nrec + 1) * sizeof *start);
    OsmJunction *cand = calloc(nrec ? nrec : 1, sizeof *cand);
    int *cand_node = malloc((nrec ? nrec : 1) * sizeof *cand_node);
    PointGrid g = { 0 }, cg = { 0 };
    int *cpar = NULL, *grp_members = NULL;
    float *cx = NULL, *cz = NULL;
    OsmJunction *res = NULL;
    int ok = 0;
    if (!recs || !xs || !zs || !node || !order || !start || !cand || !cand_node) goto done;

    size_t n = 0;
    for (uint32_t i = 0; i < city->road_count; i++)
        for (uint16_t k = 0; k < city->roads[i].count; k++) {
            recs[n] = (VRec){ city->roads[i].points[k].x, city->roads[i].points[k].z, (int32_t)i, k };
            xs[n] = recs[n].x; zs[n] = recs[n].z; node[n] = (int)n; n++;
        }
    if (!grid_make(&g, xs, zs, n, 2.5f)) goto done;
    for (size_t i = 0; i < n; i++)
        GRID_EACH(&g, xs[i], zs[i], o, {
            if ((size_t)o > i && hypotf(xs[o] - xs[i], zs[o] - zs[i]) < 2.5f) uf_join(node, (int)i, o);
        });

    /* Bucket records by node root (counting sort on root index). */
    for (size_t i = 0; i <= n; i++) start[i] = 0;
    for (size_t i = 0; i < n; i++) start[uf_find(node, (int)i) + 1]++;
    for (size_t i = 0; i < n; i++) start[i + 1] += start[i];
    {
        int *fill = calloc(n ? n : 1, sizeof *fill);
        if (!fill) goto done;
        for (size_t i = 0; i < n; i++) { int r = uf_find(node, (int)i); order[start[r] + fill[r]++] = (int)i; }
        free(fill);
    }

    size_t nc = 0;
    for (size_t r = 0; r < n; r++) {
        int nm = start[r + 1] - start[r];
        if (!nm) continue;
        float sx = 0, sz = 0, hw = 0;
        for (int m = 0; m < nm; m++) {
            const VRec *v = &recs[order[start[r] + m]];
            sx += v->x; sz += v->z;
            hw = fmaxf(hw, city->roads[v->road].width * 0.5f);
        }
        OsmJunction j = { .x = sx / nm, .z = sz / nm, .signal = -1 };
        gather_approaches(city, recs, order + start[r], nm, j.x, j.z, fmaxf(6.0f, hw + 2.0f), &j);
        if (j.napproach < 3) continue;
        cand[nc] = j;
        cand_node[nc++] = (int)r;
    }

    /* Merge nearby candidates into one junction. */
    cx = malloc((nc ? nc : 1) * sizeof *cx); cz = malloc((nc ? nc : 1) * sizeof *cz);
    cpar = malloc((nc ? nc : 1) * sizeof *cpar);
    grp_members = malloc((n ? n : 1) * sizeof *grp_members);
    res = calloc(nc + city->signal_count + 1, sizeof *res);
    if (!cx || !cz || !cpar || !grp_members || !res) goto done;
    for (size_t i = 0; i < nc; i++) { cx[i] = cand[i].x; cz[i] = cand[i].z; cpar[i] = (int)i; }
    if (!grid_make(&cg, cx, cz, nc, 10.0f)) goto done;
    for (size_t i = 0; i < nc; i++)
        GRID_EACH(&cg, cx[i], cz[i], o, {
            if ((size_t)o > i && hypotf(cx[o] - cx[i], cz[o] - cz[i]) < 10.0f) uf_join(cpar, (int)i, o);
        });

    uint32_t nj = 0;
    for (size_t root = 0; root < nc; root++) {
        if (uf_find(cpar, (int)root) != (int)root) continue;
        float sx = 0, sz = 0, hw = 0;
        int members = 0, nm = 0;
        for (size_t i = root; i < nc; i++) if (uf_find(cpar, (int)i) == (int)root) { sx += cx[i]; sz += cz[i]; members++; }
        OsmJunction j = { .x = sx / members, .z = sz / members, .signal = -1 };
        float spread = 0;
        for (size_t i = root; i < nc; i++) {
            if (uf_find(cpar, (int)i) != (int)root) continue;
            spread = fmaxf(spread, hypotf(cx[i] - j.x, cz[i] - j.z));
            int r = cand_node[i];
            for (int m = start[r]; m < start[r + 1]; m++) {
                grp_members[nm++] = order[m];
                hw = fmaxf(hw, city->roads[recs[order[m]].road].width * 0.5f);
            }
        }
        gather_approaches(city, recs, grp_members, nm, j.x, j.z, spread + fmaxf(6.0f, hw + 2.0f), &j);
        if (j.napproach < 3) continue;
        approach_stops(&j);
        res[nj++] = j;
    }

    /* Signal nodes mark the nearest junction; isolated ones become mid-block crossings. */
    int32_t nsig = 0;
    for (uint32_t s = 0; s < city->signal_count; s++) {
        float x = city->signals[s].x, z = city->signals[s].z;
        int best = -1;
        float bd = 22.0f;
        for (uint32_t k = 0; k < nj; k++) {
            float d = hypotf(res[k].x - x, res[k].z - z);
            if (d < bd) { bd = d; best = (int)k; }
        }
        if (best < 0) {
            float px, pz, tx, tz, w;
            int road = -1;
            if (!nearest_road(city, x, z, 12.0f, &px, &pz, &tx, &tz, &w, NULL, &road)) continue;
            bool near = false;
            for (uint32_t k = 0; k < nj && !near; k++) near = hypotf(res[k].x - px, res[k].z - pz) < 18.0f;
            if (near) continue;
            OsmJunction j = { .x = px, .z = pz, .signal = -1, .napproach = 2 };
            float hw = fmaxf(1.5f, w * 0.5f);
            j.approach[0] = (OsmApproach){ tx, tz, hw, 2.0f, road };
            j.approach[1] = (OsmApproach){ -tx, -tz, hw, 2.0f, road };
            res[nj] = j;
            best = (int)nj++;
        }
        if (res[best].signal < 0 && nsig < OSM_MAX_GROUPS / 2) res[best].signal = nsig++;
    }

    *out = res;
    *count = nj;
    res = NULL;
    ok = 1;
done:
    free(recs); free(xs); free(zs); free(node); free(order); free(start); free(cand); free(cand_node);
    free(g.keys); free(cg.keys); free(cpar); free(grp_members); free(cx); free(cz); free(res);
    return ok;
}

/* Signal group and halt distance for a lane driving a -> b: the first
   signalised stop line the lane crosses, if any. */
static void lane_signal(const OsmJunction *js, const PointGrid *jg, OsmPoint a, OsmPoint b,
                        uint16_t *group, float *stop)
{
    *group = OSM_NO_GROUP; *stop = 0;
    float dx = b.x - a.x, dz = b.z - a.z, len = hypotf(dx, dz);
    if (len < 1.0f) return;
    float best = -1;
    int steps = (int)ceilf(len / 24.0f);
    for (int s = 0; s <= steps; s++) {
        float t = (float)s / (float)steps;
        float qx = a.x + dx * t, qz = a.z + dz * t;
        GRID_EACH(jg, qx, qz, k, {
            const OsmJunction *j = &js[k];
            if (j->signal >= 0) {
                const OsmApproach *ap = NULL;
                float bdot = 0.5f;
                for (int q = 0; q < j->napproach; q++) {
                    float d = -(j->approach[q].dx * dx + j->approach[q].dz * dz) / len;
                    if (d > bdot) { bdot = d; ap = &j->approach[q]; }
                }
                if (ap) {
                    float along_a = (a.x - j->x) * ap->dx + (a.z - j->z) * ap->dz;
                    float along_b = (b.x - j->x) * ap->dx + (b.z - j->z) * ap->dz;
                    float side = fabsf((a.x - j->x) * ap->dz - (a.z - j->z) * ap->dx);
                    float halt = (ap->stop - along_b) / bdot;
                    if (along_a >= ap->stop - 0.01f && along_b < ap->stop && side < ap->half_width + 8.0f &&
                        halt <= len && halt > best) {
                        best = halt;
                        *group = (uint16_t)(j->signal * 2 + osm_junction_axis(j, dx, dz));
                        *stop = fminf(halt, len - 0.5f);
                    }
                }
            }
        });
    }
}

static void add_lane(OsmLane **lanes, uint32_t *count, uint32_t cap,
                     OsmPoint a, OsmPoint b, float speed, float width, uint16_t group, float stop)
{
    if (*count >= cap) return;
    OsmLane *l = &(*lanes)[(*count)++];
    l->a = a;
    l->b = b;
    l->speed = speed;
    l->width = width;
    l->group = group;
    l->stop = stop;
    l->nnext = 0;
}

int osm_city_build_graph(const OsmCity *city, OsmLane **out_lanes, uint32_t *out_count)
{
    uint32_t capacity = 0;
    for (uint32_t i = 0; i < city->road_count; i++)
        capacity += (uint32_t)city->roads[i].count * 2;
    if (!capacity || capacity > 100000) return 0;

    OsmJunction *js = NULL;
    uint32_t nj = 0;
    if (!osm_city_build_junctions(city, &js, &nj)) return 0;
    float *jx = malloc((nj ? nj : 1) * sizeof *jx), *jz = malloc((nj ? nj : 1) * sizeof *jz);
    PointGrid jg = { 0 };
    OsmLane *lanes = calloc(capacity, sizeof *lanes);
    int grid_ok = 0;
    if (jx && jz) {
        for (uint32_t k = 0; k < nj; k++) { jx[k] = js[k].x; jz[k] = js[k].z; }
        grid_ok = grid_make(&jg, jx, jz, nj, 32.0f);
    }
    free(jx); free(jz);
    if (!lanes || !grid_ok) { free(lanes); free(jg.keys); osm_junctions_free(js); return 0; }
    uint32_t n = 0;
    for (uint32_t i = 0; i < city->road_count; i++) {
        const OsmRoad *road = &city->roads[i];
        float speed = speed_for_kind(road->kind);
        for (uint16_t j = 0; j + 1 < road->count; j++) {
            OsmPoint a = road->points[j], b = road->points[j + 1];
            float dx = b.x - a.x, dz = b.z - a.z;
            if (dx * dx + dz * dz < 1.0f) continue;
            uint16_t group;
            float stop;
            if (road->oneway >= 0) {
                lane_signal(js, &jg, a, b, &group, &stop);
                add_lane(&lanes, &n, capacity, a, b, speed, road->width, group, stop);
            }
            if (road->oneway <= 0) {
                lane_signal(js, &jg, b, a, &group, &stop);
                add_lane(&lanes, &n, capacity, b, a, speed, road->width, group, stop);
            }
        }
    }
    free(jg.keys);
    osm_junctions_free(js);
    if (!n) { free(lanes); return 0; }

    /* Endpoint-based junction links. 141 m2 is about a 12 m turning radius. */
    const float join2 = 12.0f * 12.0f;
    for (uint32_t i = 0; i < n; i++) {
        OsmLane *from = &lanes[i];
        float fx = from->b.x - from->a.x, fz = from->b.z - from->a.z;
        float fl = sqrtf(fx * fx + fz * fz);
        if (fl < 0.001f) continue;
        fx /= fl; fz /= fl;
        for (uint32_t j = 0; j < n && from->nnext < 3; j++) {
            if (i == j) continue;
            OsmLane *to = &lanes[j];
            float dx = to->a.x - from->b.x, dz = to->a.z - from->b.z;
            if (dx * dx + dz * dz > join2) continue;
            float tx = to->b.x - to->a.x, tz = to->b.z - to->a.z;
            float tl = sqrtf(tx * tx + tz * tz);
            if (tl < 0.001f) continue;
            if ((fx * tx + fz * tz) / tl < -0.25f) continue; /* no U-turns */
            from->next[from->nnext++] = (int)j;
        }
    }

    *out_lanes = lanes;
    *out_count = n;
    return 1;
}

void osm_lanes_free(OsmLane *lanes)
{
    free(lanes);
}
