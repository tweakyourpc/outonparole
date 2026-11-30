// Movie cars. Watch the film on the home TV (a couple of minutes, in the room) and its car waits, keys in it, as
// the start car of every trip to the film's city:
//   Ferris Bueller's Day Off  -> the red '61 Spyder in Chicago. Its odometer runs backwards in reverse.
//   Back to the Future        -> the time machine in Hill Valley (any Los Angeles district). Past 70 mph the flux
//                                capacitor and the coils charge; at 88 mph it jumps: a flash, two trails of fire on
//                                the road, the clock lands at another hour, and the police have lost you.
// Unlocks and the Spyder's mileage live in <data dir>/outonparole/unlocks.txt, one key per line.
//
// Twin Pines Mall, 1:20 a.m. (the first time the time machine is found there): a letterboxed cutscene. The
// DeLorean backs down the ramp out of Doc's van in a cloud of exhaust, the gullwings lift, Doc briefs Cash with
// Einstein at his heel, and a van full of gunmen swings into the lot. Then the side mission: get in, lose them, hit
// 88. A second cutscene watches the fire trails burn where the car vanished and lands at 6:00 a.m.: MISSION PASSED.
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <sys/stat.h>
#ifdef _WIN32
#include <direct.h>
#define mkdir(p, m) _mkdir(p)
#endif
#include "game.h"
#include "environment.h"

#define WATCH_TO_UNLOCK 120.0f
#define START_MILES 9746.2
#define M_PER_MILE 1609.344
#define MPH 2.23694f

typedef struct {
    const char *key, *film;
    const char *unlocked[2], *arrived[2];
    int model;
    Color paint;
    double s, n, w, e;      // the city, as a box around its centre
    double spot_lat, spot_lon;   // a film location to start at when the district holds it (0: the nearest road)
    float spot_yaw;              // facing there, radians from north (+z)
} MovieCar;

static const MovieCar mc[] = {
    { "spyder", "ferris bueller",
      { "Cash can't stop thinking about that red Spyder.", "Pick Chicago in the city menu. It'll be waiting." },
      { "Chicago. The red '61 Spyder is here, keys in it.", "Easy on the miles: the odometer is watching." },
      CAR_SPYDER, { 206, 14, 12, 255 }, 41.60, 42.08, -87.97, -87.50 },
    { "delorean", "back to the future",
      { "Cash wants a time machine. Stainless steel.", "Pick Hill Valley in the city menu." },
      { "Hill Valley. The time machine is warmed up.", "Get her up to 88 miles per hour." },
      CAR_DELOREAN, { 168, 170, 176, 255 }, 33.60, 34.45, -118.80, -117.55,
      33.991943, -117.927798, 1.5708f },  // Puente Hills Mall's south lot (Twin Pines Mall): east, 280 m of lot ahead
};
#define NMC (int)(sizeof mc / sizeof *mc)

static bool loaded, unlocked[NMC], tp_done;
static float watched[NMC];
static double miles = START_MILES;
static int car = -1, which = -1, driven_by = -1;
static float since_save, backwards;
static bool told_backwards;

// time machine state
#define TRAIL 40
static Vector3 trail[2][TRAIL], fire[2][TRAIL];
static int ntrail, nfire;
static Vector3 last_mark;
static float fire_t, flash_t;
static bool armed = true, charging;
static float door_t;
static unsigned rng = 0x2545f491u;
static int roll(int n) { rng = rng * 1664525u + 1013904223u; return (int)((rng >> 8) % (unsigned)n); }  // keeps the game's rng alone

static void tp_start(int ci, int van);
static void tp_outro(void);
static void tp_tick(float dt);
static bool tp_doors(float *open);

static void data_path(char *out, size_t n, bool make)
{
    const char *x = getenv("XDG_DATA_HOME"), *h = getenv("HOME");
    char dir[400];
    if (x && *x) snprintf(dir, sizeof dir, "%s/outonparole", x);
    else snprintf(dir, sizeof dir, "%s/.local/share/outonparole", h && *h ? h : ".");
    if (make) {
        char up[400];
        snprintf(up, sizeof up, "%.*s", (int)(strrchr(dir, '/') - dir), dir);
        mkdir(up, 0755);
        mkdir(dir, 0755);
    }
    snprintf(out, n, "%s/unlocks.txt", dir);
}

static void load(void)
{
    if (loaded) return;
    loaded = true;
    char p[420], line[128];
    data_path(p, sizeof p, false);
    FILE *f = fopen(p, "r");
    if (!f) return;
    while (fgets(line, sizeof line, f)) {
        double v;
        line[strcspn(line, "\r\n")] = 0;
        for (int i = 0; i < NMC; i++) if (!strcmp(line, mc[i].key)) unlocked[i] = true;
        if (!strcmp(line, "twinpines")) tp_done = true;
        if (sscanf(line, "spyder_miles %lf", &v) == 1 && v >= 0 && v < 1e7) miles = v;
    }
    fclose(f);
}

static void save(void)
{
    char p[420];
    data_path(p, sizeof p, true);
    FILE *f = fopen(p, "w");
    if (!f) return;
    for (int i = 0; i < NMC; i++) if (unlocked[i]) fprintf(f, "%s\n", mc[i].key);
    if (tp_done) fprintf(f, "twinpines\n");
    fprintf(f, "spyder_miles %.1f\n", miles);
    fclose(f);
    since_save = 0;
}

static void unlock(int i)
{
    load();
    if (unlocked[i]) return;
    unlocked[i] = true;
    save();
    hud_msg(mc[i].unlocked[0], 7);
    hud_msg(mc[i].unlocked[1], 7);
}

bool movie_car_unlock(const char *key)
{
    for (int i = 0; i < NMC; i++) if (!strcmp(key, mc[i].key)) { unlock(i); return true; }
    return false;
}

static bool contains_nocase(const char *s, const char *w)
{
    for (; *s; s++) {
        int k = 0;
        while (w[k] && s[k] && tolower((unsigned char)s[k]) == w[k]) k++;
        if (!w[k]) return true;
    }
    return false;
}

void movie_watch(float dt, const char *title, bool watching)
{
    if (!watching || !title || !*title) return;
    load();
    for (int i = 0; i < NMC; i++) {
        if (unlocked[i] || !contains_nocase(title, mc[i].film)) continue;
        watched[i] += dt;
        if (watched[i] >= WATCH_TO_UNLOCK) unlock(i);
    }
}

static int here(void)
{
    load();
    for (int i = 0; i < NMC; i++)
        if (unlocked[i] && world_in_box(mc[i].s, mc[i].n, mc[i].w, mc[i].e)) return i;
    return -1;
}

int movie_start_model(void)
{
    int i = here();
    return i < 0 ? -1 : mc[i].model;
}

bool movie_start_spot(Vector3 *at, float *yaw)
{
    int i = here();
    if (i < 0 || !mc[i].spot_lat) return false;
    Vector3 p = world_from_latlon(mc[i].spot_lat, mc[i].spot_lon);
    Vector4 b = world_limits();
    if (p.x < b.x + 20 || p.x > b.z - 20 || p.z < b.y + 20 || p.z > b.w - 20) return false;
    *at = p;
    *yaw = mc[i].spot_yaw;
    return true;
}

void movie_parked(int ci)
{
    if (ci < 0 || ci >= MAX_CARS || !cars[ci].used) return;
    for (int i = 0; i < NMC; i++) {
        if (mc[i].model != cars[ci].model) continue;
        car = ci;
        which = i;
        cars[ci].paint = mc[i].paint;
        cars[ci].ai = AI_NONE;     // borrowed, not stolen: getting in is no crime
        load();
        if (!(mc[i].model == CAR_DELOREAN && mc[i].spot_lat && !tp_done)) {   // the Twin Pines cutscene says it instead
            hud_msg(mc[i].arrived[0], 7);
            hud_msg(mc[i].arrived[1], 7);
        }
        if (mc[i].model == CAR_DELOREAN && mc[i].spot_lat) {
            // Doc's van right behind, back doors open and the ramp down to the time machine's tail
            Vector3 f = Vector3RotateByQuaternion((Vector3){ 0, 0, 1 }, cars[ci].rot);
            Vector3 p = Vector3Subtract(cars[ci].pos, Vector3Scale(f, 9.0f));
            int v = car_park(CAR_DOCVAN, (Vector3){ p.x, 0, p.z }, atan2f(-f.x, -f.z));
            if (v >= 0) {
                cars[v].paint = (Color){ 236, 236, 232, 255 };
                cars[v].ai = AI_NONE;
            }
            load();
            if (!tp_done && v >= 0) tp_start(ci, v);
        }
    }
}

static bool driving_it(void)
{
    return car >= 0 && cars[car].used && cars[car].driver == PLAYER && peds[PLAYER].car == car;
}

// ---- the time machine

static Vector3 rear_wheel(const Car *c, int side)
{
    Vector3 w = car_models[c->model].wheel_pos[2 + side];
    Vector3 o = Vector3RotateByQuaternion((Vector3){ w.x, 0, w.z }, c->rot);
    return (Vector3){ c->pos.x + o.x, 0.10f, c->pos.z + o.z };    // above the road surface: glows have no depth bias
}

void movie_time_jump(void)
{
    if (car < 0 || !cars[car].used || cars[car].model != CAR_DELOREAN) return;
    Car *c = &cars[car];
    nfire = ntrail;
    for (int s = 0; s < 2; s++) memcpy(fire[s], trail[s], sizeof trail[s]);
    fire_t = 6.0f;
    flash_t = 0.6f;
    fx_light(c->pos, (Vector3){ 9, 10, 16 }, 45, 0.6f);
    fx_shake(1.0f);
    fx_burst(FX_SPARK, c->pos, (Vector3){ 0, 1, 0 }, 70);
    // the circuits were set for another hour: the middle of the night if it was day, dawn if it was night
    float h = day_hours;
    env_set_hour(h >= 6 && h < 19 ? 1.35f : 6.0f);
    bool wanted = heat > 0;
    heat_clear();
    hud_msg("88 MPH! Time circuits engaged.", 4);
    hud_msg(wanted ? "The cops lost you. Somewhere in time." : "Where we're going, we don't need roads.", 5);
    armed = false;
    printf("timejump: %.2f -> %.2f h, trail %d\n", h, day_hours, nfire);
    fflush(stdout);
    tp_outro();
}

static void time_machine(float dt)
{
    Car *c = &cars[car];
    float mph = fabsf(car_speed(c)) * MPH;
    bool mine = driving_it();
    charging = mine && mph >= 70;
    // the gullwings lift when Cash walks up or climbs in or out, and shut while he drives
    const Ped *p = &peds[PLAYER];
    bool boarding = (p->state == PS_ENTERING || p->state == PS_EXITING) && Vector3Distance(p->pos, c->pos) < 6;
    bool near = p->state != PS_IN_CAR && p->state != PS_DEAD && Vector3Distance(p->pos, c->pos) < 5.5f;
    float forced;
    if (tp_doors(&forced)) door_t = forced;
    else door_t += Clamp((boarding || near ? 1.0f : 0.0f) - door_t, -1.4f * dt, 0.9f * dt);
    if (mine) {
        if (Vector3DistanceSqr(c->pos, last_mark) > 2.25f) {   // a point on each rear wheel's track every 1.5 m
            last_mark = c->pos;
            memmove(&trail[0][1], &trail[0][0], (TRAIL - 1) * sizeof(Vector3));
            memmove(&trail[1][1], &trail[1][0], (TRAIL - 1) * sizeof(Vector3));
            trail[0][0] = rear_wheel(c, 0);
            trail[1][0] = rear_wheel(c, 1);
            if (ntrail < TRAIL) ntrail++;
        }
        if (armed && mph >= 88) movie_time_jump();
        if (mph < 60) armed = true;
    }
    if (fire_t > 0) {
        fire_t -= dt;
        float k = Clamp(fire_t / 2.0f, 0, 1);
        int n = nfire < 22 ? nfire : 22;      // two tracks, both faces: 84 of the 96 glow quads a frame
        for (int s = 0; s < 2; s++)
            for (int i = 0; i + 1 < n; i++) {
                Vector3 a = fire[s][i], b = fire[s][i + 1];
                Vector3 d = Vector3Subtract(b, a);
                Vector3 side = Vector3Scale(Vector3Normalize((Vector3){ -d.z, 0, d.x }), 0.16f);
                float fl = 0.75f + 0.25f * sinf(game_s * 23 + i * 1.7f + s);
                Vector4 col = { 1.0f * fl * k, 0.36f * fl * k, 0.05f * k, k };
                fx_glow_quad(Vector3Subtract(a, side), Vector3Add(a, side), Vector3Add(b, side), Vector3Subtract(b, side), col);
                fx_glow_quad(Vector3Subtract(b, side), Vector3Add(b, side), Vector3Add(a, side), Vector3Subtract(a, side), col);
            }
        if (n > 1 && roll(3) == 0) {
            int s = roll(2), i = roll(n);
            fx_burst(FX_FIRE, fire[s][i], (Vector3){ 0, 1, 0 }, 1);
        }
        if (fire_t > 4.5f && n > 0) fx_light(fire[0][n / 2], (Vector3){ 3, 1.3f, 0.3f }, 12, 0.1f);
    }
    if (flash_t > 0) flash_t -= dt;
}

void movie_tick(float dt)
{
    tp_tick(dt);
    if (car < 0) return;
    Car *c = &cars[car];
    if (!c->used || which < 0 || c->model != mc[which].model) { car = -1; charging = false; return; }
    if (c->model == CAR_DELOREAN) { time_machine(dt); return; }
    bool mine = driving_it();
    if (mine) {
        float v = car_speed(c);
        miles += v * dt / M_PER_MILE;
        if (miles < 0) miles = 0;
        if (v < -0.5f) backwards += -v * dt;
        if (backwards > 8 && !told_backwards) {
            told_backwards = true;
            hud_msg("Reverse, and the odometer runs backwards.", 5);
            hud_msg("Nobody has to know.", 5);
        }
        since_save += dt;
        if (since_save > 10) save();
    } else if (driven_by == PLAYER) {
        save();                // just got out
    }
    driven_by = mine ? PLAYER : -1;
}

bool movie_dash(char *out, int n)
{
    if (!driving_it()) return false;
    if (cars[car].model == CAR_DELOREAN) {
        int mph = (int)(fabsf(car_speed(&cars[car])) * MPH + 0.5f);
        snprintf(out, n, charging ? "FLUX CAPACITOR CHARGING" : mph < 1 ? "TIME CIRCUITS ON" : "TIME CIRCUITS ON  88 TO JUMP");
        (void)mph;
    } else {
        snprintf(out, n, "ODO %08.1f MI", miles);
    }
    return true;
}

float movie_door(const Car *c)
{
    if (car < 0 || c != &cars[car]) return 0;
    float t = Clamp(door_t, 0, 1);
    return t * t * (3 - 2 * t);
}

int movie_car_flags(const Car *c)
{
    return (car >= 0 && c == &cars[car] && c->model == CAR_DELOREAN && (charging || flash_t > 0)) ? 8 : 0;
}

// ---------------------------------------------------------------- Twin Pines Mall: cutscenes and the side mission

enum { TP_OFF, TP_INTRO, TP_BOARD, TP_CHASE, TP_OUTRO, TP_RETRY };
#define SLOT_TP 12

typedef struct { float t0, t1; Vector3 p0, p1, a0, a1; float fov; } Shot;
typedef struct { float t; const char *text; } Line;

static struct {
    int state;
    float t, len;
    Vector3 S, f, r, van_c;                  // the start spot, east along the lot, its right; Doc's van
    int van, doc, thug, thug_driver;
    Vector3 dog;
    float dog_yaw, shoot_cd, smoke_cd, fire_s;
    Shot shots[8];
    int nshots;
    const Line *lines;
    int nlines;
    Vector3 jump_at, jump_f;
    float jump_yaw;
    const char *title, *sub;
    float title0, title1;
} tp = { .doc = -1, .thug = -1, .thug_driver = -1, .van = -1 };

static const Line intro_lines[] = {
    { 11.0f, "DOC:  Cash! You made it. Behold, the time machine." },
    { 13.2f, "DOC:  If my calculations are correct, when this baby hits eighty-eight miles per hour..." },
    { 15.9f, "DOC:  ...you're gonna see some serious shit." },
    { 18.2f, "DOC:  They found me! Cash, get in the car!" },
    { 20.6f, "DOC:  Get her up to 88. Go!" },
};
static const Line outro_lines[] = {
    { 1.0f, "Two trails of fire, and nothing at the end of them." },
};

static Vector3 at(Vector3 o, float fwd, float right, float up)
{
    return (Vector3){ o.x + tp.f.x * fwd + tp.r.x * right, o.y + up, o.z + tp.f.z * fwd + tp.r.z * right };
}

static void shot(float t0, float t1, Vector3 p0, Vector3 p1, Vector3 a0, Vector3 a1, float fov)
{
    if (tp.nshots < 8) tp.shots[tp.nshots++] = (Shot){ t0, t1, p0, p1, a0, a1, fov };
}

static float ease(float k) { k = Clamp(k, 0, 1); return k * k * (3 - 2 * k); }

static void dress_doc(int d)
{
    Ped *p = &peds[d];
    p->body = 0;
    p->hair = HAIR_LONG;
    p->pal[R_SKIN] = (Color){ 196, 150, 118, 255 };
    p->pal[R_SHIRT] = (Color){ 214, 208, 182, 255 };    // the radiation suit, a little yellowed
    p->pal[R_PANTS] = (Color){ 200, 194, 170, 255 };
    p->pal[R_SHOES] = (Color){ 26, 26, 28, 255 };
    p->pal[R_HAIR] = (Color){ 236, 236, 232, 255 };
    p->weapon = W_FIST;
}

static void hold_doc(Vector3 face)
{
    if (tp.doc < 0 || !peds[tp.doc].used) return;
    Ped *p = &peds[tp.doc];
    Vector3 want = at(tp.S, -0.6f, 2.7f, 0);
    p->pos = (Vector3){ want.x, p->pos.y, want.z };
    p->vel = (Vector3){ 0 };
    p->state = PS_IDLE;
    p->yaw = atan2f(face.x - p->pos.x, face.z - p->pos.z);
}

// the DeLorean's path out of the van: from deep in the box, backwards down the ramp, to the spot (facing the van)
static void place_car(float k)
{
    float s = 7.8f * ease(k);                                  // metres travelled, east
    float y = 0.82f * Clamp(1 - (s - 2.0f) / 3.6f, 0, 1);       // the box floor, then the ramp
    Vector3 g = { tp.van_c.x + tp.f.x * (1.2f + s), y, tp.van_c.z + tp.f.z * (1.2f + s) };
    car_place(car, g, atan2f(-tp.f.x, -tp.f.z));
    for (int w = 0; w < 4; w++) cars[car].wheel_spin[w] = s / 0.31f;
}

static void spawn_thugs(Vector3 p, float yaw)
{
    tp.thug = car_spawn(CAR_MINIVAN, p, yaw, AI_NONE);
    printf("twinpines: thugs %d at %.1f %.1f\n", tp.thug, p.x, p.z);
    if (tp.thug < 0) return;
    cars[tp.thug].paint = (Color){ 212, 196, 150, 255 };       // a sun-faded tan van
    car_pursuer(tp.thug, true);
    cars[tp.thug].lights = true;
    tp.thug_driver = ped_spawn(PED_CIV, p, yaw);
    if (tp.thug_driver < 0) return;
    Ped *d = &peds[tp.thug_driver];
    d->car = tp.thug;
    d->seat = 0;
    d->state = PS_IN_CAR;
    d->pal[R_SHIRT] = (Color){ 40, 40, 44, 255 };
    d->pal[R_PANTS] = (Color){ 30, 30, 34, 255 };
    cars[tp.thug].driver = tp.thug_driver;
}

static void tp_cleanup(bool keep_doc)
{
    if (tp.thug >= 0 && cars[tp.thug].used) car_remove(tp.thug);
    tp.thug = tp.thug_driver = -1;
    if (!keep_doc && tp.doc >= 0 && peds[tp.doc].used) ped_remove(tp.doc);
    marker_set(SLOT_TP, (Vector3){ 0 }, -1);
    hud_objective("");
}

static void tp_start(int ci, int van)
{
    tp.state = TP_INTRO;
    tp.t = 0;
    tp.len = 21.8f;
    tp.van = van;
    tp.f = Vector3RotateByQuaternion((Vector3){ 0, 0, 1 }, cars[ci].rot);
    tp.f.y = 0;
    tp.f = Vector3Normalize(tp.f);
    tp.r = (Vector3){ -tp.f.z, 0, tp.f.x };
    tp.S = (Vector3){ cars[ci].pos.x, 0, cars[ci].pos.z };
    tp.van_c = at(tp.S, -9.0f, 0, 0);
    env_set_hour(1.333f);
    car_script(ci, true);
    cars[ci].lights = true;
    place_car(0);
    tp.doc = ped_spawn(PED_CIV, at(tp.S, -0.6f, 2.7f, 0), 0);
    if (tp.doc >= 0) dress_doc(tp.doc);
    tp.dog = at(tp.S, 0.6f, 3.6f, 0);
    tp.dog_yaw = atan2f(-tp.r.x, -tp.r.z);
    // Cash stands across from Doc, listening
    peds[PLAYER].pos = at(tp.S, 1.1f, 4.5f, 0);
    tp.nshots = 0;
    Vector3 van_rear = at(tp.van_c, 3.4f, 0, 1.0f);
    shot(0.0f, 4.6f, at(tp.S, 16, -30, 11), at(tp.S, 6, -26, 8), at(tp.van_c, 0, 0, 1), at(tp.van_c, 2, 0, 1), 46);
    shot(4.6f, 10.4f, at(tp.S, 3.5f, -6.5f, 0.9f), at(tp.S, 1.0f, -7.0f, 1.1f), van_rear, at(tp.S, -1, 0, 0.7f), 50);
    shot(10.4f, 17.6f, at(tp.S, -6.5f, 6.0f, 1.7f), at(tp.S, -4.5f, 5.0f, 1.6f), at(tp.S, 0, 1.6f, 0.9f), at(tp.S, 0, 1.8f, 1.0f), 48);
    shot(17.6f, 20.2f, at(tp.S, -1.0f, -7.5f, 1.8f), at(tp.S, -1.5f, -7.5f, 1.8f), at(tp.S, -60, -14, 1), at(tp.S, -40, -12, 1), 40);
    shot(20.2f, 21.8f, at(tp.S, 4.5f, 4.0f, 1.5f), at(tp.S, 4.0f, 3.6f, 1.5f), at(tp.S, 0, 1.5f, 1.2f), at(tp.S, 0, 1.5f, 1.2f), 52);
    tp.lines = intro_lines;
    tp.nlines = (int)(sizeof intro_lines / sizeof *intro_lines);
    tp.title = "TWIN PINES MALL";
    tp.sub = "1:20 A.M.";
    tp.title0 = 0.6f; tp.title1 = 4.2f;
    printf("twinpines: intro\n");
    fflush(stdout);
}

static void intro_done(void)
{
    car_place(car, tp.S, atan2f(tp.f.x, tp.f.z));    // Doc turned her round: 280 m of open lot ahead
    car_script(car, false);
    cars[car].ai = AI_NONE;
    tp.state = TP_BOARD;
    peds[PLAYER].pos = at(tp.S, -0.5f, -2.8f, 0);
    peds[PLAYER].yaw = atan2f(tp.r.x, tp.r.z);
    if (tp.thug < 0) spawn_thugs(at(tp.S, -70, -10, 0), atan2f(tp.f.x, tp.f.z));
    if (tp.doc >= 0 && peds[tp.doc].used) peds[tp.doc].state = PS_FLEE;
    hud_objective("Get in the time machine");
    marker_set(SLOT_TP, tp.S, MK_TARGET);
    tp.shoot_cd = 3.0f;
    printf("twinpines: board\n");
    fflush(stdout);
}

void movie_cutscene_skip(void)
{
    if (tp.state == TP_INTRO) {
        if (tp.thug < 0) spawn_thugs(at(tp.S, -70, -10, 0), atan2f(tp.f.x, tp.f.z));
        intro_done();
    } else if (tp.state == TP_OUTRO) tp.t = tp.len;
}

bool movie_cutscene(void) { return tp.state == TP_INTRO || tp.state == TP_OUTRO; }

static void tp_outro(void)
{
    if (tp.state != TP_CHASE || car < 0) return;
    Car *c = &cars[car];
    tp.jump_f = Vector3RotateByQuaternion((Vector3){ 0, 0, 1 }, c->rot);
    tp.jump_f.y = 0;
    tp.jump_f = Vector3Normalize(tp.jump_f);
    tp.jump_at = (Vector3){ c->pos.x, 0, c->pos.z };
    tp.jump_yaw = atan2f(tp.jump_f.x, tp.jump_f.z);
    car_script(car, true);
    car_place(car, (Vector3){ tp.jump_at.x, -60, tp.jump_at.z }, tp.jump_yaw);   // gone
    tp.state = TP_OUTRO;
    tp.t = 0;
    tp.len = 6.5f;
    tp.nshots = 0;
    Vector3 side = { -tp.jump_f.z, 0, tp.jump_f.x };
    Vector3 behind = Vector3Subtract(tp.jump_at, Vector3Scale(tp.jump_f, 16));
    Vector3 eye0 = Vector3Add(Vector3Add(behind, Vector3Scale(side, 4)), (Vector3){ 0, 3.0f, 0 });
    Vector3 eye1 = Vector3Add(Vector3Add(behind, Vector3Scale(side, 2)), (Vector3){ 0, 2.2f, 0 });
    Vector3 look = Vector3Add(tp.jump_at, Vector3Scale(tp.jump_f, 14));
    shot(0, 6.5f, eye0, eye1, look, Vector3Add(look, (Vector3){ 0, -0.5f, 0 }), 50);
    tp.lines = outro_lines;
    tp.nlines = 1;
    tp.title = "6:00 A.M.";
    tp.sub = "";
    tp.title0 = 3.6f; tp.title1 = 6.5f;
    marker_set(SLOT_TP, (Vector3){ 0 }, -1);
    hud_objective("");
    printf("twinpines: outro\n");
    fflush(stdout);
}

static void outro_done(void)
{
    Vector3 back = Vector3Add(tp.jump_at, Vector3Scale(tp.jump_f, 30));
    car_place(car, back, tp.jump_yaw);
    car_script(car, false);
    cars[car].vel = Vector3Scale(tp.jump_f, 12);
    tp_cleanup(false);
    tp.state = TP_OFF;
    tp_done = true;
    save();
    cash += 1210;
    hud_big("MISSION PASSED", 4);
    hud_msg("+$1,210. That's 1.21 gigawatts.", 5);
    printf("twinpines: passed\n");
    fflush(stdout);
}

static void tp_fail(const char *why)
{
    hud_big("MISSION FAILED", 3.5f);
    hud_msg(why, 5);
    bool alive = peds[PLAYER].state != PS_DEAD && car >= 0 && cars[car].used;
    hud_msg(alive ? "Again from the top in a moment..." : "Come back to Twin Pines to try again.", 5);
    tp_cleanup(true);
    tp.state = alive ? TP_RETRY : TP_OFF;
    tp.t = 0;
    printf("twinpines: failed (%s)\n", why);
    fflush(stdout);
}

static void thugs_chase(float dt)
{
    static float dbg;
    if (getenv("OOP_TP_DEBUG") && (dbg += dt) > 1) {
        dbg = 0;
        if (tp.thug >= 0) printf("thugs: used %d at %.1f %.1f ai %d driver %d speed %.1f health %.0f\n", cars[tp.thug].used,
                                 cars[tp.thug].pos.x, cars[tp.thug].pos.z, cars[tp.thug].ai, cars[tp.thug].driver,
                                 car_speed(&cars[tp.thug]), cars[tp.thug].health);
        else printf("thugs: none\n");
    }
    if (tp.thug < 0 || !cars[tp.thug].used) return;
    Car *v = &cars[tp.thug];
    // civilians bail out after a knock; these two don't: back behind the wheel unless dead
    if (tp.thug_driver >= 0 && peds[tp.thug_driver].used && peds[tp.thug_driver].state != PS_DEAD &&
        peds[tp.thug_driver].state != PS_RAGDOLL && v->driver != tp.thug_driver) {
        Ped *d = &peds[tp.thug_driver];
        d->car = tp.thug;
        d->seat = 0;
        d->state = PS_IN_CAR;
        v->driver = tp.thug_driver;
    }
    if (v->driver < 0) return;
    Ped *pl = &peds[PLAYER];
    Vector3 prey = pl->car >= 0 && cars[pl->car].used ? cars[pl->car].pos : pl->pos;
    bool on_foot = !(pl->car >= 0 && cars[pl->car].used);
    car_drive_to(tp.thug, prey, tp.state == TP_INTRO ? 13 : 30, true);
    if (on_foot && Vector3Distance(v->pos, prey) < 22) { v->throttle = 0; v->brake = 1; }   // pull up and shoot
    // the passenger leans out with a submachine gun
    tp.shoot_cd -= dt;
    float d = Vector3Distance(v->pos, prey);
    if (tp.state == TP_INTRO || tp.shoot_cd > 0 || d > 32 || pl->state == PS_DEAD) return;
    tp.shoot_cd = 0.12f + (roll(6) == 0 ? 1.4f : 0);
    Vector3 side = Vector3RotateByQuaternion((Vector3){ -1, 0, 0.6f }, v->rot);
    Vector3 from = Vector3Add(v->pos, Vector3Add(side, (Vector3){ 0, 0.9f, 0 }));
    Vector3 miss = { (roll(100) - 50) * 0.03f, (roll(100) - 50) * 0.01f, (roll(100) - 50) * 0.03f };
    Vector3 to = Vector3Add(prey, Vector3Add(miss, (Vector3){ 0, 0.8f, 0 }));
    fx_tracer(from, to);
    fx_burst(FX_MUZZLE, from, Vector3Normalize(Vector3Subtract(to, from)), 1);
    sfx(S_SMG, from, 0.9f, 1.0f);
    if (roll(4)) return;                           // most of a burst misses
    // bodywork only: never below the point where the engine loses power, so 88 stays reachable
    if (pl->car >= 0 && cars[pl->car].used) cars[pl->car].health = fmaxf(cars[pl->car].health - 6, fminf(cars[pl->car].health, 450));
    else ped_damage(PLAYER, 4, Vector3Scale(Vector3Normalize(Vector3Subtract(to, from)), 2), tp.thug_driver, W_SMG);
}

static void tp_tick(float dt)
{
    if (tp.state == TP_OFF) return;
    if (car < 0 || !cars[car].used) { tp_fail("The time machine is gone."); return; }
    if (tp.state == TP_INTRO) {
        tp.t += dt;
        if (tp.t >= 4.8f && tp.t <= 10.2f) place_car((tp.t - 4.8f) / 5.2f);
        else if (tp.t > 10.2f) place_car(1);
        tp.smoke_cd -= dt;
        if (tp.t > 4.0f && tp.t < 12.0f && tp.smoke_cd <= 0) {        // exhaust fog rolling out of the box
            tp.smoke_cd = 0.12f;
            fx_burst(FX_SMOKE, at(tp.van_c, 3.6f, (roll(100) - 50) * 0.02f, 0.4f + roll(10) * 0.1f), tp.f, 2);
        }
        Vector3 face = tp.t < 10.4f ? cars[car].pos : tp.t < 17.6f ? peds[PLAYER].pos : at(tp.S, -60, -12, 0);
        hold_doc(face);
        Ped *me = &peds[PLAYER];
        me->pos = (Vector3){ at(tp.S, 1.1f, 4.5f, 0).x, me->pos.y, at(tp.S, 1.1f, 4.5f, 0).z };
        me->vel = (Vector3){ 0 };
        Vector3 look = tp.t < 10.4f ? cars[car].pos : tp.t < 17.6f && tp.doc >= 0 ? peds[tp.doc].pos : at(tp.S, -60, -12, 0);
        me->yaw = atan2f(look.x - me->pos.x, look.z - me->pos.z);
        if (tp.doc >= 0 && peds[tp.doc].used && (int)(tp.t * 10) % 22 == 0 && tp.t > 11 && tp.t < 21)
            ped_play(tp.doc, A_TALK);
        if (tp.t >= 16.6f && tp.thug < 0) spawn_thugs(at(tp.S, -95, -12, 0), atan2f(tp.f.x, tp.f.z));
        thugs_chase(dt);
        if (tp.t >= tp.len) intro_done();
        return;
    }
    if (tp.state == TP_OUTRO) {
        tp.t += dt;
        if (tp.thug >= 0 && cars[tp.thug].used) { cars[tp.thug].throttle = 0; cars[tp.thug].brake = 1; }
        if (tp.t >= tp.len) outro_done();
        return;
    }
    if (tp.state == TP_RETRY) {         // put everything back where the chase began
        tp.t += dt;
        if (tp.t < 4.0f) return;
        Ped *me = &peds[PLAYER];
        if (me->state == PS_DEAD) { tp.state = TP_OFF; return; }
        if (me->car == car) { me->pos = at(tp.S, -0.5f, -2.8f, 0); me->car = -1; me->state = PS_IDLE; cars[car].driver = -1; }
        car_place(car, tp.S, atan2f(tp.f.x, tp.f.z));
        cars[car].health = 1000;
        me->pos = at(tp.S, -0.5f, -2.8f, 0);
        me->vel = (Vector3){ 0 };
        armed = true;
        spawn_thugs(at(tp.S, -70, -10, 0), atan2f(tp.f.x, tp.f.z));
        tp.state = TP_BOARD;
        tp.shoot_cd = 3.0f;
        hud_objective("Get in the time machine");
        marker_set(SLOT_TP, tp.S, MK_TARGET);
        printf("twinpines: retry\n");
        fflush(stdout);
        return;
    }
    // board, then the chase. The time machine is the star: it can be dented, never wrecked
    if (cars[car].health < 450) cars[car].health = 450;
    if (peds[PLAYER].state == PS_DEAD) { tp_fail("Cash didn't make it."); return; }
    if (tp.state == TP_BOARD && driving_it()) {
        tp.state = TP_CHASE;
        hud_objective("Lose them: hit 88 mph");
        marker_set(SLOT_TP, (Vector3){ 0 }, -1);
    }
    if (tp.state == TP_CHASE && !driving_it() && Vector3Distance(peds[PLAYER].pos, cars[car].pos) > 60) {
        tp_fail("You left the time machine behind.");
        return;
    }
    thugs_chase(dt);
}

static bool tp_doors(float *open)
{
    if (tp.state != TP_INTRO) return false;
    *open = ease((tp.t - 11.0f) / 2.0f);
    return true;
}

bool movie_camera(Vector3 *pos, Vector3 *target, float *fovy)
{
    if (!movie_cutscene()) return false;
    for (int i = 0; i < tp.nshots; i++) {
        const Shot *s = &tp.shots[i];
        if (tp.t < s->t0 || (tp.t >= s->t1 && i + 1 < tp.nshots)) continue;
        float k = ease((tp.t - s->t0) / fmaxf(s->t1 - s->t0, 0.01f));
        *pos = Vector3Lerp(s->p0, s->p1, k);
        *target = Vector3Lerp(s->a0, s->a1, k);
        *fovy = s->fov;
        return true;
    }
    return false;
}

void movie_draw(int pass)
{
    (void)pass;
    if (tp.state == TP_OFF && !tp_done) return;
    if (tp.state == TP_INTRO || tp.state == TP_BOARD || tp.state == TP_CHASE)   // Einstein, by the car
        home_dog_draw(tp.dog, tp.dog_yaw, (Color){ 168, 166, 160, 255 }, 1.0f, 0.5f);
}

void movie_draw2d(int w, int h)
{
    if (!movie_cutscene()) return;
    float bars = ease(fminf(tp.t / 0.8f, (tp.len - tp.t) / 0.6f + (tp.state == TP_INTRO ? 1 : 0)));
    const char *title = tp.t >= tp.title0 && tp.t <= tp.title1 ? tp.title : "";
    const char *sub = tp.t >= tp.title0 + 0.5f && tp.t <= tp.title1 ? tp.sub : "";
    const char *line = "";
    for (int i = 0; i < tp.nlines; i++) if (tp.t >= tp.lines[i].t) line = tp.lines[i].text;
    hud_cinema(w, h, bars, title, sub, line);
}
