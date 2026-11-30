// The '61 spyder. Cash watches a certain 1986 movie about a day off on the home TV, and after a couple of minutes
// of it he can't stop thinking about the red convertible. From then on every trip to Chicago starts next to one,
// keys in it. Its odometer is the only thing anyone will check, and like in the movie it runs backwards in reverse.
// The unlock and the mileage live in <data dir>/outonparole/unlocks.txt, one "key value" pair per line.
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

#define WATCH_TO_UNLOCK 120.0f   // seconds of the movie Cash has to sit through
#define START_MILES 9746.2       // what the odometer read when the car was "borrowed"
#define M_PER_MILE 1609.344

static int state = -1;           // -1 not read yet, 0 locked, 1 unlocked
static float watched;
static double miles = START_MILES;
static int car = -1, driven_by = -1;
static float since_save, backwards;
static bool told_backwards;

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
    if (state >= 0) return;
    state = 0;
    char p[420], line[128];
    data_path(p, sizeof p, false);
    FILE *f = fopen(p, "r");
    if (!f) return;
    while (fgets(line, sizeof line, f)) {
        double v;
        line[strcspn(line, "\r\n")] = 0;
        if (!strcmp(line, "spyder")) state = 1;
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
    if (state == 1) fprintf(f, "spyder\n");
    fprintf(f, "spyder_miles %.1f\n", miles);
    fclose(f);
    since_save = 0;
}

bool spyder_unlocked(void)
{
    load();
    return state == 1;
}

void spyder_unlock(void)
{
    if (spyder_unlocked()) return;
    state = 1;
    save();
    hud_msg("Cash can't stop thinking about that red Spyder.", 7);
    hud_msg("Pick Chicago in the city menu. It'll be waiting.", 7);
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

void spyder_watch(float dt, const char *title, bool watching)
{
    if (!watching || !title || !contains_nocase(title, "ferris bueller") || spyder_unlocked()) return;
    watched += dt;
    if (watched >= WATCH_TO_UNLOCK) spyder_unlock();
}

bool spyder_here(void)
{
    return world_in_chicago() && spyder_unlocked();
}

void spyder_parked(int ci)
{
    if (ci < 0 || ci >= MAX_CARS || !cars[ci].used) return;
    car = ci;
    cars[ci].paint = (Color){ 206, 14, 12, 255 };
    cars[ci].ai = AI_NONE;     // borrowed, not stolen: getting in is no crime
    hud_msg("Chicago. The red '61 Spyder is here, keys in it.", 7);
    hud_msg("Easy on the miles: the odometer is watching.", 7);
}

void spyder_tick(float dt)
{
    if (car < 0) return;
    Car *c = &cars[car];
    if (!c->used || c->model != CAR_SPYDER) { car = -1; return; }
    bool mine = c->driver == PLAYER && peds[PLAYER].car == car;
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

bool spyder_odometer(char *out, int n)
{
    if (car < 0 || !cars[car].used || peds[PLAYER].car != car) return false;
    snprintf(out, n, "ODO %08.1f MI", miles);
    return true;
}
