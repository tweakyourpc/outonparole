#include "rural.h"
extern float cam_yaw;
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAX_ANIMALS 420
#define MAX_TRACTORS 40
#define MAX_COMBINES 12
#define MAX_CORN 48000

typedef struct { float cx, cy, cz, hx, hy, hz, yaw, roll; unsigned char r, g, b, a; } BoxDef;

typedef struct { BoxDef b[1024]; int n; } BoxList;

typedef enum { AN_COW, AN_HORSE, AN_SHEEP } AnimalKind;
typedef enum { AS_GRAZE, AS_WALK, AS_FLEE } AnimalState;
enum { POSE_STAND, POSE_GRAZE, POSE_WALK_A, POSE_WALK_B, POSE_COUNT };

typedef struct {
    bool used;
    AnimalKind kind;
    AnimalState state;
    CountryField home;
    Vector3 p;
    float yaw, speed, panic, timer, phase, scale;
    Color tint;
} Animal;

typedef struct {
    bool used;
    Vector3 p;
    float yaw, t, speed;
    int lane, variant;
} Tractor;

typedef struct {
    bool used;
    CountryField field;
    Vector3 p;
    float yaw, row, row_step, speed;
    int axis, dir, variant;
} Combine;

typedef struct {
    bool alive;
    Vector3 p;
    float yaw, scale;
} CornPatch;

static Animal animals[MAX_ANIMALS];
static Tractor tractors[MAX_TRACTORS];
static Combine combines[MAX_COMBINES];
static CornPatch corn[MAX_CORN];
static int n_animals, n_tractors, n_combines, n_corn;
static Mesh cow_mesh[POSE_COUNT], horse_mesh[POSE_COUNT], sheep_mesh[POSE_COUNT];
static Mesh tractor_mesh[4], combine_mesh[3], corn_mesh, corn_lod_mesh, stubble_mesh;
static bool meshes_ready;

#define CG_CH0 (-1664.0f)
#define CG_CELL 64.0f
#define CG_N 52
static int corn_head[CG_N * CG_N], corn_next[MAX_CORN];

static void bxr(BoxList *l, float cx, float cy, float cz, float hx, float hy, float hz,
                float yaw, float roll, int r, int g, int b)
{
    if (l->n >= (int)(sizeof l->b / sizeof l->b[0])) return;
    l->b[l->n++] = (BoxDef){ cx, cy, cz, hx, hy, hz, yaw, roll,
                             (unsigned char)r, (unsigned char)g, (unsigned char)b, 255 };
}

static void bx(BoxList *l, float cx, float cy, float cz, float hx, float hy, float hz, int r, int g, int b)
{
    bxr(l, cx, cy, cz, hx, hy, hz, 0, 0, r, g, b);
}

/* A thin box running from (x0,y0,z0) to (x1,y1,z1): a corn leaf blade. */
static void seg(BoxList *l, float x0, float y0, float z0, float x1, float y1, float z1,
                float w, float t, int r, int g, int b)
{
    float dx = x1 - x0, dy = y1 - y0, dz = z1 - z0;
    float len = sqrtf(dx * dx + dy * dy + dz * dz);
    if (len < 1e-4f) return;
    float roll = asinf(fmaxf(-1.0f, fminf(1.0f, dy / len)));
    float yaw = atan2f(-dz, dx);
    bxr(l, (x0 + x1) * 0.5f, (y0 + y1) * 0.5f, (z0 + z1) * 0.5f,
        len * 0.5f, t * 0.5f, w * 0.5f, yaw, roll, r, g, b);
}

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
        float cy = cosf(b[i].yaw), sy = sinf(b[i].yaw);
        float cr = cosf(b[i].roll), sr = sinf(b[i].roll);
        for (int f = 0; f < 6; f++) {
            int a = f / 2, t1 = (a + 1) % 3, t2 = (a + 2) % 3;
            float s = f % 2 ? -1 : 1;
            for (int q = 0; q < 4; q++) {
                float pos[3] = { 0, 0, 0 }, nrm[3] = { 0, 0, 0 };
                pos[a] = s * h[a];
                pos[t1] = ((q & 1) ? 1 : -1) * h[t1];
                pos[t2] = ((q & 2) ? 1 : -1) * h[t2];
                nrm[a] = s;
                for (int k = 0; k < 2; k++) {
                    float *v = k == 0 ? pos : nrm;
                    float x1 = v[0] * cr - v[1] * sr;
                    float y1 = v[0] * sr + v[1] * cr;
                    float z1 = v[2];
                    float x2 = x1 * cy + z1 * sy;
                    float z2 = -x1 * sy + z1 * cy;
                    v[0] = x2; v[1] = y1; v[2] = z2;
                }
                for (int k = 0; k < 3; k++) {
                    m.vertices[vi * 3 + k] = c[k] + pos[k];
                    m.normals[vi * 3 + k] = nrm[k];
                }
                m.colors[vi * 4] = b[i].r;
                m.colors[vi * 4 + 1] = b[i].g;
                m.colors[vi * 4 + 2] = b[i].b;
                m.colors[vi * 4 + 3] = b[i].a;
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

static void cow_leg(BoxList *l, float x, float z, int stride)
{
    float dz = stride * 0.13f;
    bx(l, x, 0.64f, z + dz, 0.085f, 0.28f, 0.085f, 218, 208, 194);
    bx(l, x, 0.31f, z + dz * 1.45f, 0.065f, 0.21f, 0.065f, 196, 184, 168);
    bx(l, x, 0.07f, z + dz * 1.7f, 0.082f, 0.07f, 0.088f, 55, 45, 40);
}

static void build_cow(BoxList *l, int pose)
{
    const int body = 226, bodyg = 220, bodyb = 210;
    const int belly = 206, bellyg = 200, bellyb = 190;
    const int spot = 34, spotg = 32, spotb = 30;
    const int muzzle = 202, muzzle_g = 164, muzzle_b = 158;
    const int horn = 226, horng = 216, hornb = 190;
    bool graze = pose == POSE_GRAZE;
    int stride = pose == POSE_WALK_A ? 1 : pose == POSE_WALK_B ? -1 : 0;

    bx(l, 0, 1.14f, 0, 0.35f, 0.36f, 0.62f, body, bodyg, bodyb);
    bx(l, 0, 1.16f, 0.56f, 0.34f, 0.34f, 0.25f, body, bodyg, bodyb);
    bx(l, 0, 1.14f, -0.58f, 0.36f, 0.35f, 0.24f, body, bodyg, bodyb);
    bx(l, 0, 0.83f, 0, 0.29f, 0.12f, 0.52f, belly, bellyg, bellyb);
    bx(l, 0, 1.45f, 0.40f, 0.25f, 0.09f, 0.22f, body, bodyg, bodyb);

    bx(l, -0.352f, 1.26f, 0.14f, 0.012f, 0.17f, 0.23f, spot, spotg, spotb);
    bx(l, 0.352f, 1.06f, -0.20f, 0.012f, 0.21f, 0.24f, spot, spotg, spotb);
    bx(l, 0.10f, 1.505f, -0.06f, 0.17f, 0.012f, 0.24f, spot, spotg, spotb);
    bx(l, -0.12f, 1.20f, -0.822f, 0.20f, 0.20f, 0.012f, spot, spotg, spotb);
    bx(l, -0.20f, 1.30f, 0.56f, 0.13f, 0.12f, 0.012f, spot, spotg, spotb);

    cow_leg(l, -0.24f, 0.55f, stride);
    cow_leg(l, 0.24f, 0.55f, -stride);
    cow_leg(l, -0.24f, -0.52f, -stride);
    cow_leg(l, 0.24f, -0.52f, stride);

    bx(l, 0, 0.72f, -0.30f, 0.15f, 0.11f, 0.19f, 234, 186, 186);
    bx(l, -0.10f, 0.60f, -0.34f, 0.025f, 0.06f, 0.025f, 220, 170, 172);
    bx(l, 0.10f, 0.60f, -0.34f, 0.025f, 0.06f, 0.025f, 220, 170, 172);
    bx(l, -0.10f, 0.60f, -0.22f, 0.025f, 0.06f, 0.025f, 220, 170, 172);
    bx(l, 0.10f, 0.60f, -0.22f, 0.025f, 0.06f, 0.025f, 220, 170, 172);

    bx(l, 0, 1.10f, -0.87f, 0.04f, 0.30f, 0.04f, body, bodyg, bodyb);
    bx(l, 0, 0.78f, -0.89f, 0.06f, 0.10f, 0.06f, spot, spotg, spotb);

    float hy = graze ? 0.78f : 1.38f;
    float hz = graze ? 1.16f : 1.04f;
    if (graze) {
        bx(l, 0, 1.02f, 0.72f, 0.22f, 0.18f, 0.23f, body, bodyg, bodyb);
        bx(l, 0, 0.88f, 0.93f, 0.19f, 0.16f, 0.22f, body, bodyg, bodyb);
    } else {
        bx(l, 0, 1.31f, 0.72f, 0.22f, 0.22f, 0.22f, body, bodyg, bodyb);
        bx(l, 0, 1.41f, 0.92f, 0.19f, 0.20f, 0.20f, body, bodyg, bodyb);
    }
    bx(l, 0, hy, hz, 0.18f, 0.20f, 0.24f, body, bodyg, bodyb);
    bx(l, 0, hy - 0.07f, hz + 0.22f, 0.14f, 0.13f, 0.13f, muzzle, muzzle_g, muzzle_b);
    bx(l, -0.05f, hy - 0.06f, hz + 0.34f, 0.028f, 0.028f, 0.012f, 55, 38, 38);
    bx(l, 0.05f, hy - 0.06f, hz + 0.34f, 0.028f, 0.028f, 0.012f, 55, 38, 38);
    bxr(l, -0.20f, hy + 0.12f, hz - 0.02f, 0.09f, 0.03f, 0.06f, 0.45f, 0, body, bodyg, bodyb);
    bxr(l, 0.20f, hy + 0.12f, hz - 0.02f, 0.09f, 0.03f, 0.06f, -0.45f, 0, body, bodyg, bodyb);
    bx(l, -0.11f, hy + 0.22f, hz - 0.02f, 0.04f, 0.09f, 0.04f, horn, horng, hornb);
    bx(l, 0.11f, hy + 0.22f, hz - 0.02f, 0.04f, 0.09f, 0.04f, horn, horng, hornb);
    bx(l, -0.168f, hy + 0.05f, hz + 0.10f, 0.018f, 0.032f, 0.018f, 30, 25, 22);
    bx(l, 0.168f, hy + 0.05f, hz + 0.10f, 0.018f, 0.032f, 0.018f, 30, 25, 22);
}

static void horse_leg(BoxList *l, float x, float z, int stride)
{
    float dz = stride * 0.16f;
    bx(l, x, 0.78f, z + dz, 0.075f, 0.34f, 0.075f, 128, 88, 58);
    bx(l, x, 0.40f, z + dz * 1.5f, 0.055f, 0.24f, 0.055f, 112, 76, 50);
    bx(l, x, 0.07f, z + dz * 1.75f, 0.072f, 0.07f, 0.078f, 40, 32, 26);
}

static void build_horse(BoxList *l, int pose)
{
    const int body = 150, bodyg = 105, bodyb = 65;
    const int dark = 48, darkg = 36, darkb = 28;
    const int muzzle = 112, muzzle_g = 80, muzzle_b = 56;
    bool graze = pose == POSE_GRAZE;
    int stride = pose == POSE_WALK_A ? 1 : pose == POSE_WALK_B ? -1 : 0;

    bx(l, 0, 1.38f, 0, 0.30f, 0.34f, 0.78f, body, bodyg, bodyb);
    bx(l, 0, 1.38f, 0.62f, 0.29f, 0.33f, 0.26f, body, bodyg, bodyb);
    bx(l, 0, 1.38f, -0.66f, 0.31f, 0.34f, 0.26f, body, bodyg, bodyb);
    bx(l, 0, 1.08f, 0, 0.24f, 0.10f, 0.62f, 132, 92, 58);

    horse_leg(l, -0.19f, 0.56f, stride);
    horse_leg(l, 0.19f, 0.56f, -stride);
    horse_leg(l, -0.19f, -0.56f, -stride);
    horse_leg(l, 0.19f, -0.56f, stride);

    bx(l, 0, 1.18f, -0.92f, 0.055f, 0.36f, 0.055f, dark, darkg, darkb);
    bx(l, 0, 0.78f, -0.94f, 0.08f, 0.12f, 0.08f, dark, darkg, darkb);

    float hy = graze ? 0.82f : 2.02f;
    float hz = graze ? 1.30f : 1.12f;
    if (graze) {
        bx(l, 0, 1.10f, 0.76f, 0.18f, 0.30f, 0.21f, body, bodyg, bodyb);
        bx(l, 0, 0.86f, 1.00f, 0.16f, 0.24f, 0.20f, body, bodyg, bodyb);
        bx(l, 0, 0.72f, 1.24f, 0.15f, 0.18f, 0.26f, body, bodyg, bodyb);
    } else {
        bx(l, 0, 1.62f, 0.80f, 0.18f, 0.30f, 0.20f, body, bodyg, bodyb);
        bx(l, 0, 1.88f, 0.96f, 0.16f, 0.28f, 0.18f, body, bodyg, bodyb);
        bx(l, 0, 2.12f, 1.14f, 0.16f, 0.22f, 0.28f, body, bodyg, bodyb);
    }
    bx(l, 0, hy, hz + 0.10f, 0.14f, 0.16f, 0.24f, body, bodyg, bodyb);
    bx(l, 0, hy - 0.06f, hz + 0.34f, 0.11f, 0.11f, 0.13f, muzzle, muzzle_g, muzzle_b);
    bx(l, -0.05f, hy - 0.04f, hz + 0.45f, 0.022f, 0.022f, 0.012f, 25, 20, 15);
    bx(l, 0.05f, hy - 0.04f, hz + 0.45f, 0.022f, 0.022f, 0.012f, 25, 20, 15);
    bxr(l, -0.14f, hy + 0.18f, hz + 0.02f, 0.04f, 0.10f, 0.04f, 0.25f, 0, body, bodyg, bodyb);
    bxr(l, 0.14f, hy + 0.18f, hz + 0.02f, 0.04f, 0.10f, 0.04f, -0.25f, 0, body, bodyg, bodyb);
    bx(l, -0.14f, hy + 0.08f, hz + 0.12f, 0.016f, 0.028f, 0.016f, 20, 16, 12);
    bx(l, 0.14f, hy + 0.08f, hz + 0.12f, 0.016f, 0.028f, 0.016f, 20, 16, 12);

    if (graze) {
        bx(l, 0, 0.98f, 0.82f, 0.05f, 0.26f, 0.13f, dark, darkg, darkb);
        bx(l, 0, 0.76f, 0.84f, 0.05f, 0.22f, 0.12f, dark, darkg, darkb);
    } else {
        bx(l, 0, 1.90f, 0.80f, 0.05f, 0.30f, 0.14f, dark, darkg, darkb);
        bx(l, 0, 2.20f, 0.96f, 0.05f, 0.28f, 0.13f, dark, darkg, darkb);
    }
}

static void sheep_leg(BoxList *l, float x, float z, int stride)
{
    float dz = stride * 0.08f;
    bx(l, x, 0.26f, z + dz, 0.045f, 0.26f, 0.045f, 48, 44, 40);
    bx(l, x, 0.05f, z + dz * 1.5f, 0.052f, 0.05f, 0.055f, 36, 32, 30);
}

static void build_sheep(BoxList *l, int pose)
{
    const int wool = 238, woolg = 234, woolb = 222;
    const int wool2 = 226, wool2g = 221, wool2b = 208;
    const int face = 52, faceg = 46, faceb = 42;
    bool graze = pose == POSE_GRAZE;
    int stride = pose == POSE_WALK_A ? 1 : pose == POSE_WALK_B ? -1 : 0;

    bx(l, 0, 0.80f, 0, 0.30f, 0.28f, 0.40f, wool, woolg, woolb);
    bx(l, 0, 0.95f, 0.06f, 0.26f, 0.18f, 0.32f, wool, woolg, woolb);
    bx(l, 0, 0.74f, -0.20f, 0.28f, 0.22f, 0.24f, wool2, wool2g, wool2b);
    bx(l, 0, 0.82f, 0.28f, 0.27f, 0.24f, 0.18f, wool, woolg, woolb);
    bx(l, -0.24f, 0.78f, -0.06f, 0.10f, 0.20f, 0.26f, wool2, wool2g, wool2b);
    bx(l, 0.24f, 0.78f, -0.06f, 0.10f, 0.20f, 0.26f, wool2, wool2g, wool2b);

    sheep_leg(l, -0.16f, 0.28f, stride);
    sheep_leg(l, 0.16f, 0.28f, -stride);
    sheep_leg(l, -0.16f, -0.28f, -stride);
    sheep_leg(l, 0.16f, -0.28f, stride);

    float hy = graze ? 0.46f : 0.88f;
    float hz = graze ? 0.56f : 0.50f;
    bx(l, 0, hy, hz, 0.12f, 0.14f, 0.16f, face, faceg, faceb);
    bx(l, 0, hy - 0.04f, hz + 0.15f, 0.09f, 0.09f, 0.08f, face, faceg, faceb);
    bxr(l, -0.13f, hy + 0.08f, hz, 0.06f, 0.025f, 0.04f, 0.5f, 0, face, faceg, faceb);
    bxr(l, 0.13f, hy + 0.08f, hz, 0.06f, 0.025f, 0.04f, -0.5f, 0, face, faceg, faceb);
    bx(l, -0.05f, hy + 0.02f, hz + 0.10f, 0.014f, 0.02f, 0.012f, 18, 15, 14);
    bx(l, 0.05f, hy + 0.02f, hz + 0.10f, 0.014f, 0.02f, 0.012f, 18, 15, 14);
    bx(l, 0, 0.86f, -0.44f, 0.06f, 0.08f, 0.06f, wool2, wool2g, wool2b);
}

static const int tractor_paint[4][3] = { { 58, 116, 62 }, { 148, 52, 44 }, { 52, 82, 142 }, { 190, 118, 42 } };
static const int combine_paint[3][3] = { { 70, 130, 60 }, { 152, 54, 44 }, { 198, 158, 48 } };

static void build_tractor(BoxList *l, int variant)
{
    const int (*body)[3] = tractor_paint;
    int r = body[variant & 3][0], g = body[variant & 3][1], b = body[variant & 3][2];
    int dr = r * 3 / 4, dg = g * 3 / 4, db = b * 3 / 4;
    const int tire = 32, tireg = 32, tireb = 32;
    const int metal = 92, metalg = 98, metalb = 102;
    const int glass = 150, glassg = 185, glassb = 195;
    const int yellow = 220, yellowg = 190, yellowb = 80;

    bx(l, -1.02f, 0.86f, -0.65f, 0.28f, 0.86f, 0.86f, tire, tireg, tireb);
    bx(l, 1.02f, 0.86f, -0.65f, 0.28f, 0.86f, 0.86f, tire, tireg, tireb);
    bx(l, -0.88f, 0.48f, 1.22f, 0.18f, 0.48f, 0.48f, tire, tireg, tireb);
    bx(l, 0.88f, 0.48f, 1.22f, 0.18f, 0.48f, 0.48f, tire, tireg, tireb);
    bx(l, -1.02f, 0.86f, -0.65f, 0.12f, 0.34f, 0.34f, metal, metalg, metalb);
    bx(l, 1.02f, 0.86f, -0.65f, 0.12f, 0.34f, 0.34f, metal, metalg, metalb);
    bx(l, 0, 0.82f, 0.12f, 0.55f, 0.24f, 1.28f, dr, dg, db);
    bx(l, 0, 1.15f, 0.55f, 0.45f, 0.34f, 0.74f, r, g, b);
    bx(l, 0, 1.05f, 1.32f, 0.40f, 0.25f, 0.06f, metal, metalg, metalb);
    bx(l, 0, 1.92f, -0.35f, 0.55f, 0.64f, 0.55f, r, g, b);
    bx(l, 0, 1.92f, 0.22f, 0.48f, 0.44f, 0.03f, glass, glassg, glassb);
    bx(l, -0.56f, 1.92f, -0.35f, 0.03f, 0.44f, 0.44f, glass, glassg, glassb);
    bx(l, 0.56f, 1.92f, -0.35f, 0.03f, 0.44f, 0.44f, glass, glassg, glassb);
    bx(l, 0, 1.92f, -0.92f, 0.48f, 0.44f, 0.03f, glass, glassg, glassb);
    bx(l, 0, 2.62f, -0.35f, 0.60f, 0.06f, 0.60f, dr, dg, db);
    bx(l, 0.38f, 1.68f, 0.82f, 0.05f, 0.55f, 0.05f, metal, metalg, metalb);
    bx(l, 0.42f, 2.18f, 0.78f, 0.05f, 0.22f, 0.05f, metal, metalg, metalb);
    bx(l, -1.02f, 1.76f, -0.65f, 0.30f, 0.08f, 0.80f, r, g, b);
    bx(l, 1.02f, 1.76f, -0.65f, 0.30f, 0.08f, 0.80f, r, g, b);
    bx(l, 0, 0.68f, -1.45f, 0.35f, 0.10f, 0.12f, metal, metalg, metalb);
    bx(l, -0.35f, 1.15f, 1.34f, 0.10f, 0.08f, 0.03f, yellow, yellowg, yellowb);
    bx(l, 0.35f, 1.15f, 1.34f, 0.10f, 0.08f, 0.03f, yellow, yellowg, yellowb);
    bx(l, 0, 0.62f, 1.48f, 0.50f, 0.20f, 0.15f, dr, dg, db);
    bx(l, 0, 2.70f, -0.35f, 0.08f, 0.05f, 0.08f, 230, 180, 40);
}

static void build_combine(BoxList *l, int variant)
{
    const int (*body)[3] = combine_paint;
    int r = body[variant % 3][0], g = body[variant % 3][1], b = body[variant % 3][2];
    int dr = r * 3 / 4, dg = g * 3 / 4, db = b * 3 / 4;
    const int tire = 32, tireg = 32, tireb = 32;
    const int metal = 92, metalg = 98, metalb = 102;
    const int glass = 150, glassg = 185, glassb = 195;
    const int yellow = 220, yellowg = 190, yellowb = 60;

    bx(l, -1.30f, 0.85f, 0.90f, 0.35f, 0.85f, 0.85f, tire, tireg, tireb);
    bx(l, 1.30f, 0.85f, 0.90f, 0.35f, 0.85f, 0.85f, tire, tireg, tireb);
    bx(l, -1.10f, 0.60f, -1.30f, 0.25f, 0.60f, 0.60f, tire, tireg, tireb);
    bx(l, 1.10f, 0.60f, -1.30f, 0.25f, 0.60f, 0.60f, tire, tireg, tireb);
    bx(l, 0, 1.70f, 0, 1.20f, 0.70f, 1.80f, r, g, b);
    bx(l, 0, 2.60f, -0.30f, 1.00f, 0.50f, 1.10f, dr, dg, db);
    bx(l, 0, 2.78f, 1.02f, 0.58f, 0.58f, 0.52f, r, g, b);
    bx(l, 0, 2.78f, 1.55f, 0.50f, 0.42f, 0.03f, glass, glassg, glassb);
    bx(l, -0.59f, 2.78f, 1.02f, 0.03f, 0.42f, 0.42f, glass, glassg, glassb);
    bx(l, 0.59f, 2.78f, 1.02f, 0.03f, 0.42f, 0.42f, glass, glassg, glassb);
    bx(l, 0, 1.18f, 1.72f, 0.70f, 0.44f, 0.52f, r, g, b);
    bx(l, 0, 0.80f, 2.20f, 2.20f, 0.12f, 0.24f, yellow, yellowg, yellowb);
    bx(l, 0, 1.30f, 2.30f, 2.20f, 0.16f, 0.16f, yellow, yellowg, yellowb);
    bx(l, -2.20f, 1.05f, 2.15f, 0.10f, 0.35f, 0.35f, metal, metalg, metalb);
    bx(l, 2.20f, 1.05f, 2.15f, 0.10f, 0.35f, 0.35f, metal, metalg, metalb);
    bx(l, 1.25f, 2.95f, -0.30f, 0.10f, 0.10f, 1.30f, yellow, yellowg, yellowb);
    bx(l, 0, 2.35f, -1.45f, 0.30f, 0.30f, 0.30f, metal, metalg, metalb);
    bx(l, 0, 1.05f, 1.45f, 0.12f, 0.35f, 0.08f, metal, metalg, metalb);
}

static void build_corn(BoxList *l, bool cut)
{
    const int stem = 82, stemg = 100, stemb = 50;
    const int leaf1 = 98, leaf1g = 118, leaf1b = 54;
    const int leaf2 = 72, leaf2g = 90, leaf2b = 44;
    const int tassel = 184, tasselg = 182, tasselb = 118;
    const int cob = 198, cobg = 180, cobb = 104;
    const int husk = 118, huskg = 142, huskb = 68;
    const int dry = 176, dryg = 158, dryb = 102;

    /* A 9.5 m x 5.5 m stand: four rows, ten stalks per row. Patches tile the
       field edge to edge so the rows line up across the whole crop. */
    for (int row = 0; row < 4; row++) {
        float z = -2.0625f + row * 1.375f;
        for (int k = 0; k < 10; k++) {
            float x = -4.275f + k * 0.95f;
            float h = 2.05f + 0.30f * (float)((k * 7 + row * 3) % 5) / 4.0f;
            if (cut) {
                bx(l, x, 0.15f, z, 0.018f, 0.15f, 0.018f, dry, dryg, dryb);
                seg(l, x, 0.10f, z, x + 0.22f, 0.34f, z + 0.05f, 0.05f, 0.012f, dry, dryg, dryb);
                seg(l, x, 0.08f, z, x - 0.18f, 0.28f, z - 0.04f, 0.05f, 0.012f, dry, dryg, dryb);
                continue;
            }
            bx(l, x, h * 0.5f, z, 0.016f, h * 0.5f, 0.016f, stem, stemg, stemb);

            for (int leaf = 0; leaf < 6; leaf++) {
                float yaw = (float)(leaf * 1.9f + k * 0.85f + row * 0.55f);
                float ly = 0.48f + leaf * 0.27f;
                float reach = 0.34f + 0.05f * (float)((leaf + k) % 3);
                float lift = 0.30f - leaf * 0.025f;
                float cx = cosf(yaw), sz = -sinf(yaw);
                int lr = (leaf & 1) ? leaf1 : leaf2;
                int lg = (leaf & 1) ? leaf1g : leaf2g;
                int lb = (leaf & 1) ? leaf1b : leaf2b;
                float mx = x + cx * reach, my = ly + lift, mz = z + sz * reach;
                float tx = mx + cx * (reach * 0.85f), ty = my - 0.20f, tz = mz + sz * (reach * 0.85f);
                seg(l, x, ly, z, mx, my, mz, 0.055f, 0.010f, lr, lg, lb);
                seg(l, mx, my, mz, tx, ty, tz, 0.050f, 0.009f, lr, lg, lb);
            }

            seg(l, x, h, z, x, h + 0.30f, z, 0.022f, 0.022f, tassel, tasselg, tasselb);
            seg(l, x, h + 0.10f, z, x + 0.09f, h + 0.34f, z + 0.03f, 0.016f, 0.016f, tassel, tasselg, tasselb);
            seg(l, x, h + 0.10f, z, x - 0.08f, h + 0.33f, z - 0.03f, 0.016f, 0.016f, tassel, tasselg, tasselb);

            if ((k + row) % 3 == 0) {
                bx(l, x + 0.055f, h * 0.52f, z + 0.04f, 0.030f, 0.10f, 0.030f, cob, cobg, cobb);
                bx(l, x + 0.055f, h * 0.52f + 0.11f, z + 0.04f, 0.022f, 0.035f, 0.022f, husk, huskg, huskb);
            }
        }
    }
}

/* Distant corn: a dense green hedge with tassels. Keeps fields full-looking
   without drawing every leaf past the point where a leaf is a pixel. */
static void build_corn_lod(BoxList *l)
{
    const int low = 52, lowg = 74, lowb = 36;
    const int mid = 68, midg = 92, midb = 42;
    const int high = 86, highg = 106, highb = 48;
    const int tassel = 176, tasselg = 174, tasselb = 110;
    for (int row = 0; row < 4; row++) {
        float z = -2.0625f + row * 1.375f;
        bx(l, 0, 0.40f, z, 4.75f, 0.40f, 0.30f, low, lowg, lowb);
        bx(l, 0, 1.05f, z, 4.75f, 0.55f, 0.26f, mid, midg, midb);
        bx(l, 0, 1.70f, z, 4.75f, 0.45f, 0.18f, high, highg, highb);
        for (int k = 0; k < 6; k++)
            bx(l, -3.8f + k * 1.52f, 2.20f, z, 0.018f, 0.16f, 0.018f, tassel, tasselg, tasselb);
    }
}

/* A farm machine as a drivable car model. Its wheels come off the body and
   become an octagonal wheel that spins; body panels take the car's paint
   (alpha 255), glass and lamps get the car shader's glass and headlight
   materials, everything else keeps its baked colour. Model space puts the
   origin under the middle of the wheelbase, hence dz. */
static void farm_car(int model, const BoxList *src, int wheels, const int *paint, float dz, float wr, float ww,
                     float wx, float wz, Vector3 size, Vector3 seat, float mass)
{
    static BoxList o;
    o.n = 0;
    for (int i = wheels; i < src->n; i++) {
        BoxDef d = src->b[i];
        d.cz -= dz;
        d.a = 0;
        int k = d.r == paint[0] && d.g == paint[1] ? 255 : d.r == paint[0] * 3 / 4 && d.g == paint[1] * 3 / 4 ? 190 : 0;
        if (k) { d.r = d.g = d.b = (unsigned char)k; d.a = 255; }
        else if (d.r == 150 && d.g == 185) d.a = 128;
        else if (d.r == 220 && d.b == 80) d.a = 64;   // tractor lamps, not the combine header
        o.b[o.n++] = d;
    }
    CarModel *m = &car_models[model];
    m->body = box_mesh(o.b, o.n);
    o.n = 0;
    for (int k = 0; k < 4; k++) bxr(&o, 0, 0, 0, wr, wr * 0.414f, ww, PI * 0.5f, k * PI / 4, 30, 30, 30);
    bxr(&o, 0, 0, 0, wr * 0.42f, wr * 0.42f, ww + 0.03f, PI * 0.5f, 0, 150, 150, 140);
    for (int i = 0; i < o.n; i++) o.b[i].a = 0;
    m->wheel = box_mesh(o.b, o.n);
    m->wheel_r = wr;
    for (int w = 0; w < 4; w++) m->wheel_pos[w] = (Vector3){ (w & 1) ? -wx : wx, wr, w < 2 ? wz : -wz };
    m->size = size;
    m->seat = seat;
    m->mass_kg = mass;
}

static void build_meshes(void)
{
    BoxList l;
    for (int p = 0; p < POSE_COUNT; p++) {
        l.n = 0; build_cow(&l, p); cow_mesh[p] = box_mesh(l.b, l.n);
        l.n = 0; build_horse(&l, p); horse_mesh[p] = box_mesh(l.b, l.n);
        l.n = 0; build_sheep(&l, p); sheep_mesh[p] = box_mesh(l.b, l.n);
    }
    for (int v = 0; v < 4; v++) {
        l.n = 0; build_tractor(&l, v); tractor_mesh[v] = box_mesh(l.b, l.n);
    }
    for (int v = 0; v < 3; v++) {
        l.n = 0; build_combine(&l, v); combine_mesh[v] = box_mesh(l.b, l.n);
    }
    l.n = 0; build_corn(&l, false); corn_mesh = box_mesh(l.b, l.n);
    l.n = 0; build_corn_lod(&l); corn_lod_mesh = box_mesh(l.b, l.n);
    l.n = 0; build_corn(&l, true); stubble_mesh = box_mesh(l.b, l.n);
    l.n = 0; build_tractor(&l, 0);
    farm_car(CAR_TRACTOR, &l, 6, tractor_paint[0], 0.285f, 0.86f, 0.28f, 1.02f, 0.935f, (Vector3){ 2.6f, 2.75f, 3.3f },
             (Vector3){ 0.01f, 1.45f, -0.64f }, 4200);
    l.n = 0; build_combine(&l, 0);
    farm_car(CAR_COMBINE, &l, 4, combine_paint[0], -0.2f, 0.85f, 0.35f, 1.30f, 1.1f, (Vector3){ 4.6f, 3.4f, 5.0f },
             (Vector3){ 0.01f, 2.45f, 1.22f }, 11000);
    meshes_ready = true;
}

static int corn_cell(float x, float z)
{
    int cx = (int)floorf((x - CG_CH0) / CG_CELL), cz = (int)floorf((z - CG_CH0) / CG_CELL);
    cx = cx < 0 ? 0 : cx >= CG_N ? CG_N - 1 : cx;
    cz = cz < 0 ? 0 : cz >= CG_N ? CG_N - 1 : cz;
    return cz * CG_N + cx;
}

static void add_corn(Vector3 p, float yaw, float scale)
{
    if (n_corn >= MAX_CORN) return;
    corn[n_corn] = (CornPatch){ true, p, yaw, scale };
    int c = corn_cell(p.x, p.z);
    corn_next[n_corn] = corn_head[c];
    corn_head[c] = n_corn;
    n_corn++;
}

static Color cow_tint(void)
{
    static const Color t[] = {
        { 255, 250, 242, 255 }, { 238, 232, 222, 255 }, { 214, 206, 196, 255 }, { 246, 240, 230, 255 },
        { 198, 158, 122, 255 }, { 166, 132, 102, 255 },
    };
    return t[rnd() % (sizeof t / sizeof *t)];
}

static Color horse_tint(void)
{
    static const Color t[] = {
        { 255, 244, 230, 255 }, { 224, 180, 136, 255 }, { 190, 146, 108, 255 }, { 150, 132, 120, 255 },
    };
    return t[rnd() % (sizeof t / sizeof *t)];
}

static Color sheep_tint(void)
{
    static const Color t[] = {
        { 255, 252, 244, 255 }, { 238, 234, 224, 255 }, { 214, 208, 196, 255 },
    };
    return t[rnd() % (sizeof t / sizeof *t)];
}

static void spawn_animals(const CountryField *f, int n)
{
    if (n_animals >= MAX_ANIMALS) return;
    /* Some pastures run sheep, some cattle, and a few keep a horse with them. */
    int flock = (int)(rnd() % 100);
    int groups = 2 + (int)(rnd() % 2);
    int made = 0;
    for (int g = 0; g < groups && made < n; g++) {
        float cx, cz;
        if (g == 0 && rnd() % 2 == 0) {
            cx = f->x1 - 30;                     /* gathered at the trough */
            cz = f->z0 + 22;
        } else {
            cx = frand(f->x0 + 28, f->x1 - 28);
            cz = frand(f->z0 + 28, f->z1 - 28);
        }
        int want = (n - made + groups - g - 1) / (groups - g);
        for (int i = 0; i < want && made < n && n_animals < MAX_ANIMALS; i++) {
            Vector3 p = { Clamp(cx + frand(-7, 7), f->x0 + 8, f->x1 - 8), 0,
                          Clamp(cz + frand(-7, 7), f->z0 + 8, f->z1 - 8) };
            p.y = ground_y(p.x, p.z);
            if (world_push(&p, 0.8f, 1.9f)) continue;
            int roll = (int)(rnd() % 100);
            AnimalKind kind;
            if (flock < 25)
                kind = roll < 92 ? AN_SHEEP : AN_HORSE;
            else if (flock < 42)
                kind = roll < 55 ? AN_SHEEP : roll < 96 ? AN_COW : AN_HORSE;
            else
                kind = roll < 86 ? AN_COW : roll < 94 ? AN_SHEEP : AN_HORSE;
            Color tint = kind == AN_HORSE ? horse_tint() : kind == AN_SHEEP ? sheep_tint() : cow_tint();
            animals[n_animals] = (Animal){
                true, kind, AS_GRAZE, *f, p, frand(0, 2 * PI), 0, 0, frand(1, 6), frand(0, 6),
                frand(0.90f, 1.06f), tint
            };
            n_animals++;
            made++;
        }
    }
}

static void spawn_tractors(void)
{
    int moving = 24;
    for (int tries = 0; tries < 900 && n_tractors < moving; tries++) {
        if (nlanes <= 0) return;
        int l = (int)(rnd() % (uint32_t)nlanes);
        if (lanes[l].len < 55 || lanes[l].nnext <= 0) continue;
        float t = frand(4, lanes[l].len - 12);
        Vector3 p = Vector3Lerp(lanes[l].a, lanes[l].b, t / lanes[l].len);
        p.y = ground_y(p.x, p.z);
        if (world_push(&p, 1.5f, 2.6f)) continue;
        Vector3 d = Vector3Normalize(Vector3Subtract(lanes[l].b, lanes[l].a));
        tractors[n_tractors] = (Tractor){ true, p, atan2f(d.x, d.z), t / lanes[l].len,
                                          frand(4.5f, 6.5f), l, (int)(rnd() % 4) };
        n_tractors++;
    }
    CountryParking spots[256];
    int np = country_parking(spots, 256);
    for (int i = 0; i < np && n_tractors < MAX_TRACTORS; i++) {
        if (spots[i].kind != 1) continue;
        Vector3 p = spots[i].p;
        if (world_push(&p, 1.6f, 2.6f)) continue;
        tractors[n_tractors] = (Tractor){ true, p, spots[i].yaw, 0, 0, -1, (int)(rnd() % 4) };
        n_tractors++;
    }
}

static void spawn_combines(const CountryField *fields, int nf)
{
    for (int i = 0; i < nf && n_combines < MAX_COMBINES; i++) {
        const CountryField *f = &fields[i];
        if (f->kind != COUNTRY_CORN) continue;
        if (rnd() % 100 >= 45) continue;
        Combine c = { 0 };
        c.used = true;
        c.field = *f;
        c.axis = f->axis;
        c.dir = 1;
        c.row_step = 5.5f;
        c.speed = frand(2.0f, 2.8f);
        c.variant = (int)(rnd() % 3);
        if (c.axis == 0) {
            c.row = f->z0 + 10;
            c.p = (Vector3){ f->x0 + 10, 0, c.row };
            c.yaw = PI * 0.5f;
        } else {
            c.row = f->x0 + 10;
            c.p = (Vector3){ c.row, 0, f->z0 + 10 };
            c.yaw = 0;
        }
        if (world_push(&c.p, 2.2f, 3.2f)) continue;
        combines[n_combines++] = c;
    }
}

void rural_init(uint32_t seed)
{
    (void)seed;
    if (!country_active) return;
    if (!meshes_ready) build_meshes();
    n_animals = n_tractors = n_combines = n_corn = 0;
    memset(corn_head, -1, sizeof corn_head);

    CountryField fields[160];
    int nf = country_fields(fields, 160);
    int corn_fields = 0;
    for (int i = 0; i < nf; i++) if (fields[i].kind == COUNTRY_CORN) corn_fields++;
    int budget = corn_fields > 0 ? MAX_CORN / corn_fields : 0;

    for (int i = 0; i < nf; i++) {
        const CountryField *f = &fields[i];
        if (f->kind == COUNTRY_CORN) {
            int placed = 0;
            float yaw = f->axis == 0 ? 0 : PI * 0.5f;
            if (f->axis == 0) {
                for (float z = f->z0 + 3; z <= f->z1 - 3 && placed < budget; z += 5.5f)
                    for (float x = f->x0 + 5; x <= f->x1 - 5 && placed < budget; x += 9.5f) {
                        add_corn((Vector3){ x, 0, z }, yaw, frand(0.94f, 1.06f));
                        placed++;
                    }
            } else {
                for (float x = f->x0 + 3; x <= f->x1 - 3 && placed < budget; x += 5.5f)
                    for (float z = f->z0 + 5; z <= f->z1 - 5 && placed < budget; z += 9.5f) {
                        add_corn((Vector3){ x, 0, z }, yaw, frand(0.94f, 1.06f));
                        placed++;
                    }
            }
        } else if (f->kind == COUNTRY_PASTURE) {
            spawn_animals(f, 8 + (int)(rnd() % 6));
        }
    }
    spawn_tractors();
    spawn_combines(fields, nf);

    CountryParking spots[256];
    int np = country_parking(spots, 256);
    int parked = 0;
    for (int i = 0; i < np && parked < 24; i++) {
        if (spots[i].kind != 0) continue;
        Vector3 p = spots[i].p;
        if (world_push(&p, 1.2f, 2.0f)) continue;
        if (car_spawn(CAR_PICKUP, p, spots[i].yaw, AI_PARKED) >= 0) parked++;
    }
    fprintf(stderr, "rural: %d corn patches, %d livestock, %d tractors, %d combines, %d parked pickups\n",
            n_corn, n_animals, n_tractors, n_combines, parked);
    if (getenv("RURAL_DEBUG"))
        for (int i = 0; i < n_animals; i++)
            fprintf(stderr, "rural-animal %d %d %.1f %.1f %.1f\n", i, (int)animals[i].kind,
                    animals[i].p.x, animals[i].p.z, animals[i].yaw);
    if (getenv("RURAL_DEBUG"))
        for (int i = 0; i < n_tractors + n_combines; i++) {
            Vector3 q = i < n_tractors ? tractors[i].p : combines[i - n_tractors].p;
            fprintf(stderr, "rural-machine %d %s %.1f %.1f\n", i, i < n_tractors ? (tractors[i].lane < 0 ? "parked" : "tractor") : "combine", q.x, q.z);
        }
}

static int ridden = -1;

static void update_animals(float dt)
{
    for (int i = 0; i < n_animals; i++) {
        Animal *a = &animals[i];
        if (!a->used || i == ridden) continue;
        int threat = -1;
        float threat_d2 = 22 * 22;
        for (int k = 0; k < MAX_CARS; k++) {
            Car *c = &cars[k];
            if (!c->used || fabsf(car_speed(c)) < 4) continue;
            float dx = c->pos.x - a->p.x, dz = c->pos.z - a->p.z, d2 = dx * dx + dz * dz;
            if (d2 < threat_d2) { threat_d2 = d2; threat = k; }
        }
        float sx = a->p.x - tornado.p.x, sz = a->p.z - tornado.p.z;
        if (tornado.power > 0.2f && sx * sx + sz * sz < 150 * 150) {
            a->panic = 3;
            a->state = AS_FLEE;
            a->yaw = atan2f(sx, sz) + 0.5f;
        } else if (threat >= 0) {
            a->panic = 2.5f;
            a->state = AS_FLEE;
            Vector3 d = Vector3Subtract(a->p, cars[threat].pos);
            a->yaw = atan2f(d.x, d.z);
        } else if (a->panic > 0) {
            a->panic -= dt;
            a->state = AS_FLEE;
        } else {
            a->timer -= dt;
            if (a->timer <= 0) {
                a->state = rnd() % 100 < 55 ? AS_GRAZE : AS_WALK;
                a->timer = frand(3, 8);
                if (a->state == AS_WALK) a->yaw = frand(0, 2 * PI);
            }
        }
        float walk = a->kind == AN_HORSE ? 1.2f : a->kind == AN_SHEEP ? 0.6f : 0.8f;
        float run = a->kind == AN_HORSE ? 7.2f : a->kind == AN_SHEEP ? 4.2f : 5.2f;
        float speed = a->state == AS_FLEE ? run : a->state == AS_WALK ? walk : 0;
        if (speed > 0) {
            a->p.x += sinf(a->yaw) * speed * dt;
            a->p.z += cosf(a->yaw) * speed * dt;
            a->phase += speed * dt * 2.2f;
        }
        for (int k = i + 1; k < n_animals; k++) {
            Animal *b = &animals[k];
            if (!b->used) continue;
            float dx = b->p.x - a->p.x, dz = b->p.z - a->p.z;
            float d2 = dx * dx + dz * dz, min = 1.35f;
            if (d2 >= min * min || d2 < 1e-6f) continue;
            float d = sqrtf(d2), push = (min - d) * 0.5f / d;
            a->p.x -= dx * push; a->p.z -= dz * push;
            b->p.x += dx * push; b->p.z += dz * push;
        }
        float inset = 4.0f;
        float nx = Clamp(a->p.x, a->home.x0 + inset, a->home.x1 - inset);
        float nz = Clamp(a->p.z, a->home.z0 + inset, a->home.z1 - inset);
        if (nx != a->p.x || nz != a->p.z) {
            a->p.x = nx; a->p.z = nz;
            a->yaw += PI;
            a->timer = 0;
        }
        a->p.y = ground_y(a->p.x, a->p.z);
        if (world_push(&a->p, a->kind == AN_HORSE ? 0.55f : a->kind == AN_SHEEP ? 0.45f : 0.65f, 1.8f))
            a->timer = 0;
        if (cars_push(&a->p, 0.6f)) a->panic = 2.0f;
    }
}

static void update_tractors(float dt)
{
    for (int i = 0; i < n_tractors; i++) {
        Tractor *t = &tractors[i];
        if (!t->used || t->lane < 0 || nlanes <= 0) continue;
        if (t->lane >= nlanes) t->lane = 0;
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

static void mow_at(Vector3 p, float radius);

static void update_combines(float dt)
{
    for (int i = 0; i < n_combines; i++) {
        Combine *c = &combines[i];
        if (!c->used) continue;
        float step = c->speed * dt;
        if (c->axis == 0) {
            c->p.x += c->dir * step;
            if (c->p.x > c->field.x1 - 5) { c->p.x = c->field.x1 - 5; c->dir = -1; c->row += c->row_step; }
            if (c->p.x < c->field.x0 + 5) { c->p.x = c->field.x0 + 5; c->dir = 1; c->row += c->row_step; }
            if (c->row > c->field.z1 - 5) c->row = c->field.z0 + 8;
            c->p.z = c->row;
            c->yaw = c->dir > 0 ? PI * 0.5f : -PI * 0.5f;
        } else {
            c->p.z += c->dir * step;
            if (c->p.z > c->field.z1 - 5) { c->p.z = c->field.z1 - 5; c->dir = -1; c->row += c->row_step; }
            if (c->p.z < c->field.z0 + 5) { c->p.z = c->field.z0 + 5; c->dir = 1; c->row += c->row_step; }
            if (c->row > c->field.x1 - 5) c->row = c->field.x0 + 8;
            c->p.x = c->row;
            c->yaw = c->dir > 0 ? 0 : PI;
        }
        c->p.y = ground_y(c->p.x, c->p.z);
        Vector3 fwd = { sinf(c->yaw), 0, cosf(c->yaw) };
        mow_at(Vector3Add(c->p, Vector3Scale(fwd, 2.2f)), 4.8f);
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
        mow_at(c->pos, 2.6f + car_models[c->model].size.x * 0.5f);
    }
    for (int i = 0; i < n_tractors; i++) mow_at(tractors[i].p, 2.8f);
    if (tornado.power > 0.3f) mow_at(tornado.p, 11 * tornado.power);
}

void rural_tick(float dt)
{
    if (!country_active || !meshes_ready) return;
    update_animals(dt);
    update_tractors(dt);
    update_combines(dt);
    mow_corn();
}

void rural_stats(int *alive, int *cut, int *livestock, int *tractors, int *combines_out)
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
    if (combines_out) *combines_out = n_combines;
}

bool rural_push(Vector3 *p, float radius)
{
    bool hit = false;
    for (int i = 0; i < n_tractors; i++) {
        float r = radius + 1.25f;
        float dx = p->x - tractors[i].p.x, dz = p->z - tractors[i].p.z;
        float d2 = dx * dx + dz * dz;
        if (d2 >= r * r || d2 < 1e-6f) continue;
        float d = sqrtf(d2), s = (r - d) / d;
        p->x += dx * s; p->z += dz * s; hit = true;
    }
    for (int i = 0; i < n_combines; i++) {
        float r = radius + 2.2f;
        float dx = p->x - combines[i].p.x, dz = p->z - combines[i].p.z;
        float d2 = dx * dx + dz * dz;
        if (d2 >= r * r || d2 < 1e-6f) continue;
        float d = sqrtf(d2), s = (r - d) / d;
        p->x += dx * s; p->z += dz * s; hit = true;
    }
    return hit;
}

static Matrix pose(Vector3 p, float yaw)
{
    return MatrixMultiply(MatrixRotateY(yaw), MatrixTranslate(p.x, p.y, p.z));
}

static Matrix pose_scaled(Vector3 p, float yaw, float scale)
{
    return MatrixMultiply(MatrixMultiply(MatrixScale(scale, scale, scale), MatrixRotateY(yaw)),
                          MatrixTranslate(p.x, p.y, p.z));
}

void rural_draw(int pass)
{
    if (!country_active || !meshes_ready) return;
    float maxd = pass == PASS_SHADOW ? 70 : 230;
    float maxd2 = maxd * maxd;
    for (int i = 0; i < n_animals; i++) {
        Animal *a = &animals[i];
        if (!a->used) continue;
        float dx = a->p.x - cam.position.x, dz = a->p.z - cam.position.z;
        if (dx * dx + dz * dz > maxd2) continue;
        Vector3 p = a->p;
        bool moving = a->state == AS_FLEE || a->state == AS_WALK;
        int pose = a->state == AS_GRAZE && a->panic <= 0 ? POSE_GRAZE
                 : moving ? POSE_WALK_A + ((int)(a->phase * 1.6f) & 1) : POSE_STAND;
        float bob = moving ? sinf(a->phase * 6.2832f) * 0.025f : 0;
        if (pass == PASS_MAIN) p.y += bob;
        Mesh m = a->kind == AN_HORSE ? horse_mesh[pose]
               : a->kind == AN_SHEEP ? sheep_mesh[pose] : cow_mesh[pose];
        draw_mesh(m, pose_scaled(p, a->yaw, a->scale), a->tint, MAT_PROP);
    }
    for (int i = 0; i < n_tractors; i++) {
        Tractor *t = &tractors[i];
        float dx = t->p.x - cam.position.x, dz = t->p.z - cam.position.z;
        if (dx * dx + dz * dz > maxd2) continue;
        draw_mesh(tractor_mesh[t->variant & 3], pose(t->p, t->yaw), WHITE, MAT_PROP);
    }
    for (int i = 0; i < n_combines; i++) {
        Combine *c = &combines[i];
        float dx = c->p.x - cam.position.x, dz = c->p.z - cam.position.z;
        if (dx * dx + dz * dz > maxd2) continue;
        draw_mesh(combine_mesh[c->variant % 3], pose(c->p, c->yaw), WHITE, MAT_PROP);
    }
    if (pass != PASS_MAIN) return;
    for (int i = 0; i < n_corn; i++) {
        CornPatch *c = &corn[i];
        float dx = c->p.x - cam.position.x, dz = c->p.z - cam.position.z;
        float d2 = dx * dx + dz * dz;
        if (d2 > 110 * 110) continue;
        static const Color tints[] = { { 255, 250, 230, 255 }, { 238, 255, 226, 255 }, { 255, 242, 210, 255 } };
        if (!c->alive) {
            if (d2 < 85 * 85)
                draw_mesh(stubble_mesh, pose_scaled(c->p, c->yaw, c->scale), (Color){ 190, 165, 110, 255 }, MAT_PROP);
        } else if (d2 < 58 * 58) {
            draw_mesh(corn_mesh, pose_scaled(c->p, c->yaw, c->scale), tints[i % 3], MAT_PROP);
        } else {
            draw_mesh(corn_lod_mesh, pose_scaled(c->p, c->yaw, c->scale), tints[i % 3], MAT_PROP);
        }
    }
}

/* Stealing: the nearest tractor or combine is swapped for a parked car of the
   same machine and paint, so the normal walk-to-the-door and theft code runs. */
int rural_claim(Vector3 p)
{
    if (!country_active || !meshes_ready) return -1;
    int best = -1, kind = 0;
    float bd = 5.5f * 5.5f;
    for (int i = 0; i < n_tractors + n_combines; i++) {
        Vector3 q = i < n_tractors ? tractors[i].p : combines[i - n_tractors].p;
        float dx = q.x - p.x, dz = q.z - p.z, d2 = dx * dx + dz * dz;
        if (d2 < bd) { bd = d2; best = i; }
    }
    if (best < 0) return -1;
    Vector3 at;
    float yaw;
    const int *paint;
    int model;
    if (best < n_tractors) {
        Tractor *t = &tractors[best];
        at = t->p; yaw = t->yaw; paint = tractor_paint[t->variant & 3]; model = CAR_TRACTOR;
        at = Vector3Add(at, (Vector3){ sinf(yaw) * 0.285f, 0, cosf(yaw) * 0.285f });
        tractors[best] = tractors[--n_tractors];
    } else {
        Combine *c = &combines[best - n_tractors];
        at = c->p; yaw = c->yaw; paint = combine_paint[c->variant % 3]; model = CAR_COMBINE;
        at = Vector3Add(at, (Vector3){ sinf(yaw) * -0.2f, 0, cosf(yaw) * -0.2f });
        *c = combines[--n_combines];
        kind = 1;
    }
    (void)kind;
    int ci = car_spawn(model, at, yaw, AI_PARKED);
    if (ci >= 0) cars[ci].paint = (Color){ (unsigned char)paint[0], (unsigned char)paint[1], (unsigned char)paint[2], 255 };
    return ci;
}

#ifdef COPS_TEST
/* Trailer capture: the nearest tractor, combine, cow, horse or the tornado to `from`, so a script can stand
   the player beside it. Parked tractors (no lane) are preferred, since a moving one drives off. */
bool rural_find(const char *kind, Vector3 from, Vector3 *at, float *yaw)
{
    float bd = 1e18f;
    bool got = false;
#define TRY(q, y) do { float dx = (q).x - from.x, dz = (q).z - from.z, d2 = dx * dx + dz * dz; \
                       if (d2 < bd) { bd = d2; *at = (q); *yaw = (y); got = true; } } while (0)
    if (!strcmp(kind, "tractor")) { for (int i = 0; i < n_tractors; i++) if (tractors[i].lane < 0) TRY(tractors[i].p, tractors[i].yaw); }
    else if (!strcmp(kind, "combine")) { for (int i = 0; i < n_combines; i++) TRY(combines[i].p, combines[i].yaw); }
    else if (!strcmp(kind, "cow") || !strcmp(kind, "horse")) {
        AnimalKind k = kind[0] == 'c' ? AN_COW : AN_HORSE;
        for (int i = 0; i < n_animals; i++) if (animals[i].used && animals[i].kind == k) TRY(animals[i].p, animals[i].yaw);
    } else if (!strcmp(kind, "tornado") && tornado.power > 0) TRY(tornado.p, atan2f(tornado.dir.x, tornado.dir.z));
#undef TRY
    return got;
}
#endif

bool rural_mount(Vector3 p)
{
    if (!country_active) return false;
    float bd = 2.6f * 2.6f;
    for (int i = 0; i < n_animals; i++) {
        Animal *a = &animals[i];
        float dx = a->p.x - p.x, dz = a->p.z - p.z, d2 = dx * dx + dz * dz;
        if (a->used && a->kind != AN_SHEEP && d2 < bd) { bd = d2; ridden = i; }
    }
    if (ridden < 0) return false;
    animals[ridden].panic = 0.1f;
    hud_msg("Riding. W to go, Shift to gallop, F to get off", 4);
    return true;
}

void rural_dismount(void)
{
    if (ridden < 0) return;
    Animal *a = &animals[ridden];
    /* it settles where it was left instead of snapping back to its pasture */
    a->home = (CountryField){ a->p.x - 20, a->p.z - 20, a->p.x + 20, a->p.z + 20, COUNTRY_PASTURE, 0 };
    a->state = AS_GRAZE;
    a->timer = frand(2, 5);
    ridden = -1;
}

/* Riding steers like walking: move keys are relative to the camera and the
   animal turns towards them; Shift gallops. */
bool rural_ride(const Input *in, Vector3 *seat, float *yaw, float dt)
{
    if (ridden < 0) return false;
    Animal *a = &animals[ridden];
    bool horse = a->kind == AN_HORSE;
    Vector3 fwd = { sinf(cam_yaw), 0, cosf(cam_yaw) }, right = { -cosf(cam_yaw), 0, sinf(cam_yaw) };
    Vector3 wish = Vector3Add(Vector3Scale(fwd, in->my), Vector3Scale(right, in->mx));
    float mag = fminf(1, Vector3Length(wish));
    float want = mag < 0.1f ? 0 : mag * ((in->held & BTN_SPRINT) ? (horse ? 12.5f : 6.0f) : (horse ? 4.5f : 2.4f));
    if (mag > 0.1f) {
        float d = atan2f(wish.x, wish.z) - a->yaw;
        d = atan2f(sinf(d), cosf(d));
        a->yaw += Clamp(d, -2.4f * dt, 2.4f * dt);
    }
    a->speed += Clamp(want - a->speed, -9 * dt, 5 * dt);
    a->p.x += sinf(a->yaw) * a->speed * dt;
    a->p.z += cosf(a->yaw) * a->speed * dt;
    Vector4 lim = world_limits();
    a->p.x = Clamp(a->p.x, lim.x + 5, lim.z - 5);
    a->p.z = Clamp(a->p.z, lim.y + 5, lim.w - 5);
    if (world_push(&a->p, horse ? 0.55f : 0.65f, 1.8f)) a->speed *= 0.5f;
    a->p.y = ground_y(a->p.x, a->p.z);
    a->phase += a->speed * dt * (a->speed > 6 ? 1.1f : 2.2f);
    a->state = a->speed > 6 ? AS_FLEE : a->speed > 0.3f ? AS_WALK : AS_GRAZE;
    a->panic = 0.1f;
    float back = (horse ? 1.72f : 1.50f) * a->scale;
    *seat = (Vector3){ a->p.x - sinf(a->yaw) * 0.1f, a->p.y + back + 0.05f, a->p.z - cosf(a->yaw) * 0.1f };
    *yaw = a->yaw;
    return true;
}
