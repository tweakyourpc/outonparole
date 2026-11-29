#include <math.h>
#include <stdio.h>
#include "buzz.h"
#include "combat.h"
#include "cops.h"

/* How sober Cash is. Drinks and smoke raise two meters that wear off with time; the level they
   add up to picks the view: buzzed on anything is pixel, drunk or high is ASCII, and only
   super stoned reaches cyber. The meters fall steadily, so the view steps back down one level
   at a time, flickering between the two views as it changes. */

typedef struct { const char *name; float alcohol, weed; int price; } Dose;
static const Dose doses[DOSE_COUNT] = {
    [DOSE_BEER] = { "Beer", 1.0f, 0, 8 },
    [DOSE_WHISKEY] = { "Whiskey", 1.6f, 0, 25 },
    [DOSE_JOINT] = { "Joint", 0, 1.5f, 15 },
    [DOSE_EDIBLE] = { "Edible", 0, 3.0f, 30 },
};

#define ALC_PER_S (1.0f / 60)     // one drink wears off a minute
#define WEED_PER_S (1.0f / 50)
#define ALC_MAX 6.0f
#define WEED_MAX 9.0f
#define FLICKER_S 1.4f

static float alc, weed;
static int shown = BUZZ_SOBER, from_level = BUZZ_SOBER;
static float flicker = 0;
int view_pref = -1;
bool buzz_parole = true;
bool counter_open;

static int level_of(float a, float w)
{
    int la = a >= 2.5f ? BUZZ_DRUNK : a >= 0.25f ? BUZZ_BUZZED : BUZZ_SOBER;
    int lw = w >= 5.0f ? BUZZ_STONED : w >= 2.5f ? BUZZ_DRUNK : w >= 0.25f ? BUZZ_BUZZED : BUZZ_SOBER;
    float t = a + w;
    int lt = t >= 2.5f ? BUZZ_DRUNK : t >= 0.25f ? BUZZ_BUZZED : BUZZ_SOBER;
    int l = la > lw ? la : lw;
    return l > lt ? l : lt;
}

int buzz_level(void) { return level_of(alc, weed); }

const char *buzz_label(void)
{
    switch (buzz_level()) {
    case BUZZ_BUZZED: return "BUZZED";
    case BUZZ_DRUNK: return weed > alc ? "HIGH" : "DRUNK";
    case BUZZ_STONED: return "SUPER STONED";
    default: return "";
    }
}

float buzz_left(void)
{
    // seconds until the level drops: step both meters forward until it changes
    int l = buzz_level();
    if (l == BUZZ_SOBER) return 0;
    float a = alc, w = weed, s = 0;
    while (level_of(a, w) == l && s < 1200) {
        a = fmaxf(0, a - ALC_PER_S * 2);
        w = fmaxf(0, w - WEED_PER_S * 2);
        s += 2;
    }
    return s;
}

float buzz_amount(void) { return fminf(1, (alc + weed) / 6.0f); }

static const char *view_names[] = { "NORMAL", "PIXEL", "ASCII", "CYBER", "CINEMATIC" };

const char *view_label(void)
{
    static char s[24];
    if (view_pref >= 0) return view_names[view_pref % VIEW_COUNT];
    snprintf(s, sizeof s, "AUTO %s", view_names[shown % VIEW_COUNT]);
    return s;
}

void view_cycle(void)
{
    view_pref = view_pref >= VIEW_COUNT - 1 ? -1 : view_pref + 1;
    char m[64];
    if (view_pref < 0) snprintf(m, sizeof m, "View: auto. It follows how sober you are");
    else snprintf(m, sizeof m, "View: %s, always", view_names[view_pref]);
    hud_msg(m, 2.5f);
}

bool buzz_take(int dose)
{
    if (dose < 0 || dose >= DOSE_COUNT) return false;
    const Dose *d = &doses[dose];
    if ((d->alcohol > 0 && alc >= ALC_MAX) || (d->weed > 0 && weed >= WEED_MAX)) {
        hud_msg("You've had enough.", 2.5f);
        return false;
    }
    alc = fminf(ALC_MAX + 1, alc + d->alcohol);
    weed = fminf(WEED_MAX + 1, weed + d->weed);
    Ped *p = &peds[PLAYER];
    if (p->car < 0) ped_play(PLAYER, A_INTERACT);
    sfx(S_PICKUP, p->pos, 0.7f, d->weed > 0 ? 0.7f : 0.55f);
    return true;
}

void buzz_pass(float s)
{
    alc = fmaxf(0, alc - ALC_PER_S * s);
    weed = fmaxf(0, weed - WEED_PER_S * s);
}

void buzz_reset(void)
{
    alc = weed = 0;
    shown = from_level = BUZZ_SOBER;
    flicker = 0;
}

// ---- counters: where Cash gets it

enum { CT_CABINET, CT_STORE, CT_LIQUOR, CT_BAR, CT_DISPENSARY, CT_KINDS };
static const struct { const char *title; int stock[4], n; float markup; } counter_kinds[CT_KINDS] = {
    [CT_CABINET] = { "YOUR UNCLE'S CABINET", { DOSE_BEER, DOSE_WHISKEY, DOSE_JOINT, DOSE_EDIBLE }, 4, 0 },
    [CT_STORE] = { "GENERAL STORE", { DOSE_BEER, DOSE_WHISKEY }, 2, 1.0f },
    [CT_LIQUOR] = { "LUCKY LIQUOR", { DOSE_BEER, DOSE_WHISKEY }, 2, 1.0f },
    [CT_BAR] = { "THE SALTY DOG", { DOSE_BEER, DOSE_WHISKEY }, 2, 0.8f },
    [CT_DISPENSARY] = { "GREEN LEAF", { DOSE_JOINT, DOSE_EDIBLE }, 2, 1.0f },
};

typedef struct { Vector3 p; int kind; } Counter;
#define MAX_COUNTERS 96
static Counter counters[MAX_COUNTERS];
static int ncounters, here = -1, sel;
static uintptr_t built_for = 1;

static uintptr_t world_sig(void)
{
    return (uintptr_t)shops ^ ((uintptr_t)nshops << 8) ^ ((uintptr_t)nstore_doors << 20) ^ (office_ready ? 7u << 28 : 0);
}

static void add_counter(Vector3 p, int kind)
{
    if (ncounters < MAX_COUNTERS) counters[ncounters++] = (Counter){ p, kind };
}

static void counters_build(void)
{
    ncounters = 0;
    if (office_ready) add_counter(home_cabinet, CT_CABINET);
    for (int i = 0; i < nstore_doors; i++) add_counter(store_doors[i], CT_STORE);
    for (int i = 0; i < nshops; i++) {
        int k = shops[i].kind == SHOP_LIQUOR ? CT_LIQUOR : shops[i].kind == SHOP_BAR ? CT_BAR :
                shops[i].kind == SHOP_DISPENSARY ? CT_DISPENSARY : -1;
        if (k >= 0) add_counter(shops[i].door, k);
    }
    built_for = world_sig();
#ifdef COPS_TEST
    for (int i = 0; i < ncounters; i++)
        printf("counter %s at %.1f %.1f\n", counter_kinds[counters[i].kind].title, counters[i].p.x, counters[i].p.z);
#endif
}

static int price_of(int kind, int dose)
{
    return (int)roundf(doses[dose].price * counter_kinds[kind].markup);
}

int buzz_menu(int *s, const char **title, const char **name, int *price, int max)
{
    if (!counter_open || here < 0) return 0;
    int k = counters[here].kind;
    *s = sel;
    *title = counter_kinds[k].title;
    int n = counter_kinds[k].n < max ? counter_kinds[k].n : max;
    for (int i = 0; i < n; i++) {
        int d = counter_kinds[k].stock[i];
        name[i] = doses[d].name;
        price[i] = price_of(k, d);
    }
    return n;
}

static void counter_tick(const Input *in)
{
    Ped *p = &peds[PLAYER];
    if (built_for != world_sig()) counters_build();
    int at = -1;
    if (mode == MODE_PLAY && p->car < 0 && !laptop_seated())
        for (int i = 0; i < ncounters && at < 0; i++)
            if (hypotf(p->pos.x - counters[i].p.x, p->pos.z - counters[i].p.z) < (counters[i].kind == CT_CABINET ? 1.3f : 3.5f) &&
                fabsf(p->pos.y - counters[i].p.y) < 2.0f)
                at = i;
    if (at != here) {
        sel = 0;
        if (at >= 0) {
            static const char *hello[CT_KINDS] = { "Your uncle's cabinet. He won't miss it.", "General store. Beer's in the cooler.",
                                                   "Lucky Liquor.", "The Salty Dog. What'll it be?", "Green Leaf. ID's not a problem." };
            hud_msg(hello[counters[at].kind], 3);
        }
    }
    here = at;
    counter_open = here >= 0;
    if (!counter_open) return;
    int k = counters[here].kind, n = counter_kinds[k].n;
    if (in->hit & BTN_NEXT) sel = (sel + 1) % n;
    if (in->hit & BTN_PREV) sel = (sel + n - 1) % n;
    if (!(in->hit & BTN_ENTER)) return;
    int d = counter_kinds[k].stock[sel], cost = price_of(k, d);
    char m[64];
    if (cash < cost) {
        snprintf(m, sizeof m, "$%d. You have $%d.", cost, cash);
        hud_msg(m, 2.5f);
        sfx(S_EMPTY, p->pos, 0.6f, 1);
        return;
    }
    if (!buzz_take(d)) return;
    cash -= cost;
    if (cost) sfx(S_CASH, p->pos, 0.5f, 0.9f);
}

// ---- the law: drunk driving and random parole checks

static float dui_cd, check_at = -1, check_ring = -1;

static uint32_t mix(uint32_t x)
{
    x ^= x >> 16; x *= 0x7feb352d; x ^= x >> 15; x *= 0x846ca68b; x ^= x >> 16;
    return x;
}

static void law_tick(float dt)
{
    Ped *p = &peds[PLAYER];
    int l = buzz_level();
    // a cop who sees him weaving at the wheel drunk or high calls it in
    if ((dui_cd -= dt) <= 0 && l >= BUZZ_DRUNK && p->car >= 0 && cars[p->car].used && cars[p->car].driver == PLAYER &&
        fabsf(car_speed(&cars[p->car])) > 4) {
        CopView cv[40];
        int n = cops_view(cv, 40);
        for (int i = 0; i < n; i++)
            if (hypotf(cv[i].pos.x - p->pos.x, cv[i].pos.z - p->pos.z) < 35) {
                crime(CR_DUI, p->pos, -1);
                dui_cd = 20;
                break;
            }
    }
    // random parole checks: a call, a few seconds, then the result. The ankle monitor tells them where he is.
    if (!buzz_parole || mode != MODE_PLAY) return;
    if (check_at < 0) check_at = game_s + 300 + (float)(mix((uint32_t)ticks + 77) % 300);
    if (check_ring < 0 && game_s >= check_at) {
        check_ring = game_s + 4;
        hud_msg("Your parole officer is calling. Random check.", 4);
        sfx(S_UI, p->pos, 0.8f, 1.3f);
    }
    if (check_ring >= 0 && game_s >= check_ring) {
        check_ring = -1;
        check_at = game_s + 360 + (float)(mix((uint32_t)ticks * 2654435761u) % 360);
        if (l > BUZZ_SOBER) {
            hud_msg("You failed the check. That's a violation.", 4);
            crime(CR_PAROLE, p->pos, -1);
        } else hud_msg("Clean. Stay out of trouble.", 3);
    }
}

// ---- the view, and what it does to his hands and feet

void buzz_tick(const Input *in, float dt)
{
    alc = fmaxf(0, alc - ALC_PER_S * dt);
    weed = fmaxf(0, weed - WEED_PER_S * dt);
    int l = buzz_level();
    if (l != shown) {
        if (l < shown && shown > BUZZ_SOBER) hud_msg(l == BUZZ_SOBER ? "Sober again." : "It's wearing off.", 2.5f);
        from_level = shown;
        shown = l;
        flicker = FLICKER_S;
#ifdef COPS_TEST
        printf("buzz: %s at %.2f s (alcohol %.2f, weed %.2f)\n", l ? buzz_label() : "SOBER", game_s, alc, weed);
#endif
    }
    int view = shown;
    if (flicker > 0) {
        flicker -= dt;
        // flashes of the new view get longer until it stays
        float k = 1 - flicker / FLICKER_S;
        if (sinf(game_s * 23.0f) < 1.6f * k - 0.6f) view = shown;
        else view = from_level;
    }
    render_view = view_pref >= 0 ? view_pref : view;
    counter_tick(in);
    law_tick(dt);
}

static float lag_mx, sway_t;

void buzz_input(Input *in, float dt)
{
    int l = buzz_level();
    sway_t += dt;
    if (l == BUZZ_SOBER || peds[PLAYER].car >= 0 || laptop_seated()) { lag_mx = in->mx; return; }
    float tau = l == BUZZ_BUZZED ? 0.06f : l == BUZZ_DRUNK ? 0.18f : 0.3f;
    lag_mx += (in->mx - lag_mx) * (1 - expf(-dt / tau));
    float moving = fminf(1, hypotf(in->mx, in->my));
    float weave = l == BUZZ_DRUNK ? 0.35f : l == BUZZ_STONED ? 0.12f : 0.06f;
    in->mx = Clamp(lag_mx + moving * weave * (sinf(sway_t * 1.1f) * 0.7f + sinf(sway_t * 2.7f) * 0.3f), -1, 1);
    if (l >= BUZZ_DRUNK) in->lx += dt * 0.06f * sinf(sway_t * 0.8f) * (l == BUZZ_DRUNK ? 1 : 0.5f);
}

void buzz_drive(float *steer, float *throttle, float dt)
{
    static float lag;
    int l = buzz_level();
    if (l == BUZZ_SOBER) { lag = *steer; return; }
    float tau = l == BUZZ_BUZZED ? 0.05f : l == BUZZ_DRUNK ? 0.22f : 0.35f;
    lag += (*steer - lag) * (1 - expf(-dt / tau));
    float drift = l == BUZZ_DRUNK ? 0.16f : l == BUZZ_STONED ? 0.05f : 0.02f;
    *steer = Clamp(lag + drift * (sinf(sway_t * 0.7f) * 0.8f + sinf(sway_t * 1.9f) * 0.2f) * fminf(1, *throttle + 0.3f), -1, 1);
    if (l == BUZZ_STONED) *throttle = fminf(*throttle, 0.7f);   // everything feels fast
}
