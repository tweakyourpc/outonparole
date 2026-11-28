#include "rural.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_ANIMALS 72
#define MAX_TRACTORS 10
#define MAX_CORN 10000

typedef struct { float cx, cy, cz, hx, hy, hz; unsigned char r, g, b; } BoxDef;

typedef enum { AN_COW, AN_HORSE } AnimalKind;

typedef struct {
    bool used;
    AnimalKind kind;
    Vector3 p;
    float yaw, speed, panic, timer;
} Animal;

typedef struct {
    bool used;
    Vector3 p;
    float yaw, t, speed;
    int lane;
} Tractor;

typedef struct {
    bool alive;
    Vector3 p;
} CornPatch;

static Animal animals[MAX_ANIMALS];
static Tractor tractors[MAX_TRACTORS];
static CornPatch corn[MAX_CORN];
static int n_animals, n_tractors, n_corn;
static Mesh cow_mesh, horse_mesh, tractor_mesh, corn_mesh;
static bool meshes_ready;

#define CG_CH0 (-1024.0f)
#define CG_CELL 64.0f
#define CG_N 32
static int corn_head[CG_N * CG_N], corn_next[MAX_CORN];

static Mesh box_mesh(const BoxDef *b, int n)
{
    Mesh m = { 0 };
    m.vertexCount = n * 24;
    m.triangleCount = n * 12;
    m.vertices = MemAlloc(m.vertexCount * 3 * sizeof(float));
    m.normals = MemAlloc(m.vertexCount * 3 * sizeof(float));
    m.colors = MemAlloc(m.vertexCount * 4);
    m.indices = MemAlloc(m.triangleCount * 3 * sizeof(unsigned short));
    int vi = 0, ii = 0;
    for (int i = 0; i < n; i++) {
        float c[3] = { b[i].cx, b[i].cy, b[i].cz };
        float h[3] = { b[i].hx, b[i].hy, b[i].hz };
        for (int f = 0; f < 6; f++) {
            int a = f / 2, t1 = (a + 1) % 3, t2 = (a + 2) % 3;
            float s = f % 2 ? -1 : 1;
            for (int q = 0; q < 4; q++) {
                float pos[3], nrm[3] = { 0, 0, 0 };
                pos[a] = c[a] + s * h[a];
                pos[t1] = c[t1] + ((q & 1) ? 1 : -1) * h[t1];
                pos[t2] = c[t2] + ((q & 2) ? 1 : -1) * h[t2];
                nrm[a] = s;
                for (int k = 0; k < 3; k++) {
                    m.vertices[vi * 3 + k] = pos[k];
                    m.normals[vi * 3 + k] = nrm[k];
                }
                m.colors[vi * 4] = b[i].r;
                m.colors[vi * 4 + 1] = b[i].g;
                m.colors[vi * 4 + 2] = b[i].b;
                m.colors[vi * 4 + 3] = 255;
                vi++;
            }
            static const int quad[6] = { 0, 1, 3, 0, 3, 2 };
            int base = vi - 4;
            for (int k = 0; k < 6; k++) m.indices[ii++] = base + quad[k];
        }
    }
    UploadMesh(&m, false);
    return m;
}

static void build_meshes(void)
{
    BoxDef cow[] = {
        { 0, 1.18f, 0, 0.42f, 0.42f, 1.05f, 146, 102, 74 },
        { 0, 1.42f, 1.12f, 0.29f, 0.28f, 0.34f, 150, 106, 78 },
        { 0, 1.26f, 1.42f, 0.22f, 0.16f, 0.13f, 222, 198, 178 },
        { -0.28f, 1.62f, 1.08f, 0.16f, 0.05f, 0.05f, 226, 214, 188 },
        { 0.28f, 1.62f, 1.08f, 0.16f, 0.05f, 0.05f, 226, 214, 188 },
        { -0.28f, 0.50f, -0.62f, 0.10f, 0.50f, 0.10f, 126, 88, 64 },
        { 0.28f, 0.50f, -0.62f, 0.10f, 0.50f, 0.10f, 126, 88, 64 },
        { -0.28f, 0.50f, 0.58f, 0.10f, 0.50f, 0.10f, 126, 88, 64 },
        { 0.28f, 0.50f, 0.58f, 0.10f, 0.50f, 0.10f, 126, 88, 64 },
        { 0, 0.90f, 0.34f, 0.26f, 0.18f, 0.25f, 230, 194, 190 },
        { 0, 1.58f, -1.02f, 0.05f, 0.12f, 0.05f, 214, 198, 178 },
    };
    BoxDef horse[] = {
        { 0, 1.38f, 0, 0.34f, 0.38f, 1.02f, 126, 78, 48 },
        { 0, 1.88f, 0.76f, 0.22f, 0.44f, 0.22f, 126, 78, 48 },
        { 0, 2.22f, 1.02f, 0.21f, 0.24f, 0.38f, 132, 84, 52 },
        { 0, 2.00f, 0.58f, 0.10f, 0.56f, 0.10f, 72, 46, 30 },
        { -0.25f, 0.66f, -0.60f, 0.09f, 0.66f, 0.09f, 114, 70, 42 },
        { 0.25f, 0.66f, -0.60f, 0.09f, 0.66f, 0.09f, 114, 70, 42 },
        { -0.25f, 0.66f, 0.56f, 0.09f, 0.66f, 0.09f, 114, 70, 42 },
        { 0.25f, 0.66f, 0.56f, 0.09f, 0.66f, 0.09f, 114, 70, 42 },
        { 0, 1.78f, -1.02f, 0.09f, 0.44f, 0.09f, 74, 48, 32 },
    };
    BoxDef tractor[] = {
        { -1.02f, 0.86f, -0.72f, 0.26f, 0.86f, 0.86f, 35, 35, 35 },
        { 1.02f, 0.86f, -0.72f, 0.26f, 0.86f, 0.86f, 35, 35, 35 },
        { -0.94f, 0.50f, 1.22f, 0.20f, 0.50f, 0.50f, 38, 38, 38 },
        { 0.94f, 0.50f, 1.22f, 0.20f, 0.50f, 0.50f, 38, 38, 38 },
        { 0, 1.05f, 0.12f, 0.70f, 0.55f, 1.48f, 58, 116, 62 },
        { 0, 1.26f, 1.40f, 0.50f, 0.38f, 0.70f, 66, 128, 68 },
        { 0, 2.02f, -0.42f, 0.62f, 0.66f, 0.68f, 62, 122, 66 },
        { 0, 2.10f, -0.08f, 0.50f, 0.42f, 0.04f, 136, 176, 186 },
        { -0.65f, 2.10f, -0.42f, 0.04f, 0.42f, 0.50f, 136, 176, 186 },
        { 0.65f, 2.10f, -0.42f, 0.04f, 0.42f, 0.50f, 136, 176, 186 },
        { -0.42f, 1.86f, 1.74f, 0.06f, 0.42f, 0.06f, 54, 54, 54 },
    };
    BoxDef stalks[36];
    int ns = 0;
    for (int gx = -1; gx <= 1; gx++)
        for (int gz = -1; gz <= 1; gz++) {
            float x = gx * 2.2f, z = gz * 2.2f, h = 2.0f + 0.2f * (abs(gx) + abs(gz));
            stalks[ns++] = (BoxDef){ x, h * 0.5f, z, 0.05f, h * 0.5f, 0.05f, 78, 132, 54 };
            stalks[ns++] = (BoxDef){ x + 0.30f, h * 0.64f, z, 0.30f, 0.045f, 0.10f, 88, 146, 58 };
            stalks[ns++] = (BoxDef){ x - 0.30f, h * 0.52f, z, 0.30f, 0.045f, 0.10f, 88, 146, 58 };
            stalks[ns++] = (BoxDef){ x, h * 0.76f, z + 0.11f, 0.08f, 0.24f, 0.08f, 216, 196, 92 };
        }
    cow_mesh = box_mesh(cow, (int)(sizeof cow / sizeof *cow));
    horse_mesh = box_mesh(horse, (int)(sizeof horse / sizeof *horse));
    tractor_mesh = box_mesh(tractor, (int)(sizeof tractor / sizeof *tractor));
    corn_mesh = box_mesh(stalks, ns);
    meshes_ready = true;
}

static int corn_cell(float x, float z)
{
    int cx = (int)floorf((x - CG_CH0) / CG_CELL), cz = (int)floorf((z - CG_CH0) / CG_CELL);
    cx = cx < 0 ? 0 : cx >= CG_N ? CG_N - 1 : cx;
    cz = cz < 0 ? 0 : cz >= CG_N ? CG_N - 1 : cz;
    return cz * CG_N + cx;
}

static void add_corn(Vector3 p)
{
    if (n_corn >= MAX_CORN) return;
    corn[n_corn] = (CornPatch){ true, p };
    int c = corn_cell(p.x, p.z);
    corn_next[n_corn] = corn_head[c];
    corn_head[c] = n_corn;
    n_corn++;
}

static void spawn_animals(const CountryField *f, int n)
{
    for (int i = 0; i < n && n_animals < MAX_ANIMALS; i++) {
        Vector3 p = { frand(f->x0 + 6, f->x1 - 6), 0, frand(f->z0 + 6, f->z1 - 6) };
        p.y = ground_y(p.x, p.z);
        world_push(&p, 0.6f, 1.8f);
        animals[n_animals] = (Animal){
            true, rnd() % 3 == 0 ? AN_HORSE : AN_COW, p,
            frand(0, 2 * PI), 1, 0, frand(0, 4)
        };
        n_animals++;
    }
}

static void spawn_tractors(void)
{
    for (int tries = 0; tries < 300 && n_tractors < MAX_TRACTORS; tries++) {
        if (nlanes <= 0) return;
        int l = (int)(rnd() % (uint32_t)nlanes);
        if (lanes[l].len < 45 || lanes[l].nnext <= 0) continue;
        float t = frand(2, lanes[l].len - 12);
        Vector3 p = Vector3Lerp(lanes[l].a, lanes[l].b, t / lanes[l].len);
        p.y = ground_y(p.x, p.z);
        if (world_push(&p, 1.4f, 2.5f)) continue;
        Vector3 d = Vector3Normalize(Vector3Subtract(lanes[l].b, lanes[l].a));
        tractors[n_tractors] = (Tractor){ true, p, atan2f(d.x, d.z), t / lanes[l].len, frand(5, 8), l };
        n_tractors++;
    }
}

void rural_init(uint32_t seed)
{
    (void)seed;
    if (!country_active) return;
    if (!meshes_ready) build_meshes();
    n_animals = n_tractors = n_corn = 0;
    memset(corn_head, -1, sizeof corn_head);

    CountryField fields[96];
    int nf = country_fields(fields, 96);
    for (int i = 0; i < nf; i++) {
        for (float z = fields[i].z0 + 3; z < fields[i].z1 - 3; z += 9.0f)
            for (float x = fields[i].x0 + 3; x < fields[i].x1 - 3; x += 9.0f) {
                if (rnd() % 100 < 34) continue;
                add_corn((Vector3){ x, ground_y(x, z), z });
            }
        spawn_animals(&fields[i], 1 + (int)(rnd() % 3));
    }
    spawn_tractors();
    fprintf(stderr, "rural: %d corn patches, %d livestock, %d tractors\n", n_corn, n_animals, n_tractors);
}

static void update_animals(float dt)
{
    Vector4 lim = world_limits();
    for (int i = 0; i < n_animals; i++) {
        Animal *a = &animals[i];
        if (!a->used) continue;
        int threat = -1;
        float threat_d2 = 18 * 18;
        for (int k = 0; k < MAX_CARS; k++) {
            Car *c = &cars[k];
            if (!c->used || fabsf(car_speed(c)) < 4) continue;
            float dx = c->pos.x - a->p.x, dz = c->pos.z - a->p.z, d2 = dx * dx + dz * dz;
            if (d2 < threat_d2) { threat_d2 = d2; threat = k; }
        }
        if (threat >= 0) {
            a->panic = 2.5f;
            Vector3 d = Vector3Subtract(a->p, cars[threat].pos);
            a->yaw = atan2f(d.x, d.z);
        }
        if (a->panic > 0) a->panic -= dt;
        else {
            a->timer -= dt;
            if (a->timer <= 0) {
                a->yaw = frand(0, 2 * PI);
                a->timer = frand(2, 6);
            }
        }
        Vector3 f = { sinf(a->yaw), 0, cosf(a->yaw) };
        float speed = a->panic > 0 ? (a->kind == AN_HORSE ? 7.5f : 5.5f) : 0.75f;
        a->p.x += f.x * speed * dt;
        a->p.z += f.z * speed * dt;
        a->p.x = Clamp(a->p.x, lim.x + 10, lim.z - 10);
        a->p.z = Clamp(a->p.z, lim.y + 10, lim.w - 10);
        a->p.y = ground_y(a->p.x, a->p.z);
        if (world_push(&a->p, a->kind == AN_HORSE ? 0.55f : 0.65f, 1.8f)) a->timer = 0;
        if (cars_push(&a->p, 0.6f)) a->panic = 2.0f;
    }
}

static void update_tractors(float dt)
{
    for (int i = 0; i < n_tractors; i++) {
        Tractor *t = &tractors[i];
        if (!t->used || nlanes <= 0) continue;
        if (t->lane < 0 || t->lane >= nlanes) t->lane = 0;
        Lane *l = &lanes[t->lane];
        t->t += t->speed * dt / fmaxf(l->len, 1);
        while (t->t >= 1) {
            int next = -1;
            if (l->nnext > 0) next = l->next[rnd() % (uint32_t)l->nnext];
            if (next < 0 || next >= nlanes) next = nearest_lane(t->p, 30);
            if (next < 0) next = (int)(rnd() % (uint32_t)nlanes);
            t->lane = next;
            t->t -= 1;
            l = &lanes[t->lane];
        }
        Vector3 d = Vector3Subtract(l->b, l->a);
        t->p = Vector3Lerp(l->a, l->b, t->t);
        t->p.y = ground_y(t->p.x, t->p.z);
        t->yaw = atan2f(d.x, d.z);
    }
}

static void mow_at(Vector3 p, float radius)
{
    int cx = (int)floorf((p.x - CG_CH0) / CG_CELL), cz = (int)floorf((p.z - CG_CH0) / CG_CELL);
    float r2 = radius * radius;
    for (int z = cz - 1; z <= cz + 1; z++)
        for (int x = cx - 1; x <= cx + 1; x++) {
            if (x < 0 || z < 0 || x >= CG_N || z >= CG_N) continue;
            for (int k = corn_head[z * CG_N + x]; k >= 0; k = corn_next[k]) {
                CornPatch *c = &corn[k];
                if (!c->alive) continue;
                float dx = c->p.x - p.x, dz = c->p.z - p.z;
                if (dx * dx + dz * dz < r2) c->alive = false;
            }
        }
}

static void mow_corn(void)
{
    for (int i = 0; i < MAX_CARS; i++) {
        Car *c = &cars[i];
        if (!c->used || fabsf(car_speed(c)) < 3.0f) continue;
        mow_at(c->pos, 6.0f + car_models[c->model].size.x * 0.5f);
    }
    for (int i = 0; i < n_tractors; i++) mow_at(tractors[i].p, 7.0f);
}

void rural_tick(float dt)
{
    if (!country_active || !meshes_ready) return;
    update_animals(dt);
    update_tractors(dt);
    mow_corn();
}

void rural_stats(int *alive, int *cut, int *livestock, int *tractors)
{
    int standing = 0, mowed = 0;
    for (int i = 0; i < n_corn; i++) {
        if (corn[i].alive) standing++;
        else mowed++;
    }
    if (alive) *alive = standing;
    if (cut) *cut = mowed;
    if (livestock) *livestock = n_animals;
    if (tractors) *tractors = n_tractors;
}

static Matrix pose(Vector3 p, float yaw)
{
    return MatrixMultiply(MatrixRotateY(yaw), MatrixTranslate(p.x, p.y, p.z));
}

void rural_draw(int pass)
{
    if (!country_active || !meshes_ready) return;
    float maxd = pass == PASS_SHADOW ? 65 : 190;
    float maxd2 = maxd * maxd;
    for (int i = 0; i < n_animals; i++) {
        Animal *a = &animals[i];
        if (!a->used) continue;
        float dx = a->p.x - cam.position.x, dz = a->p.z - cam.position.z;
        if (dx * dx + dz * dz > maxd2) continue;
        Vector3 p = a->p;
        if (pass == PASS_MAIN) p.y += sinf(game_s * (a->panic > 0 ? 9 : 3) + i) * 0.025f;
        draw_mesh(a->kind == AN_HORSE ? horse_mesh : cow_mesh, pose(p, a->yaw), WHITE, MAT_PROP);
    }
    for (int i = 0; i < n_tractors; i++) {
        Tractor *t = &tractors[i];
        if (!t->used) continue;
        float dx = t->p.x - cam.position.x, dz = t->p.z - cam.position.z;
        if (dx * dx + dz * dz > maxd2) continue;
        draw_mesh(tractor_mesh, pose(t->p, t->yaw), WHITE, MAT_PROP);
    }
    if (pass != PASS_MAIN) return;
    for (int i = 0; i < n_corn; i++) {
        CornPatch *c = &corn[i];
        float dx = c->p.x - cam.position.x, dz = c->p.z - cam.position.z;
        if (dx * dx + dz * dz > 140 * 140) continue;
        Matrix xf = c->alive ? pose(c->p, 0)
                             : MatrixMultiply(MatrixScale(1, 0.14f, 1), pose(c->p, 0));
        Color tint = c->alive ? WHITE : (Color){ 180, 150, 90, 255 };
        draw_mesh(corn_mesh, xf, tint, MAT_PROP);
    }
}
