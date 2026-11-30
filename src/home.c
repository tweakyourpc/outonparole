#include "home.h"
#include "boxmesh.h"
#include "city.h"
#include "tv.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

const char *home_path, *home_bridge_path;
bool home_panel_open;

// ---------------------------------------------------------------- the file

static HomePrim *prims;
static int nprims, cprims;
static bool loaded, placed;
static float lot_w, lot_d;
static Vector3 origin;

enum { DK_LIGHT, DK_LAMP, DK_FAN, DK_TANK, DK_TV, DK_BLINDS, DK_STRING, DK_XMAS, DK_DOOR, DK_COUNT };
static const char *dk_names[DK_COUNT] = { "light", "lamp", "fan", "fishtank", "tv", "blinds", "string_lights", "xmas", "door" };

typedef struct {
    int kind, room;
    Vector3 p;
    float yaw, a, b, c;
    char entity[64], name[44];
    bool on, avail;
    int level;            // fan speed 0..3
    float bright;         // 0..1, from the real light's brightness
    float anim;           // eased 0..1: blinds lowered, door open, fan speed
    float reach;          // a ceiling light's radius, from its room's size
    float spin;
    Mesh mesh;            // per-device model where the size varies (tank, TV, blinds, string lights)
    Vector3 bulbs[40]; int nbulbs;
} Dev;

#define MAX_DEVS 96
#define MAX_ROOMS 40
static Dev devs[MAX_DEVS];
static int ndevs;
typedef struct { float x0, z0, x1, z1; char name[44]; bool used; } HRoom;
static HRoom rooms[MAX_ROOMS];
typedef struct { int room; Vector3 p; float yaw; } Plate;
static Plate plates[MAX_ROOMS];
static int nplates;
typedef struct { char key[12]; float v[4]; char text[44]; } Param;
static Param params[48];
static int nparams;

static bool star;   // the last layer name ended in '*': an indoor surface

static int layer_named(const char *name)
{
    char s[16];
    snprintf(s, sizeof s, "%s", name);
    size_t n = strlen(s);
    star = n && s[n - 1] == '*';
    if (star) s[n - 1] = 0;
    static const struct { const char *n; int l; } t[] = {
        { "plain", L_PLAIN }, { "wood", L_WOOD }, { "tile", L_TILE }, { "panel", L_PANEL }, { "stucco", L_STUCCO },
        { "concrete", L_CONCRETE }, { "grass", L_GRASS }, { "gravel", L_GRAVEL }, { "shingle", L_SHINGLE },
        { "metal", L_METAL }, { "brick", L_BRICK }, { "leaf", L_LEAF }, { "bark", L_BARK }, { "door", L_DOOR },
        { "fence", L_FENCE }, { "sand", L_SAND },
    };
    for (size_t i = 0; i < sizeof t / sizeof t[0]; i++) if (!strcmp(s, t[i].n)) return t[i].l;
    return L_PLAIN;
}

static int split(char *line, char **f, int max)
{
    int n = 0;
    char *s = line;
    while (n < max) {
        f[n++] = s;
        char *t = strchr(s, '\t');
        if (!t) break;
        *t = 0;
        s = t + 1;
    }
    char *e = f[n - 1] + strlen(f[n - 1]);
    while (e > f[n - 1] && (e[-1] == '\n' || e[-1] == '\r')) *--e = 0;
    return n;
}

static void add_prim(HomePrim p)
{
    if (nprims == cprims) { cprims = cprims ? cprims * 2 : 512; prims = realloc(prims, cprims * sizeof *prims); }
    prims[nprims++] = p;
}

bool home_load(void)
{
    if (!home_path || loaded) return loaded;
    FILE *f = fopen(home_path, "r");
    if (!f) { fprintf(stderr, "home: can't open %s\n", home_path); return false; }
    char line[512], *fd[16];
    while (fgets(line, sizeof line, f)) {
        int n = split(line, fd, 16);
        char op = fd[0][0];
        HomePrim p = { .op = op };
        if (op == 'H' && n >= 2 && atoi(fd[1]) != 1) { fprintf(stderr, "home: %s is from a newer version\n", home_path); fclose(f); return false; }
        else if (op == 'L' && n >= 3) { lot_w = (float)atof(fd[1]); lot_d = (float)atof(fd[2]); }
        else if ((op == 'S' || op == 'B') && n >= 9) {
            p.layer = layer_named(fd[1]); p.inside = star; p.rgb = (uint32_t)strtoul(fd[2], NULL, 16);
            for (int i = 0; i < 6; i++) p.v[i] = (float)atof(fd[3 + i]);
            add_prim(p);
        } else if (op == 'C' && n >= 7) {
            for (int i = 0; i < 6; i++) p.v[i] = (float)atof(fd[1 + i]);
            add_prim(p);
        } else if (op == 'Q' && n >= 9) {
            p.part = fd[1][0]; p.layer = layer_named(fd[2]); p.inside = star; p.rgb = (uint32_t)strtoul(fd[3], NULL, 16);
            for (int i = 0; i < 5; i++) p.v[i] = (float)atof(fd[4 + i]);
            add_prim(p);
        } else if (op == 'F' && n >= 10) {
            p.part = fd[1][0]; p.side = atoi(fd[2]); p.layer = layer_named(fd[3]); p.inside = star;
            p.rgb = (uint32_t)strtoul(fd[4], NULL, 16);
            for (int i = 0; i < 5; i++) p.v[i] = (float)atof(fd[5 + i]);
            add_prim(p);
        } else if (op == 'W' && n >= 7) {
            p.side = atoi(fd[1]);
            for (int i = 0; i < 5; i++) p.v[i] = (float)atof(fd[2 + i]);
            add_prim(p);
        } else if (op == 'G' && n >= 10) {
            p.layer = layer_named(fd[1]); p.rgb = (uint32_t)strtoul(fd[2], NULL, 16); p.axis = atoi(fd[3]);
            for (int i = 0; i < 6; i++) p.v[i] = (float)atof(fd[4 + i]);
            add_prim(p);
        } else if (op == 'T' && n >= 4) {
            for (int i = 0; i < 3; i++) p.v[i] = (float)atof(fd[1 + i]);
            p.axis = n >= 5 ? atoi(fd[4]) : 0;      // 1: a broad-leaved oak
            add_prim(p);
        } else if (op == 'X' && n >= 8) {          // X SIDE RGB A0 A1 C Y0 Y1: lap siding on an outside wall
            p.side = atoi(fd[1]); p.rgb = (uint32_t)strtoul(fd[2], NULL, 16);
            for (int i = 0; i < 5; i++) p.v[i] = (float)atof(fd[3 + i]);
            add_prim(p);
        } else if (op == 'R' && n >= 7) {
            int id = atoi(fd[1]);
            if (id < 0 || id >= MAX_ROOMS) continue;
            HRoom *r = &rooms[id];
            r->x0 = (float)atof(fd[2]); r->z0 = (float)atof(fd[3]); r->x1 = (float)atof(fd[4]); r->z1 = (float)atof(fd[5]);
            snprintf(r->name, sizeof r->name, "%s", fd[6]);
            r->used = true;
        } else if (op == 'D' && n >= 12 && ndevs < MAX_DEVS) {
            Dev *d = &devs[ndevs];
            memset(d, 0, sizeof *d);
            d->kind = -1;
            for (int k = 0; k < DK_COUNT; k++) if (!strcmp(fd[1], dk_names[k])) d->kind = k;
            if (d->kind < 0) continue;
            d->p = (Vector3){ (float)atof(fd[2]), (float)atof(fd[3]), (float)atof(fd[4]) };
            d->yaw = (float)atof(fd[5]); d->a = (float)atof(fd[6]); d->b = (float)atof(fd[7]); d->c = (float)atof(fd[8]);
            d->room = atoi(fd[9]);
            snprintf(d->entity, sizeof d->entity, "%s", strcmp(fd[10], "-") ? fd[10] : "");
            snprintf(d->name, sizeof d->name, "%s", fd[11]);
            d->avail = true;
            d->bright = 1;
            ndevs++;
        } else if (op == 'K' && n >= 6 && nplates < MAX_ROOMS) {
            plates[nplates++] = (Plate){ atoi(fd[1]), { (float)atof(fd[2]), (float)atof(fd[3]), (float)atof(fd[4]) }, (float)atof(fd[5]) };
        } else if (op == 'P' && n >= 3 && nparams < 48) {
            Param *q = &params[nparams++];
            snprintf(q->key, sizeof q->key, "%s", fd[1]);
            for (int i = 0; i < 4 && 2 + i < n; i++) q->v[i] = (float)atof(fd[2 + i]);
            if (!strcmp(q->key, "pet") && n >= 7) {          // P pet dog|cat COLOUR PATCH POUNDS NAME
                q->v[3] = !strcmp(fd[2], "cat");
                q->v[0] = (float)strtoul(fd[3], NULL, 16); q->v[1] = (float)strtoul(fd[4], NULL, 16);
                q->v[2] = (float)atof(fd[5]);
                snprintf(q->text, sizeof q->text, "%s", fd[6]);
            }
        }
    }
    fclose(f);
    loaded = lot_w > 1 && lot_d > 1 && nprims > 0;
    if (!loaded) fprintf(stderr, "home: %s has no house in it\n", home_path);
    else fprintf(stderr, "home: %d parts, %d devices, lot %.1f x %.1f m\n", nprims, ndevs, lot_w, lot_d);
    return loaded;
}

bool home_active(void) { return loaded; }
Vector2 home_lot(void) { return (Vector2){ lot_w, lot_d }; }
int home_prims(const HomePrim **out) { *out = prims; return nprims; }

static Param *param(const char *key)
{
    for (int i = 0; i < nparams; i++) if (!strcmp(params[i].key, key)) return &params[i];
    return NULL;
}

bool home_param(const char *key, float *v, int n)
{
    Param *q = param(key);
    if (!q) return false;
    for (int i = 0; i < n && i < 4; i++) v[i] = q->v[i];
    return true;
}

void home_place(Vector3 o)
{
    if (!loaded || placed) return;
    origin = o;
    placed = true;
    for (int i = 0; i < ndevs; i++) devs[i].p = Vector3Add(devs[i].p, o);
    for (int i = 0; i < MAX_ROOMS; i++) {
        rooms[i].x0 += o.x; rooms[i].x1 += o.x; rooms[i].z0 += o.z; rooms[i].z1 += o.z;
    }
    for (int i = 0; i < nplates; i++) { plates[i].p.x += o.x; plates[i].p.z += o.z; }
}

static Vector3 world_of(const Param *q, bool with_y)
{
    return with_y ? (Vector3){ origin.x + q->v[0], q->v[1], origin.z + q->v[2] } : (Vector3){ origin.x + q->v[0], 0, origin.z + q->v[1] };
}

bool home_spawn(Vector3 *p, float *yaw)
{
    Param *q = param("spawn");
    if (!loaded || !placed || !q) return false;
    *p = world_of(q, false);
    *yaw = q->v[2];
    return true;
}

static int room_at(Vector3 p)
{
    for (int i = 0; i < MAX_ROOMS; i++)
        if (rooms[i].used && p.x > rooms[i].x0 && p.x < rooms[i].x1 && p.z > rooms[i].z0 && p.z < rooms[i].z1 && p.y < 2.4f) return i;
    return -1;
}

// ---------------------------------------------------------------- the house link (tools/home_bridge.py)

static bool sync_on;
static char link_status[96] = "Off. The house is yours to switch.";
static int linked;                       // devices with an entity

#define MAX_MEDIA 64
#define MAX_DEPTH 8
static struct { char id[48], title[64]; bool dir; float resume; } media[MAX_MEDIA];
static int nmedia, depth, pick = -1;          // depth: how far into the library; pick: the video being asked about
static char media_title[64], stack[MAX_DEPTH][48];
static bool media_waiting, media_listed;
static char now_playing[64], now_id[48], tv_url[400];
static float tv_start;

static void handle(char *line);

#ifdef _WIN32
static bool link_start(void) { return false; }
static void link_send(const char *fmt, ...) { (void)fmt; }
static void link_poll(void) {}
#else
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/prctl.h>
#endif

static pid_t link_pid = -1;
static int link_in = -1, link_out = -1;
static char rbuf[8192];
static int rlen;

static void link_close(void)
{
    if (link_in >= 0) { close(link_in); link_in = -1; }
    if (link_out >= 0) { close(link_out); link_out = -1; }
    if (link_pid > 0) {                                                // never block shutdown on the bridge
        kill(link_pid, SIGTERM); kill(link_pid, SIGKILL);
        int st; while (waitpid(link_pid, &st, 0) < 0 && errno == EINTR) {}
        link_pid = -1;
    }
}

static bool link_start(void)
{
    if (!home_bridge_path || link_pid > 0) return link_pid > 0;
    int to[2], from[2];
    if (pipe(to) != 0) return false;
    if (pipe(from) != 0) { close(to[0]); close(to[1]); return false; }
    signal(SIGPIPE, SIG_IGN);
    pid_t pid = fork();
    if (pid < 0) { close(to[0]); close(to[1]); close(from[0]); close(from[1]); return false; }
    if (pid == 0) {
#ifdef __linux__
        prctl(PR_SET_PDEATHSIG, SIGTERM);
#endif
        dup2(to[0], 0);
        dup2(from[1], 1);
        for (int fd = 3; fd < 64; fd++) close(fd);
        execlp("python3", "python3", "-I", home_bridge_path, "--game", (char *)NULL);
        _exit(127);
    }
    close(to[0]);
    close(from[1]);
    link_pid = pid;
    link_out = to[1];
    link_in = from[0];
    fcntl(link_in, F_SETFL, fcntl(link_in, F_GETFL) | O_NONBLOCK);
    fcntl(link_out, F_SETFL, fcntl(link_out, F_GETFL) | O_NONBLOCK);   // never block the game on a slow bridge
    atexit(link_close);
    return true;
}

static void link_send(const char *fmt, ...)
{
    if (link_out < 0) return;
    char buf[512];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof buf - 1, fmt, ap);
    va_end(ap);
    if (n < 0) return;
    if (n > (int)sizeof buf - 2) n = sizeof buf - 2;
    buf[n++] = '\n';
    ssize_t w = write(link_out, buf, (size_t)n);                       // non-blocking; drop on EAGAIN
    if (w < 0 && errno == EPIPE) link_close();
}

static void link_poll(void)
{
    if (link_in < 0) return;
    for (;;) {
        ssize_t n = read(link_in, rbuf + rlen, sizeof rbuf - 1 - rlen);
        if (n == 0) {
            snprintf(link_status, sizeof link_status, "The house link stopped. Details are in the game log.");
            sync_on = false;
            link_close();
            return;
        }
        if (n < 0) break;
        rlen += (int)n;
        if (rlen >= (int)sizeof rbuf - 1) rlen = 0;     // a runaway line: drop it
    }
    rbuf[rlen] = 0;
    char *s = rbuf, *nl;
    while ((nl = strchr(s, '\n'))) {
        *nl = 0;
        handle(s);
        s = nl + 1;
    }
    rlen -= (int)(s - rbuf);
    memmove(rbuf, s, (size_t)rlen);
}
#endif

static const char *fan_names[4] = { "OFF", "LOW", "MEDIUM", "HIGH" };

static bool domain(const Dev *d, const char *dom)
{
    size_t n = strlen(dom);
    return !strncmp(d->entity, dom, n) && d->entity[n] == '.';
}

/* The player switched something: tell the real house, when the link is on and it is linked. */
static void push(const Dev *d)
{
    if (!sync_on || !d->entity[0]) return;
    if (d->kind == DK_FAN && domain(d, "fan")) link_send("set %s level %d", d->entity, d->level);
    else if (d->kind == DK_FAN) link_send("set %s %s", d->entity, d->level ? "on" : "off");
    else if (d->kind == DK_BLINDS) link_send("set %s %s", d->entity, d->on ? "close" : "open");
    else if (d->kind != DK_DOOR) link_send("set %s %s", d->entity, d->on ? "on" : "off");
}

static void set_sync(bool on)
{
    if (on == sync_on) return;
    if (on && !link_start()) {
        snprintf(link_status, sizeof link_status, home_bridge_path ? "Could not start the house link (python3)." :
                 "No house link set up. See docs/smart-home.md.");
        return;
    }
    sync_on = on;
    link_send("sync %s", on ? "on" : "off");
    snprintf(link_status, sizeof link_status, on ? "Connecting to the house..." : "Off. The house is yours to switch.");
    if (on)
        for (int i = 0; i < ndevs; i++) if (devs[i].entity[0]) link_send("watch %s", devs[i].entity);
}

/* The real house changed: its state wins over the game's. */
static void real_state(const char *entity, const char *state, const char *attr)
{
    for (int i = 0; i < ndevs; i++) {
        Dev *d = &devs[i];
        if (strcmp(d->entity, entity)) continue;
        if (!strcmp(state, "unavailable") || !strcmp(state, "unknown")) { d->avail = false; continue; }
        d->avail = true;
        float v = attr && *attr ? (float)atof(attr) : -1;
        switch (d->kind) {
        case DK_FAN:
            if (domain(d, "fan")) d->level = strcmp(state, "on") ? 0 : v > 0 ? (int)Clamp(ceilf(v / 34.0f), 1, 3) : 2;
            else d->level = strcmp(state, "on") ? 0 : 2;
            d->on = d->level > 0;
            break;
        case DK_BLINDS: d->on = !strcmp(state, "closed") || !strcmp(state, "closing"); break;
        case DK_DOOR: d->on = !strcmp(state, "on") || !strcmp(state, "open"); break;
        case DK_TV:
            if (!strcmp(state, "off") || !strcmp(state, "standby")) d->on = false;
            else if (strcmp(state, "idle")) d->on = true;
            break;
        default:
            d->on = !strcmp(state, "on");
            if (v >= 0) d->bright = Clamp(v / 255.0f, 0.08f, 1);
        }
    }
}

static void tv_device_on(bool on)
{
    for (int i = 0; i < ndevs; i++) if (devs[i].kind == DK_TV) devs[i].on = on;
}

static void handle(char *line)
{
    char *sp = strchr(line, ' ');
    char *rest = sp ? sp + 1 : line + strlen(line);
    if (sp) *sp = 0;
    if (!strcmp(line, "state")) {
        char *ent = rest, *st = strchr(ent, ' ');
        if (!st) return;
        *st++ = 0;
        char *attr = strchr(st, ' ');
        if (attr) *attr++ = 0;
        real_state(ent, st, attr);
    } else if (!strcmp(line, "status")) {
        snprintf(link_status, sizeof link_status, "%s", rest);
    } else if (!strcmp(line, "sync")) {          // the bridge asks: "sync on" when the config says to start linked
        if (!strcmp(rest, "on")) set_sync(true);
        else { sync_on = false; snprintf(link_status, sizeof link_status, "Off. The house is yours to switch."); }
    } else if (!strcmp(line, "media")) {
        if (!strncmp(rest, "begin ", 6)) {           // a new list: media begin TITLE
            nmedia = 0;
            snprintf(media_title, sizeof media_title, "%s", rest + 6);
        } else if (!strncmp(rest, "item ", 5)) {     // media item ID<TAB>dir|video<TAB>RESUME<TAB>TITLE
            char *f[4] = { rest + 5 };
            for (int k = 1; k < 4; k++) { f[k] = f[k - 1] ? strchr(f[k - 1], '\t') : NULL; if (f[k]) *f[k]++ = 0; }
            if (!f[3] || nmedia >= MAX_MEDIA) return;
            snprintf(media[nmedia].id, sizeof media[0].id, "%s", f[0]);
            media[nmedia].dir = !strcmp(f[1], "dir");
            media[nmedia].resume = (float)atof(f[2]);
            snprintf(media[nmedia].title, sizeof media[0].title, "%s", f[3]);
            nmedia++;
        } else if (!strcmp(rest, "end")) { media_waiting = false; media_listed = true; }
        else if (!strncmp(rest, "error ", 6)) { media_waiting = false; hud_msg(rest + 6, 4); }
    } else if (!strcmp(line, "tv")) {
        if (!strncmp(rest, "play ", 5)) {          // tv play URL<TAB>START<TAB>TITLE[<TAB>ID]
            char *f[4] = { rest + 5 };
            for (int k = 1; k < 4; k++) { f[k] = f[k - 1] ? strchr(f[k - 1], '\t') : NULL; if (f[k]) *f[k]++ = 0; }
            if (!f[1]) return;
            snprintf(tv_url, sizeof tv_url, "%s", f[0]);
            tv_start = (float)atof(f[1]);
            snprintf(now_playing, sizeof now_playing, "%s", f[2] ? f[2] : "");
            snprintf(now_id, sizeof now_id, "%s", f[3] ? f[3] : "");
            tv_device_on(true);
            if (!tv_play(tv_url, tv_start)) hud_msg("The TV needs ffmpeg installed to play", 4);
            else if (now_playing[0]) {
                char m[96];
                snprintf(m, sizeof m, "On the TV: %s", now_playing);
                hud_msg(m, 4);
            }
        } else if (!strcmp(rest, "stop")) { tv_stop(); now_playing[0] = 0; }
    }
}

// ---------------------------------------------------------------- panels: switch plates, the TV and its library, the phone

enum { PN_NONE, PN_ROOM, PN_LINK, PN_TANK, PN_TV, PN_MEDIA, PN_RESUME, PN_PHONE };
enum { ACT_NONE, ACT_DEV, ACT_SYNC, ACT_FEED, ACT_LIBRARY, ACT_STOP, ACT_MEDIA, ACT_BACK, ACT_PLAYAT, ACT_RESTART,
       ACT_STAND, ACT_ROOM, ACT_PAUSE, ACT_REW, ACT_FF };
typedef struct { char label[64], value[40]; int act, arg; } Row;
#define MAX_ROWS 80
static Row rows[MAX_ROWS];
static int nrows, sel, panel = PN_NONE, panel_arg = -1, scroll;
static float feed_t;
static Vector3 link_p;
static bool has_link;
static bool phone_open;
static int phone_room = -1, phone_sel[2];
static int seat = -1;                         // the seat he is sitting on, or -1

static void dev_value(const Dev *d, char *out, size_t n)
{
    if (sync_on && d->entity[0] && !d->avail) { snprintf(out, n, "OFFLINE"); return; }
    switch (d->kind) {
    case DK_FAN: snprintf(out, n, "%s", fan_names[d->level & 3]); break;
    case DK_BLINDS: snprintf(out, n, "%s", d->on ? "CLOSED" : "OPEN"); break;
    case DK_TV: snprintf(out, n, "%s", !d->on ? "OFF" : tv_active() ? "PLAYING" : "ON"); break;
    default: snprintf(out, n, "%s", d->on ? "ON" : "OFF");
    }
}

static void row(const char *label, const char *value, int act, int arg)
{
    if (nrows >= MAX_ROWS) return;
    Row *r = &rows[nrows++];
    snprintf(r->label, sizeof r->label, "%s", label);
    snprintf(r->value, sizeof r->value, "%s", value ? value : "");
    r->act = act;
    r->arg = arg;
}

static void clock_text(float secs, char *out, size_t n)
{
    int t = (int)secs;
    if (t >= 3600) snprintf(out, n, "%d:%02d:%02d", t / 3600, t / 60 % 60, t % 60);
    else snprintf(out, n, "%d:%02d", t / 60, t % 60);
}

static void build_rows(void)
{
    nrows = 0;
    char v[40];
    if (panel == PN_ROOM) {
        for (int i = 0; i < ndevs; i++) {
            if (devs[i].room != panel_arg || devs[i].kind == DK_DOOR) continue;
            dev_value(&devs[i], v, sizeof v);
            row(devs[i].name, v, ACT_DEV, i);
        }
    } else if (panel == PN_LINK) {
        row("Sync with the real house", sync_on ? "ON" : "OFF", ACT_SYNC, 0);
        snprintf(v, sizeof v, "%d", linked);
        row("Linked switches", v, ACT_NONE, 0);
        row(link_status, "", ACT_NONE, 0);
    } else if (panel == PN_TANK) {
        dev_value(&devs[panel_arg], v, sizeof v);
        row(devs[panel_arg].name, v, ACT_DEV, panel_arg);
        row("Feed the mollies", "", ACT_FEED, 0);
    } else if (panel == PN_TV) {
        dev_value(&devs[panel_arg], v, sizeof v);
        row("Power", v, ACT_DEV, panel_arg);
        row("Jellyfin library", ">", ACT_LIBRARY, 0);
        if (tv_active()) {
            row(now_playing[0] ? now_playing : "Stop", "STOP", ACT_STOP, 0);
            row(tv_paused() ? "Paused - press to resume" : "Pause", tv_paused() ? "RESUME" : "PAUSE", ACT_PAUSE, 0);
            row("Rewind 10s", "REW", ACT_REW, 0);
            row("Fast-forward 10s", "FF", ACT_FF, 0);
            if (now_id[0]) row("Start over", "", ACT_RESTART, 0);
        }
        if (seat >= 0) row("Get up", "", ACT_STAND, 0);
    } else if (panel == PN_MEDIA) {
        row("Back", "", ACT_BACK, 0);
        if (media_waiting) row("Asking Jellyfin...", "", ACT_NONE, 0);
        else if (!nmedia) row(media_listed ? "Nothing here" : "Jellyfin is not set up", "", ACT_NONE, 0);
        for (int i = 0; i < nmedia && nrows < MAX_ROWS; i++) {
            v[0] = 0;
            if (media[i].dir) snprintf(v, sizeof v, ">");
            else if (media[i].resume > 30) clock_text(media[i].resume, v, sizeof v);
            row(media[i].title, v, ACT_MEDIA, i);
        }
    } else if (panel == PN_RESUME && pick >= 0) {
        char at[24], lab[64];
        clock_text(media[pick].resume, at, sizeof at);
        snprintf(lab, sizeof lab, "Resume at %s", at);
        row(lab, "", ACT_PLAYAT, 1);
        row("Play from the beginning", "", ACT_PLAYAT, 0);
        row("Back", "", ACT_BACK, 0);
    } else if (panel == PN_PHONE && phone_room < 0) {
        row("House link", sync_on ? "SYNCED" : "GAME ONLY", ACT_SYNC, 0);
        for (int r = 0; r < MAX_ROOMS; r++) {
            if (!rooms[r].used) continue;
            int n = 0, on = 0;
            for (int i = 0; i < ndevs; i++)
                if (devs[i].room == r && devs[i].kind != DK_DOOR) { n++; on += devs[i].on || devs[i].level > 0; }
            if (!n) continue;
            if (on) snprintf(v, sizeof v, "%d ON", on); else snprintf(v, sizeof v, "OFF");
            row(rooms[r].name, v, ACT_ROOM, r);
        }
    } else if (panel == PN_PHONE) {
        row("Back", "", ACT_BACK, 0);
        for (int i = 0; i < ndevs; i++) {
            if (devs[i].room != phone_room || devs[i].kind == DK_DOOR) continue;
            dev_value(&devs[i], v, sizeof v);
            row(devs[i].name, v, ACT_DEV, i);
        }
    }
}

static void library_open(const char *id, bool push_it)
{
    if (push_it && depth < MAX_DEPTH) snprintf(stack[depth++], sizeof stack[0], "%s", id);
    nmedia = 0;
    media_title[0] = 0;
    media_waiting = true;
    if (id[0]) link_send("media list %s", id);
    else link_send("media list");
}

static void play_from(int i, float at)
{
    link_send("media play %s %.0f", media[i].id, at);
    hud_msg(at > 0 ? "Picking up where you left off..." : "Starting it on the TV...", 2);
}

static void act(Row *r)
{
    Vector3 pp = peds[PLAYER].pos;
    if (r->act == ACT_DEV) {
        Dev *d = &devs[r->arg];
        if (d->kind == DK_FAN) { d->level = (d->level + 1) & 3; d->on = d->level > 0; }
        else if (d->kind == DK_TV) {
            d->on = !d->on;
            if (!d->on) { tv_stop(); now_playing[0] = 0; link_send("media stop"); }
        } else d->on = !d->on;
        push(d);
        sfx(S_UI, pp, 0.35f, d->on ? 1.25f : 0.95f);
    } else if (r->act == ACT_SYNC) {
        set_sync(!sync_on);
        sfx(S_UI, pp, 0.5f, 1.1f);
    } else if (r->act == ACT_FEED) {
        feed_t = 9;
        hud_msg("A pinch of flakes. The mollies race up for it.", 3);
    } else if (r->act == ACT_LIBRARY) {
        panel = PN_MEDIA;
        sel = scroll = 0;
        depth = 0;
        if (!link_start()) { media_listed = false; nmedia = 0; return; }
        library_open("", true);
    } else if (r->act == ACT_STOP) {
        tv_stop();
        now_playing[0] = 0;
        link_send("media stop");
    } else if (r->act == ACT_PAUSE) { tv_toggle_pause(); }
      else if (r->act == ACT_REW) { tv_seek(-10); }
      else if (r->act == ACT_FF) { tv_seek(10); }
      else if (r->act == ACT_RESTART) {
        link_send("media play %s 0", now_id);
        hud_msg("From the top.", 2);
    } else if (r->act == ACT_STAND) {
        seat = -1;
    } else if (r->act == ACT_MEDIA) {
        int i = r->arg;
        if (media[i].dir) { library_open(media[i].id, true); sel = scroll = 0; }
        else if (media[i].resume > 30) { pick = i; panel = PN_RESUME; sel = scroll = 0; }
        else { play_from(i, 0); panel = PN_TV; sel = scroll = 0; }
    } else if (r->act == ACT_PLAYAT) {
        play_from(pick, r->arg ? media[pick].resume : 0);
        panel = PN_TV;
        sel = scroll = 0;
    } else if (r->act == ACT_ROOM) {
        phone_sel[0] = sel;
        phone_room = r->arg;
        sel = scroll = 0;
    } else if (r->act == ACT_BACK) {
        if (panel == PN_PHONE) { phone_room = -1; sel = phone_sel[0]; scroll = 0; }
        else if (panel == PN_RESUME) { panel = PN_MEDIA; sel = scroll = 0; }
        else if (panel == PN_MEDIA && depth > 1) { depth--; library_open(stack[depth - 1], false); sel = scroll = 0; }
        else { panel = PN_TV; sel = scroll = 0; }
    }
}

int home_menu(int *s, const char **title, const char **label, const char **value, int max, const char **hint, int *phone)
{
    if (!home_panel_open) return 0;
    static char t[64];
    switch (panel) {
    case PN_ROOM: snprintf(t, sizeof t, "%s", rooms[panel_arg].name); break;
    case PN_LINK: snprintf(t, sizeof t, "HOUSE LINK"); break;
    case PN_TANK: snprintf(t, sizeof t, "FISH TANK"); break;
    case PN_TV: snprintf(t, sizeof t, "%s", devs[panel_arg].name); break;
    case PN_RESUME: snprintf(t, sizeof t, "%s", pick >= 0 ? media[pick].title : ""); break;
    case PN_PHONE: snprintf(t, sizeof t, "%s", phone_room >= 0 ? rooms[phone_room].name : "Home"); break;
    default: snprintf(t, sizeof t, "%s", media_title[0] ? media_title : "JELLYFIN"); break;
    }
    *title = t;
    *phone = panel == PN_PHONE;
    int first = scroll, n = 0;
    for (int i = first; i < nrows && n < max; i++, n++) { label[n] = rows[i].label; value[n] = rows[i].value; }
    *s = sel - first;
    *hint = panel == PN_PHONE ? "E Q PICK. F SWITCHES. N PUTS IT AWAY"
          : seat >= 0 ? "E Q PICK. F CHOOSES. SPACE GETS UP"
          : panel == PN_MEDIA || panel == PN_RESUME ? "NEXT PREV PICK. ENTER CHOOSES" : "NEXT PREV PICK. ENTER SWITCHES";
    return n;
}

static int find_panel(Vector3 p, int *arg)
{
    if (has_link && hypotf(p.x - link_p.x, p.z - link_p.z) < 1.0f) { *arg = 0; return PN_LINK; }
    for (int i = 0; i < ndevs; i++) {
        Dev *d = &devs[i];
        if (d->kind != DK_TANK && d->kind != DK_TV) continue;
        Vector3 f = { sinf(d->yaw), 0, cosf(d->yaw) };
        Vector3 front = Vector3Add(d->p, Vector3Scale(f, d->kind == DK_TV ? 1.6f : 0.55f));
        if (hypotf(p.x - front.x, p.z - front.z) < (d->kind == DK_TV ? 1.3f : 0.75f)) { *arg = i; return d->kind == DK_TV ? PN_TV : PN_TANK; }
    }
    for (int i = 0; i < nplates; i++)
        if (hypotf(p.x - plates[i].p.x, p.z - plates[i].p.z) < 0.85f) { *arg = plates[i].room; return PN_ROOM; }
    return PN_NONE;
}

// ---------------------------------------------------------------- seats: sit on the sofa, and the TV is in front of you

#define MAX_SEATS 16
static struct { Vector3 p; float yaw; int room; } seats[MAX_SEATS];
static int nseats;

static int tv_dev(void)
{
    for (int i = 0; i < ndevs; i++) if (devs[i].kind == DK_TV) return i;
    return -1;
}

static int seat_near(Vector3 p)
{
    int best = -1;
    float bd = 0.95f;
    for (int i = 0; i < nseats; i++) {
        float d = hypotf(p.x - seats[i].p.x, p.z - seats[i].p.z);
        if (d < bd) { bd = d; best = i; }
    }
    return best;
}

bool home_seated(Vector3 *p, float *yaw)
{
    if (seat < 0) return false;
    *p = seats[seat].p;
    *yaw = seats[seat].yaw;
    return true;
}

void home_stand(void) { seat = -1; }

bool home_camera(Vector3 *pos, Vector3 *target, float *fov, float dt)
{
    (void)dt;
    if (seat < 0) return false;
    Vector3 f = { sinf(seats[seat].yaw), 0, cosf(seats[seat].yaw) };
    *pos = Vector3Add(seats[seat].p, (Vector3){ -f.x * 0.15f, 0.62f, -f.z * 0.15f });
    int t = tv_dev();
    if (t >= 0 && devs[t].room == seats[seat].room) *target = devs[t].p;
    else *target = Vector3Add(*pos, (Vector3){ f.x * 3, -0.3f, f.z * 3 });
    *fov = 50;
    return true;
}

void home_phone_toggle(void)
{
    if (!loaded || !placed) { hud_msg("No home set up for the phone to control", 2.5f); return; }
    phone_open = !phone_open;
    phone_room = -1;
    sel = scroll = 0;
    sfx(S_UI, peds[PLAYER].pos, 0.4f, phone_open ? 1.4f : 1.0f);
}

// ---------------------------------------------------------------- pets: dogs and cats from the player's own list

enum { PET_DOG, PET_CAT };
typedef struct {
    int kind;
    Vector3 p;
    float yaw, phase, wag, idle, stuck, side_t, side, aloof;
    int state;               // 0 stand, 1 walk, 2 sit
    Color col, patch;
    float scale;
    char name[44];
    Vector3 goal;
    float goal_t;
} Pet;
#define MAX_PETS 6
static Pet pets[MAX_PETS];
static int npets;
static Mesh dog_mesh[4], dog_tail, cat_mesh[4], cat_tail;

static bool in_lot(Vector3 p, float m)
{
    return p.x > origin.x + m && p.x < origin.x + lot_w - m && p.z > origin.z - lot_d + m && p.z < origin.z - 0.2f;
}

static int pet_near(Vector3 p, float r)
{
    int best = -1;
    for (int i = 0; i < npets; i++) {
        float d = hypotf(p.x - pets[i].p.x, p.z - pets[i].p.z);
        if (d < r) { r = d; best = i; }
    }
    return best;
}

static void pet_tick(Pet *a, int i, float dt)
{
    Ped *pl = &peds[PLAYER];
    Vector3 pp = pl->pos;
    bool cat = a->kind == PET_CAT;
    float dx = pp.x - a->p.x, dz = pp.z - a->p.z, dist = hypotf(dx, dz);
    // cats follow when they feel like it
    a->aloof -= dt;
    if (cat && a->aloof < -25) a->aloof = frand(10, 40);
    bool follow = pl->car < 0 && in_lot(pp, -6) && dist < (cat ? 9 : 40) && a->aloof <= 0;
    Vector3 goal = a->p;
    float speed = 0;
    if (follow) {
        float trail = (cat ? 1.6f : 1.4f) + 0.6f * i;      // each pet keeps its own spot behind him
        if (dist > trail + 0.6f) {
            float side = (i & 1 ? 1 : -1) * 0.5f * (i > 0);
            float k = (dist - trail) / dist;
            goal = (Vector3){ a->p.x + dx * k - dz / dist * side, 0, a->p.z + dz * k + dx / dist * side };
            speed = cat ? (dist > 6 ? 3.0f : 0.9f) : dist > 7 ? 5.2f : dist > 3.5f ? 2.6f : 1.4f;
        }
    } else {
        a->goal_t -= dt;
        if (a->goal_t <= 0 || hypotf(a->goal.x - a->p.x, a->goal.z - a->p.z) < 0.5f) {
            a->goal = (Vector3){ origin.x + frand(2, lot_w - 2), 0, origin.z - frand(cat ? 2 : lot_d * 0.45f, lot_d - 2) };
            a->goal_t = frand(6, 14);
            a->idle = frand(0, 1) < (cat ? 0.7f : 0.4f) ? (cat ? 12 : 4) : 0;
        }
        if (a->idle > 0) a->idle -= dt;
        else { goal = a->goal; speed = cat ? 0.7f : 1.1f; }
    }
    float gx = goal.x - a->p.x, gz = goal.z - a->p.z, gd = hypotf(gx, gz);
    if (speed > 0 && gd > 0.05f) {
        float want = atan2f(gx, gz);
        if (a->side_t > 0) { a->side_t -= dt; want += a->side; }
        float diff = atan2f(sinf(want - a->yaw), cosf(want - a->yaw));
        a->yaw += Clamp(diff, -6 * dt, 6 * dt);
        Vector3 before = a->p;
        a->p.x += sinf(a->yaw) * speed * dt;
        a->p.z += cosf(a->yaw) * speed * dt;
        world_push(&a->p, (cat ? 0.14f : 0.3f) * a->scale, 0.8f);
        float moved = hypotf(a->p.x - before.x, a->p.z - before.z);
        if (moved < speed * dt * 0.3f) a->stuck += dt; else a->stuck = fmaxf(0, a->stuck - dt);
        if (a->stuck > 0.7f) { a->stuck = 0; a->side_t = 0.9f; a->side = frand(0, 1) < 0.5f ? 1.4f : -1.4f; }
        a->phase += speed * dt * (cat ? 3.0f : 1.6f);
        a->state = 1;
    } else {
        if (follow && dist < 4) {
            float want = atan2f(dx, dz), diff = atan2f(sinf(want - a->yaw), cosf(want - a->yaw));
            a->yaw += Clamp(diff, -3 * dt, 3 * dt);
        }
        a->state = a->state == 1 ? 0 : a->state;
        a->idle += dt;
        if (a->state == 0 && a->idle > (cat ? 1.5f : 3)) a->state = 2;
    }
    if (a->state == 1) a->idle = 0;
    // pets give each other room
    for (int k = 0; k < npets; k++) {
        Pet *b = &pets[k];
        if (b == a) continue;
        float ex = a->p.x - b->p.x, ez = a->p.z - b->p.z, e = hypotf(ex, ez), min = 0.55f;
        if (e < min && e > 1e-4f) { a->p.x += ex / e * (min - e) * 0.5f; a->p.z += ez / e * (min - e) * 0.5f; }
    }
    // keep them home: past the lot line they stop and wait
    a->p.x = Clamp(a->p.x, origin.x + 0.4f, origin.x + lot_w - 0.4f);
    a->p.z = Clamp(a->p.z, origin.z - lot_d + 0.5f, origin.z - 0.3f);
    a->p.y = room_at((Vector3){ a->p.x, 1, a->p.z }) >= 0 ? 0.12f : 0.1f;
    a->wag = fmaxf(0, a->wag - dt);
}

static void pets_tick(const Input *in, float dt)
{
    for (int i = 0; i < npets; i++) pet_tick(&pets[i], i, dt);
    Ped *pl = &peds[PLAYER];
    int k = pet_near(pl->pos, 1.5f);
    if (k < 0 || home_panel_open || !(in->hit & BTN_ENTER) || pl->car >= 0) return;
    Pet *a = &pets[k];
    a->wag = 3;
    a->state = 2;
    a->aloof = 0;
    char m[96];
    snprintf(m, sizeof m, a->kind == PET_CAT ? "%s purrs and headbutts your hand." : "You scratch %s behind the ears.", a->name);
    hud_msg(m, 2.5f);
}

// ---------------------------------------------------------------- models

static BoxList L;

static void bx(float cx, float cy, float cz, float hx, float hy, float hz, uint32_t rgb)
{
    if (L.n >= (int)(sizeof L.b / sizeof L.b[0])) return;
    L.b[L.n++] = (BoxDef){ cx, cy, cz, hx, hy, hz, 0, 0, (unsigned char)(rgb >> 16), (unsigned char)(rgb >> 8), (unsigned char)rgb, 255 };
}

static void bxy(float cx, float cy, float cz, float hx, float hy, float hz, float yaw, uint32_t rgb)
{
    bx(cx, cy, cz, hx, hy, hz, rgb);
    if (L.n) L.b[L.n - 1].yaw = yaw;
}

static Mesh done(void)
{
    Mesh m = box_mesh(L.b, L.n);
    L.n = 0;
    return m;
}

enum { MS_FLUSH, MS_PENDANT, MS_TUBE, MS_FAN, MS_BLADES, MS_LAMP, MS_FLOOR, MS_PORCH, MS_FISH, MS_DOOR, MS_FRENCH, MS_XMAS, MS_POLE, MS_PATCH, MS_COUNT };
static Mesh ms[MS_COUNT];
static bool meshes;

static void build_dog(int pose)
{
    uint32_t c = 0xffffff;   // tinted with the coat colour when drawn; the patch is its own mesh colour mix
    bool sit = pose == 3;
    int stride = pose == 1 ? 1 : pose == 2 ? -1 : 0;
    if (sit) {
        bx(0, 0.50f, 0.14f, 0.17f, 0.16f, 0.22f, c);
        bx(0, 0.30f, -0.14f, 0.18f, 0.14f, 0.2f, c);
        bx(0.1f, 0.08f, -0.08f, 0.06f, 0.08f, 0.2f, c);
        bx(-0.1f, 0.08f, -0.08f, 0.06f, 0.08f, 0.2f, c);
        bx(0.09f, 0.2f, 0.28f, 0.045f, 0.2f, 0.045f, c);
        bx(-0.09f, 0.2f, 0.28f, 0.045f, 0.2f, 0.045f, c);
    } else {
        bx(0, 0.55f, 0, 0.17f, 0.15f, 0.38f, c);
        for (int k = 0; k < 4; k++) {
            float x = k & 1 ? 0.1f : -0.1f, z = k & 2 ? 0.28f : -0.28f;
            float s = (k == 0 || k == 3 ? 1 : -1) * stride * 0.07f;
            bx(x, 0.21f, z + s, 0.048f, 0.21f, 0.05f, c);
        }
    }
    float hy = sit ? 0.12f : 0, hz = sit ? -0.04f : 0;
    bx(0, 0.72f + hy, 0.36f + hz, 0.1f, 0.1f, 0.1f, c);                   // neck
    bx(0, 0.84f + hy, 0.50f + hz, 0.11f, 0.1f, 0.13f, c);                 // head
    bx(0, 0.79f + hy, 0.66f + hz, 0.06f, 0.055f, 0.07f, c);               // muzzle
    bx(0, 0.82f + hy, 0.735f + hz, 0.03f, 0.025f, 0.01f, 0x404040);       // nose
    bx(0.095f, 0.86f + hy, 0.46f + hz, 0.025f, 0.08f, 0.045f, c);         // floppy ears
    bx(-0.095f, 0.86f + hy, 0.46f + hz, 0.025f, 0.08f, 0.045f, c);
    bx(0.05f, 0.88f + hy, 0.625f + hz, 0.014f, 0.012f, 0.005f, 0x806040);   // eyes
    bx(-0.05f, 0.88f + hy, 0.625f + hz, 0.014f, 0.012f, 0.005f, 0x806040);
}

static void build_cat(int pose)
{
    uint32_t c = 0xffffff;
    bool sit = pose == 3;
    int stride = pose == 1 ? 1 : pose == 2 ? -1 : 0;
    if (sit) {
        bx(0, 0.17f, 0.05f, 0.065f, 0.09f, 0.08f, c);
        bx(0, 0.09f, -0.07f, 0.08f, 0.08f, 0.1f, c);
        bx(0.04f, 0.08f, 0.1f, 0.02f, 0.08f, 0.02f, c);
        bx(-0.04f, 0.08f, 0.1f, 0.02f, 0.08f, 0.02f, c);
    } else {
        bx(0, 0.2f, 0, 0.07f, 0.065f, 0.17f, c);
        for (int k = 0; k < 4; k++) {
            float x = k & 1 ? 0.045f : -0.045f, z = k & 2 ? 0.12f : -0.12f;
            float s = (k == 0 || k == 3 ? 1 : -1) * stride * 0.035f;
            bx(x, 0.07f, z + s, 0.021f, 0.07f, 0.021f, c);
        }
    }
    float hy = sit ? 0.02f : 0, hz = sit ? -0.06f : 0;
    bx(0, 0.27f + hy, 0.15f + hz, 0.045f, 0.05f, 0.04f, c);                // neck
    bx(0, 0.32f + hy, 0.21f + hz, 0.065f, 0.058f, 0.06f, c);               // head
    bx(0, 0.3f + hy, 0.27f + hz, 0.03f, 0.025f, 0.015f, c);                // muzzle
    bx(0, 0.31f + hy, 0.287f + hz, 0.012f, 0.01f, 0.004f, 0xc07080);       // nose
    bx(0.042f, 0.395f + hy, 0.2f + hz, 0.02f, 0.025f, 0.01f, c);           // pointed ears
    bx(-0.042f, 0.395f + hy, 0.2f + hz, 0.02f, 0.025f, 0.01f, c);
    bx(0.028f, 0.335f + hy, 0.271f + hz, 0.012f, 0.008f, 0.003f, 0x8acb5a);  // green eyes
    bx(-0.028f, 0.335f + hy, 0.271f + hz, 0.012f, 0.008f, 0.003f, 0x8acb5a);
}

static void build_meshes(void)
{
    uint32_t white = 0xf4f0e6;
    bx(0, -0.035f, 0, 0.17f, 0.035f, 0.17f, white); bx(0, -0.004f, 0, 0.2f, 0.004f, 0.2f, 0xd8d0c0);
    ms[MS_FLUSH] = done();
    bx(0, -0.38f, 0, 0.008f, 0.38f, 0.008f, 0x2a2a2a); bx(0, -0.8f, 0, 0.2f, 0.07f, 0.2f, 0x2e2c2a); bx(0, -0.004f, 0, 0.06f, 0.004f, 0.06f, 0x2a2a2a);
    ms[MS_PENDANT] = done();
    bx(0, -0.04f, 0, 0.6f, 0.04f, 0.09f, white);
    ms[MS_TUBE] = done();
    bx(0, -0.15f, 0, 0.013f, 0.15f, 0.013f, 0x5a4030); bx(0, -0.36f, 0, 0.12f, 0.07f, 0.12f, 0x6a4a30); bx(0, -0.45f, 0, 0.09f, 0.04f, 0.09f, 0xeee6d6);
    ms[MS_FAN] = done();
    for (int k = 0; k < 5; k++) {
        float a = k * 6.2832f / 5;
        bxy(sinf(a) * 0.42f, -0.37f, cosf(a) * 0.42f, 0.07f, 0.006f, 0.3f, a, 0x6a4a30);
    }
    ms[MS_BLADES] = done();
    bx(0, 0.02f, 0, 0.07f, 0.02f, 0.07f, 0x5a4a3a); bx(0, 0.14f, 0, 0.045f, 0.11f, 0.045f, 0xd8c8a8); bx(0, 0.34f, 0, 0.13f, 0.1f, 0.13f, 0xf2ead8);
    ms[MS_LAMP] = done();
    bx(0, 0.02f, 0, 0.15f, 0.02f, 0.15f, 0x3a3430); bx(0, 0.72f, 0, 0.014f, 0.7f, 0.014f, 0xb89a5a); bx(0, 1.42f, 0, 0.18f, 0.12f, 0.18f, 0xf2ead8);
    ms[MS_FLOOR] = done();
    bx(0, 0, -0.02f, 0.07f, 0.12f, 0.02f, 0x1e1e1e); bx(0, -0.02f, 0.08f, 0.075f, 0.13f, 0.07f, 0x1e1e1e); bx(0, -0.02f, 0.08f, 0.06f, 0.11f, 0.075f, 0xf0e2b0);
    ms[MS_PORCH] = done();
    bx(0, 0, 0, 0.006f, 0.011f, 0.022f, 0xffffff); bx(0, 0, -0.03f, 0.002f, 0.013f, 0.01f, 0xffffff); bx(0, 0.013f, -0.004f, 0.002f, 0.006f, 0.012f, 0xffffff);
    ms[MS_FISH] = done();
    bx(0.5f, 0.5f, 0, 0.5f, 0.5f, 0.5f, 0xf2efe8);
    ms[MS_DOOR] = done();
    bx(0.5f, 0.5f, 0, 0.5f, 0.5f, 0.5f, 0xf2efe8); bx(0.5f, 0.55f, 0, 0.36f, 0.38f, 0.55f, 0x6f8494);
    ms[MS_FRENCH] = done();
    for (int k = 0; k < 6; k++) {
        float r = 0.2f - k * 0.03f;
        bx(0, 0.06f + k * 0.07f, 0, r, 0.04f, r, 0x2f6b3e);
    }
    bx(0, 0.02f, 0, 0.09f, 0.02f, 0.09f, 0xc8a040); bx(0, 0.48f, 0, 0.025f, 0.03f, 0.025f, 0xf2d060);
    ms[MS_XMAS] = done();
    bx(0, 0.5f, 0, 0.045f, 0.5f, 0.045f, 0x2a2a2a);
    ms[MS_POLE] = done();
    bx(0, 0, 0, 0.085f, 0.1f, 0.012f, 0xffffff);
    ms[MS_PATCH] = done();
    for (int p = 0; p < 4; p++) { build_dog(p); dog_mesh[p] = done(); }
    bx(0, 0.06f, 0.11f, 0.025f, 0.025f, 0.13f, 0xffffff);
    dog_tail = done();
    for (int p = 0; p < 4; p++) { build_cat(p); cat_mesh[p] = done(); }
    bx(0, 0, 0.12f, 0.012f, 0.012f, 0.13f, 0xffffff);
    cat_tail = done();
    meshes = true;
}

/* models whose size comes from the house file */
static void build_device_mesh(Dev *d)
{
    if (d->kind == DK_TANK) {
        float w = d->a, h = d->b, dp = d->c, stand = d->p.y - 0.12f;
        bx(0, -stand / 2, 0, w / 2 + 0.04f, stand / 2, dp / 2 + 0.04f, 0x3a2a20);
        bx(0, 0.02f, 0, w / 2 - 0.01f, 0.02f, dp / 2 - 0.01f, 0xc8b490);
        bx(0, h + 0.02f, 0, w / 2 + 0.008f, 0.02f, dp / 2 + 0.008f, 0x141414);
        for (int k = 0; k < 4; k++) {
            float x = (k & 1 ? 1 : -1) * w / 2, z = (k & 2 ? 1 : -1) * dp / 2;
            bx(x, h / 2, z, 0.006f, h / 2, 0.006f, 0x141414);
        }
        bx(0, 0.006f, dp / 2, w / 2, 0.006f, 0.006f, 0x141414); bx(0, 0.006f, -dp / 2, w / 2, 0.006f, 0.006f, 0x141414);
        for (int k = 0; k < 5; k++)
            bx(-w * 0.35f + k * w * 0.17f, 0.06f + (k % 3) * 0.02f, -dp * 0.25f + (k % 2) * dp * 0.2f, 0.012f, 0.04f + (k % 3) * 0.025f, 0.012f,
               k % 2 ? 0x3f8a3a : 0x2f6a2a);
        bx(w * 0.3f, 0.06f, dp * 0.1f, 0.04f, 0.03f, 0.03f, 0x6a6a6a);   // a rock
    } else if (d->kind == DK_TV) {
        bx(0, 0, -0.03f, d->a / 2 + 0.012f, d->b / 2 + 0.012f, 0.022f, 0x141416);
        bx(0, -d->b / 2 - 0.006f, -0.006f, 0.04f, 0.004f, 0.003f, 0xe0e0e0);   // a status light
    } else if (d->kind == DK_BLINDS) {
        int n = (int)(d->b / 0.04f);
        bx(0, -0.015f, 0, d->a / 2 + 0.01f, 0.015f, 0.03f, 0xf2efe8);
        for (int k = 0; k < n; k++) bx(0, -0.04f - k * 0.04f, 0, d->a / 2, 0.003f, 0.024f, 0xece8e0);
    } else if (d->kind == DK_STRING) {
        // poles at the corners, strings sagging between them and across the middle
        float hw = d->a / 2, hd = d->b / 2, h = d->c;
        Vector3 c[4] = { { -hw, h, -hd }, { hw, h, -hd }, { hw, h, hd }, { -hw, h, hd } };
        int pairs[6][2] = { { 0, 1 }, { 1, 2 }, { 2, 3 }, { 3, 0 }, { 0, 2 }, { 1, 3 } };
        d->nbulbs = 0;
        for (int e = 0; e < 6; e++) {
            Vector3 a = c[pairs[e][0]], b = c[pairs[e][1]];
            int seg = 7;
            for (int k = 0; k < seg; k++) {
                float t0 = (float)k / seg, t1 = (float)(k + 1) / seg;
                Vector3 p0 = Vector3Lerp(a, b, t0), p1 = Vector3Lerp(a, b, t1);
                p0.y -= 0.6f * 4 * t0 * (1 - t0); p1.y -= 0.6f * 4 * t1 * (1 - t1);
                Vector3 m = Vector3Lerp(p0, p1, 0.5f), dv = Vector3Subtract(p1, p0);
                float len = Vector3Length(dv);
                if (L.n < (int)(sizeof L.b / sizeof L.b[0]))   // long axis x, tilted by roll, turned by yaw
                    L.b[L.n++] = (BoxDef){ m.x, m.y, m.z, len / 2 + 0.002f, 0.005f, 0.005f, atan2f(-dv.z, dv.x), asinf(dv.y / len), 26, 26, 26, 255 };
                if (d->nbulbs < 40) d->bulbs[d->nbulbs++] = (Vector3){ p1.x, p1.y - 0.05f, p1.z };
            }
        }
        for (int k = 0; k < 4; k++) bx(c[k].x, h / 2, c[k].z, 0.045f, h / 2 + 0.05f, 0.045f, 0x2a2a2a);
    } else return;
    d->mesh = done();
}

// ---------------------------------------------------------------- fish

#define MAX_FISH 8
static struct { Vector3 p, goal; float yaw, t; } fish[MAX_FISH];
static int nfish;
static int tank = -1;
static const Color fish_col[MAX_FISH] = {
    { 28, 28, 30, 255 }, { 250, 160, 40, 255 }, { 236, 236, 230, 255 }, { 28, 28, 30, 255 },
    { 200, 205, 210, 255 }, { 250, 120, 30, 255 }, { 236, 236, 230, 255 }, { 40, 40, 44, 255 },
};

static Vector3 tank_spot(const Dev *d, bool fed)
{
    float w = d->a, h = d->b, dp = d->c;
    return (Vector3){ frand(-w / 2 + 0.04f, w / 2 - 0.04f), fed ? frand(h - 0.06f, h - 0.03f) : frand(0.07f, h - 0.06f),
                      frand(-dp / 2 + 0.035f, dp / 2 - 0.035f) };
}

static void fish_tick(float dt)
{
    if (tank < 0) return;
    Dev *d = &devs[tank];
    feed_t = fmaxf(0, feed_t - dt);
    for (int i = 0; i < nfish; i++) {
        Vector3 to = Vector3Subtract(fish[i].goal, fish[i].p);
        float dist = Vector3Length(to);
        fish[i].t -= dt;
        if (dist < 0.012f || fish[i].t <= 0) {
            fish[i].goal = tank_spot(d, feed_t > 0);
            fish[i].t = frand(2, 6);
            continue;
        }
        float speed = feed_t > 0 ? 0.12f : 0.045f;
        float want = atan2f(to.x, to.z), diff = atan2f(sinf(want - fish[i].yaw), cosf(want - fish[i].yaw));
        fish[i].yaw += Clamp(diff, -3 * dt, 3 * dt);
        fish[i].p.x += sinf(fish[i].yaw) * speed * dt;
        fish[i].p.z += cosf(fish[i].yaw) * speed * dt;
        fish[i].p.y += Clamp(to.y, -speed * dt, speed * dt);
        fish[i].p.x = Clamp(fish[i].p.x, -d->a / 2 + 0.03f, d->a / 2 - 0.03f);
        fish[i].p.z = Clamp(fish[i].p.z, -d->c / 2 + 0.03f, d->c / 2 - 0.03f);
    }
}

// ---------------------------------------------------------------- setup and the tick

static void pets_spawn(void)
{
    Vector3 at;
    float yaw;
    bool front = home_spawn(&at, &yaw);
    npets = 0;
    for (int i = 0; i < nparams && npets < MAX_PETS; i++) {
        Param *q = &params[i];
        if (strcmp(q->key, "pet")) continue;
        Pet *a = &pets[npets];
        memset(a, 0, sizeof *a);
        a->kind = q->v[3] > 0.5f ? PET_CAT : PET_DOG;
        uint32_t c = (uint32_t)q->v[0], k = (uint32_t)q->v[1];
        a->col = (Color){ (unsigned char)(c >> 16), (unsigned char)(c >> 8), (unsigned char)c, 255 };
        a->patch = (Color){ (unsigned char)(k >> 16), (unsigned char)(k >> 8), (unsigned char)k, 255 };
        float ref = a->kind == PET_CAT ? 10.0f : 75.0f;
        a->scale = Clamp(cbrtf(fmaxf(q->v[2], 2) / ref), 0.45f, 1.5f);
        snprintf(a->name, sizeof a->name, "%s", q->text[0] && strcmp(q->text, "-") ? q->text : a->kind == PET_CAT ? "the cat" : "the dog");
        float off = 1.0f + 0.7f * npets;
        a->p = front ? (Vector3){ at.x + off, 0.1f, at.z - 0.4f * npets } : (Vector3){ origin.x + lot_w / 2 + off, 0.1f, origin.z - lot_d * 0.7f };
        a->goal = a->p;
        a->aloof = a->kind == PET_CAT ? frand(0, 20) : 0;
        npets++;
    }
}

void home_init(void)
{
    if (!loaded || !placed) return;
    if (!meshes) build_meshes();
    linked = 0;
    for (int i = 0; i < ndevs; i++) {
        Dev *d = &devs[i];
        build_device_mesh(d);
        if (d->entity[0]) linked++;
        if (d->room >= 0 && d->room < MAX_ROOMS && rooms[d->room].used) {
            HRoom *r = &rooms[d->room];
            d->reach = Clamp(hypotf(r->x1 - r->x0, r->z1 - r->z0) * 0.8f, 3.5f, 9.0f);
        } else d->reach = 5.5f;
        if (d->kind == DK_TANK && tank < 0) {
            tank = i;
            d->on = true;     // the tank light is on by day in the stock house
            float nf[1] = { 6 };
            home_param("fish", nf, 1);
            nfish = (int)Clamp(nf[0], 1, MAX_FISH);
            for (int k = 0; k < nfish; k++) { fish[k].p = tank_spot(d, false); fish[k].goal = tank_spot(d, false); fish[k].yaw = frand(0, 6.28f); }
        }
    }
    Param *q = param("link");
    if (q) { link_p = world_of(q, true); has_link = true; }
    nseats = 0;
    for (int i = 0; i < nparams && nseats < MAX_SEATS; i++)
        if (!strcmp(params[i].key, "seat")) {
            seats[nseats].p = world_of(&params[i], true);
            seats[nseats].yaw = params[i].v[3];
            seats[nseats].room = room_at((Vector3){ seats[nseats].p.x, 1, seats[nseats].p.z });
            nseats++;
        }
    pets_spawn();
    if (home_bridge_path) link_start();   // the library works without the sync; the bridge contacts nothing until asked
}

void home_tick(const Input *in0, float dt)
{
    if (!loaded || !placed) return;
    link_poll();
    Ped *pl = &peds[PLAYER];
    Input inc = *in0;
    const Input *in = &inc;
    // F at a seat sits him down (a switch panel or the TV wins where one is open)
    int a2;
    if (seat < 0 && !phone_open && mode == MODE_PLAY && pl->car < 0 && !laptop_seated() && (inc.hit & BTN_ENTER)) {
        int k = seat_near(pl->pos);
        if (k >= 0 && find_panel(pl->pos, &a2) == PN_NONE) {
            seat = k;
            inc.hit &= ~BTN_ENTER;
            sfx(S_UI, pl->pos, 0.25f, 0.8f);
        }
    }
    if (seat >= 0 && (pl->car >= 0 || mode != MODE_PLAY)) seat = -1;
    bool sub = panel == PN_MEDIA || panel == PN_RESUME;
    int arg = -1, pn = PN_NONE;
    if (phone_open && (mode == MODE_PLAY || mode == MODE_MAP) && !laptop_seated()) { pn = PN_PHONE; arg = 0; }
    else if (seat >= 0) {
        int t = tv_dev();
        if (t >= 0 && devs[t].room == seats[seat].room) { pn = PN_TV; arg = t; }   // the remote is on the sofa
    } else if (mode == MODE_PLAY && pl->car < 0 && !laptop_seated()) pn = find_panel(pl->pos, &arg);
    if (pn == PN_NONE) panel = PN_NONE;
    else if (pn == PN_PHONE) { if (panel != PN_PHONE) { panel = PN_PHONE; sel = scroll = 0; } }
    else if (!(sub && pn == PN_TV) && (pn != panel || arg != panel_arg)) { panel = pn; panel_arg = arg; sel = scroll = 0; }
    home_panel_open = panel != PN_NONE;
    if (home_panel_open) {
        build_rows();
        int n = nrows;
        if (n) {
            if (in->hit & BTN_NEXT) sel = (sel + 1) % n;
            if (in->hit & BTN_PREV) sel = (sel + n - 1) % n;
            if (sel >= n) sel = n - 1;
            if (sel < scroll) scroll = sel;
            if (sel >= scroll + 8) scroll = sel - 7;
            if (in->hit & BTN_ENTER) { act(&rows[sel]); build_rows(); }
        }
    }
    for (int i = 0; i < ndevs; i++) {
        Dev *d = &devs[i];
        float target = d->kind == DK_FAN ? d->level / 3.0f : d->kind == DK_DOOR ? 0 : d->on ? 1 : 0;
        if (d->kind == DK_DOOR) {
            float px = pl->pos.x - d->p.x, pz = pl->pos.z - d->p.z;
            Vector3 along = fabsf(cosf(d->yaw)) > 0.5f ? (Vector3){ 1, 0, 0 } : (Vector3){ 0, 0, 1 };
            float mid = d->a / 2;
            float ox = px - along.x * mid, oz = pz - along.z * mid;
            bool near = pl->car < 0 && hypotf(ox, oz) < 1.7f;
            target = d->on || near || pet_near((Vector3){ d->p.x + along.x * mid, 0, d->p.z + along.z * mid }, 1.4f) >= 0 ? 1 : 0;
        }
        float rate = d->kind == DK_FAN ? 0.6f : d->kind == DK_BLINDS ? 0.8f : 3.0f;
        d->anim += Clamp(target - d->anim, -rate * dt, rate * dt);
        if (d->kind == DK_FAN) d->spin += d->anim * 9.0f * dt;
    }
    fish_tick(dt);
    pets_tick(in, dt);
    if (tv_ended()) { tv_stop(); now_playing[0] = 0; }
    // TV sound: full in the room, muffled elsewhere in the house, faint in the yard
    float g = 0;
    for (int i = 0; i < ndevs; i++) {
        if (devs[i].kind != DK_TV) continue;
        float dd = Vector3Distance(pl->pos, devs[i].p);
        int r = room_at((Vector3){ pl->pos.x, 1, pl->pos.z });
        g = r == devs[i].room ? 0.7f : r >= 0 ? 0.25f : 0.08f;
        g *= Clamp(1.4f - dd / 14.0f, 0, 1);
    }
    tv_gain = laptop_seated() ? g * 0.4f : g;
    bool in_room = false;
    for (int i = 0; i < ndevs; i++)
        if (devs[i].kind == DK_TV && room_at((Vector3){ pl->pos.x, 1, pl->pos.z }) == devs[i].room) in_room = true;
    movie_watch(dt, now_playing, in_room && tv_active() && !tv_paused());
}

// ---------------------------------------------------------------- drawing

static Matrix at(Vector3 p, float yaw) { return MatrixMultiply(MatrixRotateY(yaw), MatrixTranslate(p.x, p.y, p.z)); }

static void glow_h(Vector3 c, float hx, float hz, float y, Vector4 col)
{
    fx_glow_quad((Vector3){ c.x - hx, y, c.z - hz }, (Vector3){ c.x + hx, y, c.z - hz }, (Vector3){ c.x + hx, y, c.z + hz },
                 (Vector3){ c.x - hx, y, c.z + hz }, col);
}

static void glow_box(Vector3 c, float h, Vector4 col)
{
    glow_h(c, h, h, c.y - h, col);
    fx_glow_quad((Vector3){ c.x - h, c.y - h, c.z + h }, (Vector3){ c.x + h, c.y - h, c.z + h }, (Vector3){ c.x + h, c.y + h, c.z + h },
                 (Vector3){ c.x - h, c.y + h, c.z + h }, col);
    fx_glow_quad((Vector3){ c.x - h, c.y - h, c.z - h }, (Vector3){ c.x + h, c.y - h, c.z - h }, (Vector3){ c.x + h, c.y + h, c.z - h },
                 (Vector3){ c.x - h, c.y + h, c.z - h }, col);
    fx_glow_quad((Vector3){ c.x + h, c.y - h, c.z - h }, (Vector3){ c.x + h, c.y - h, c.z + h }, (Vector3){ c.x + h, c.y + h, c.z + h },
                 (Vector3){ c.x + h, c.y + h, c.z - h }, col);
    fx_glow_quad((Vector3){ c.x - h, c.y - h, c.z - h }, (Vector3){ c.x - h, c.y - h, c.z + h }, (Vector3){ c.x - h, c.y + h, c.z + h },
                 (Vector3){ c.x - h, c.y + h, c.z - h }, col);
}

static Texture2D idle_tex;

static void tv_corners(const Dev *d, Vector3 *q)
{
    Vector3 r = { cosf(d->yaw), 0, -sinf(d->yaw) }, f = { sinf(d->yaw), 0, cosf(d->yaw) };
    Vector3 c = Vector3Add(d->p, Vector3Scale(f, 0.0015f));
    float hw = d->a / 2, hh = d->b / 2;
    q[0] = (Vector3){ c.x - r.x * hw, c.y + hh, c.z - r.z * hw };
    q[1] = (Vector3){ c.x + r.x * hw, c.y + hh, c.z + r.z * hw };
    q[2] = (Vector3){ c.x + r.x * hw, c.y - hh, c.z + r.z * hw };
    q[3] = (Vector3){ c.x - r.x * hw, c.y - hh, c.z - r.z * hw };
}

static void make_idle(void)
{
    Image im = GenImageGradientLinear(TV_W, TV_H, 0, (Color){ 18, 26, 44, 255 }, (Color){ 6, 10, 18, 255 });
    static const Color tiles[5] = { { 0, 164, 220, 255 }, { 170, 92, 195, 255 }, { 240, 150, 40, 255 }, { 70, 170, 110, 255 }, { 210, 60, 70, 255 } };
    for (int k = 0; k < 5; k++) ImageDrawRectangle(&im, 24 + k * 70, 120, 60, 40, tiles[k]);
    ImageDrawText(&im, "Jellyfin", 24, 40, 30, (Color){ 230, 236, 245, 255 });
    ImageDrawText(&im, "Stand in front of the TV to pick something", 24, 84, 10, (Color){ 170, 180, 196, 255 });
    idle_tex = LoadTextureFromImage(im);
    SetTextureFilter(idle_tex, TEXTURE_FILTER_BILINEAR);
    UnloadImage(im);
}

void home_frame(void)
{
    if (!loaded || !placed) return;
    tv_update();
    if (Vector3Distance(cam.position, (Vector3){ origin.x + lot_w / 2, 1, origin.z - lot_d / 2 }) > 140) return;
    for (int i = 0; i < ndevs; i++) {
        Dev *d = &devs[i];
        float k = d->kind == DK_FAN || d->kind == DK_BLINDS || d->kind == DK_DOOR ? 0 : d->anim * d->bright;
        if (k < 0.01f) continue;
        switch (d->kind) {
        case DK_LIGHT: {
            bool tube = d->b > 1.5f, pend = d->b > 0.5f && !tube;
            Vector3 lp = { d->p.x, d->p.y - (pend ? 0.9f : 0.35f), d->p.z };
            light_add(lp, tube ? (Vector3){ 1.3f * k, 1.45f * k, 1.6f * k } : (Vector3){ 1.6f * k, 1.25f * k, 0.85f * k }, d->reach);
            if (tube) glow_h(d->p, 0.55f, 0.08f, d->p.y - 0.085f, (Vector4){ 2.2f * k, 2.4f * k, 2.6f * k, 1 });
            else if (pend) glow_h(d->p, 0.14f, 0.14f, d->p.y - 0.875f, (Vector4){ 2.6f * k, 2.0f * k, 1.2f * k, 1 });
            else glow_h(d->p, 0.16f, 0.16f, d->p.y - 0.075f, (Vector4){ 1.9f * k, 1.6f * k, 1.1f * k, 1 });
            break;
        }
        case DK_LAMP: {
            float top = d->b > 1.5f ? 0 : d->b > 0.5f ? 1.42f : 0.34f;
            Vector3 lp = { d->p.x, d->p.y + top, d->p.z };
            if (d->b > 1.5f) {
                Vector3 f = { sinf(d->yaw), 0, cosf(d->yaw) };
                lp = Vector3Add(lp, Vector3Scale(f, 0.1f));
                glow_box((Vector3){ lp.x, lp.y - 0.02f, lp.z }, 0.06f, (Vector4){ 1.8f * k, 1.4f * k, 0.8f * k, 1 });
                light_add(Vector3Add(lp, Vector3Scale(f, 0.4f)), (Vector3){ 1.3f * k, 1.0f * k, 0.65f * k }, 6);
            } else {
                glow_box(lp, d->b > 0.5f ? 0.17f : 0.12f, (Vector4){ 0.9f * k, 0.72f * k, 0.45f * k, 1 });
                light_add(lp, (Vector3){ 1.0f * k, 0.78f * k, 0.5f * k }, 3.2f);
            }
            break;
        }
        case DK_TANK: {
            Vector3 c = { d->p.x, d->p.y + d->b * 0.5f, d->p.z };
            light_add(Vector3Add(c, (Vector3){ 0, 0.3f, 0 }), (Vector3){ 0.25f * k, 0.55f * k, 0.8f * k }, 1.8f);
            Vector3 r = { cosf(d->yaw), 0, -sinf(d->yaw) };
            glow_h((Vector3){ c.x, 0, c.z }, fabsf(r.x) * d->a / 2 + fabsf(r.z) * 0.02f, fabsf(r.z) * d->a / 2 + fabsf(r.x) * 0.02f,
                   d->p.y + d->b - 0.005f, (Vector4){ 1.2f * k, 1.5f * k, 1.7f * k, 1 });
            break;
        }
        case DK_XMAS: {
            static const Vector3 cols[4] = { { 3, 0.4f, 0.3f }, { 0.4f, 2.6f, 0.6f }, { 3, 2.2f, 0.4f }, { 0.6f, 0.9f, 3 } };
            for (int b = 0; b < 12; b++) {
                float a = b * 2.4f, y = 0.1f + (b % 6) * 0.065f, r = 0.2f - (b % 6) * 0.03f + 0.012f;
                Vector3 p = { d->p.x + sinf(a) * r, d->p.y + y, d->p.z + cosf(a) * r };
                float tw = 0.6f + 0.4f * sinf(game_s * 3 + b);
                glow_box(p, 0.012f, (Vector4){ cols[b & 3].x * tw * k, cols[b & 3].y * tw * k, cols[b & 3].z * tw * k, 1 });
            }
            light_add((Vector3){ d->p.x, d->p.y + 0.3f, d->p.z }, (Vector3){ 0.6f * k, 0.45f * k, 0.3f * k }, 2.0f);
            break;
        }
        case DK_STRING: {
            for (int b = 0; b < d->nbulbs; b++) {
                Vector3 p = Vector3Add(d->p, d->bulbs[b]);
                glow_box(p, 0.018f, (Vector4){ 1.7f * k, 1.15f * k, 0.5f * k, 1 });
            }
            for (int b = 0; b < 3; b++)
                light_add(Vector3Add(d->p, (Vector3){ (b - 1) * d->a * 0.3f, d->c - 0.4f, 0 }), (Vector3){ 1.0f * k, 0.72f * k, 0.38f * k }, 6);
            break;
        }
        case DK_TV: {
            Vector3 f = { sinf(d->yaw), 0, cosf(d->yaw) };
            float fl = tv_active() ? 0.7f + 0.3f * sinf(game_s * 7.1f) * sinf(game_s * 2.3f) : 0.5f;
            light_add(Vector3Add(d->p, Vector3Scale(f, 1.2f)), (Vector3){ 0.35f * fl, 0.42f * fl, 0.6f * fl }, 4.5f);
            break;
        }
        default: break;
        }
    }
    if (has_link) {
        Vector4 c = sync_on ? (Vector4){ 0.2f, 3.0f, 0.8f, 1 } : (Vector4){ 1.2f, 1.0f, 0.6f, 1 };
        glow_box((Vector3){ link_p.x, link_p.y + 0.07f, link_p.z }, 0.012f, c);
    }
}

/* models in a room follow its lights: dim at night until one is on, like the walls (render.c) */
static Color room_tint(int room)
{
    if (room < 0) return WHITE;
    bool lit = false;
    for (int i = 0; i < ndevs && !lit; i++)
        lit = devs[i].room == room && (devs[i].kind == DK_LIGHT || (devs[i].kind == DK_LAMP && devs[i].b < 1.5f)) && devs[i].anim > 0.3f;
    unsigned char k = (unsigned char)(255 * (lit ? 1 : Lerp(1, 0.22f, r_night)));
    return (Color){ k, k, k, 255 };
}

void home_draw(int pass)
{
    if (!loaded || !placed || !meshes) return;
    Vector3 mid = { origin.x + lot_w / 2, 1, origin.z - lot_d / 2 };
    if (Vector3Distance(cam.position, mid) > 160) return;
    for (int i = 0; i < npets; i++) {
        Pet *a = &pets[i];
        bool cat = a->kind == PET_CAT;
        int pose = a->state == 2 ? 3 : a->state == 1 ? 1 + ((int)(a->phase * 1.6f) & 1) : 0;
        Matrix M = MatrixMultiply(MatrixMultiply(MatrixScale(a->scale, a->scale, a->scale), MatrixRotateY(a->yaw)),
                                  MatrixTranslate(a->p.x, a->p.y, a->p.z));
        draw_mesh(cat ? cat_mesh[pose] : dog_mesh[pose], M, a->col, MAT_PROP);
        float wag = sinf(game_s * (a->wag > 0 ? 22.0f : cat ? 2.0f : 7.0f)) * (a->wag > 0 || a->state == 1 ? 0.7f : 0.25f);
        Matrix T;
        if (cat)   // tail up when walking, curled on the floor when sitting
            T = MatrixMultiply(MatrixMultiply(MatrixRotateX(a->state == 2 ? -0.05f : -1.1f), MatrixRotateY(PI + wag * (a->state == 2 ? 1.6f : 0.5f))),
                               MatrixTranslate(0, a->state == 2 ? 0.03f : 0.22f, a->state == 2 ? -0.14f : -0.16f));
        else
            T = MatrixMultiply(MatrixMultiply(MatrixRotateX(a->state == 2 ? 0.2f : -0.55f), MatrixRotateY(PI + wag)),
                               MatrixTranslate(0, a->state == 2 ? 0.2f : 0.62f, a->state == 2 ? -0.3f : -0.37f));
        draw_mesh(cat ? cat_tail : dog_tail, MatrixMultiply(T, M), a->col, MAT_PROP);
        if (pass == PASS_MAIN && ColorToInt(a->patch) != ColorToInt(a->col)) {   // a chest patch or bib
            Matrix P = cat ? MatrixMultiply(MatrixScale(0.45f, 0.5f, 1), MatrixTranslate(0, a->state == 2 ? 0.21f : 0.2f, a->state == 2 ? 0.135f : 0.172f))
                           : MatrixTranslate(0, a->state == 2 ? 0.55f : 0.52f, a->state == 2 ? 0.37f : 0.386f);
            draw_mesh(ms[MS_PATCH], MatrixMultiply(P, M), a->patch, MAT_PROP);
        }
    }
    if (pass != PASS_MAIN) return;
    for (int i = 0; i < ndevs; i++) {
        Dev *d = &devs[i];
        switch (d->kind) {
        case DK_LIGHT:
            draw_mesh(ms[d->b > 1.5f ? MS_TUBE : d->b > 0.5f ? MS_PENDANT : MS_FLUSH], at(d->p, d->yaw), room_tint(d->room), MAT_PROP);
            break;
        case DK_FAN:
            draw_mesh(ms[MS_FAN], at(d->p, 0), room_tint(d->room), MAT_PROP);
            draw_mesh(ms[MS_BLADES], at(d->p, d->spin), room_tint(d->room), MAT_PROP);
            break;
        case DK_LAMP: draw_mesh(ms[d->b > 1.5f ? MS_PORCH : d->b > 0.5f ? MS_FLOOR : MS_LAMP], at(d->p, d->yaw), d->b > 1.5f ? WHITE : room_tint(d->room), MAT_PROP); break;
        case DK_XMAS: draw_mesh(ms[MS_XMAS], at(d->p, 0), room_tint(d->room), MAT_PROP); break;
        case DK_TANK:
        case DK_STRING:
            draw_mesh(d->mesh, at(d->p, d->yaw), d->kind == DK_TANK ? room_tint(d->room) : WHITE, MAT_PROP);
            break;
        case DK_BLINDS: {
            float s = Lerp(0.08f, 1.0f, d->anim);
            Matrix M = MatrixMultiply(MatrixScale(1, s, 1), at(d->p, d->yaw));
            draw_mesh(d->mesh, M, room_tint(d->room), MAT_PROP);
            break;
        }
        case DK_DOOR: {
            Vector3 along = fabsf(cosf(d->yaw)) > 0.5f ? (Vector3){ 1, 0, 0 } : (Vector3){ 0, 0, 1 };
            Vector3 in = { -sinf(d->yaw), 0, -cosf(d->yaw) };
            float base = along.x > 0.5f ? 0 : -PI / 2;
            bool french = d->c > 0.5f;
            float w = french ? d->a / 2 : d->a;
            for (int leaf = 0; leaf < (french ? 2 : 1); leaf++) {
                Vector3 hinge = leaf ? Vector3Add(d->p, Vector3Scale(along, d->a)) : d->p;
                float b0 = base + (leaf ? PI : 0);
                // swing toward the inside
                Vector3 tip = { cosf(b0 + 0.5f), 0, -sinf(b0 + 0.5f) };
                float dir = Vector3DotProduct(tip, in) > Vector3DotProduct((Vector3){ cosf(b0 - 0.5f), 0, -sinf(b0 - 0.5f) }, in) ? 1 : -1;
                float ang = b0 + dir * d->anim * 1.45f;
                Matrix M = MatrixMultiply(MatrixMultiply(MatrixScale(w, d->b, 0.045f), MatrixRotateY(ang)), MatrixTranslate(hinge.x, hinge.y, hinge.z));
                draw_mesh(ms[french ? MS_FRENCH : MS_DOOR], M, WHITE, MAT_PROP);
            }
            break;
        }
        case DK_TV: {
            draw_mesh(d->mesh, at(d->p, d->yaw), room_tint(d->room), MAT_PROP);
            if (!d->on) break;
            if (!idle_tex.id) make_idle();
            Vector3 q[4];
            tv_corners(d, q);
            unsigned t = tv_texture();
            draw_screen(q, t ? t : idle_tex.id, t ? 1.4f : 0.9f);
            break;
        }
        default: break;
        }
    }
    if (tank >= 0) {
        Dev *d = &devs[tank];
        Matrix T = at(d->p, d->yaw);
        for (int i = 0; i < nfish; i++) {
            float wig = sinf(game_s * 9 + i) * 0.25f;
            Matrix F = MatrixMultiply(MatrixMultiply(MatrixRotateY(fish[i].yaw + wig), MatrixTranslate(fish[i].p.x, fish[i].p.y, fish[i].p.z)), T);
            draw_mesh(ms[MS_FISH], F, fish_col[i], MAT_PROP);
        }
        // the water: faint, brighter with the light on
        float k = 0.12f + 0.25f * d->anim;
        Vector3 r = { cosf(d->yaw), 0, -sinf(d->yaw) }, f = { sinf(d->yaw), 0, cosf(d->yaw) };
        Vector3 c = Vector3Add(d->p, Vector3Scale(f, d->c / 2 + 0.002f));
        float hw = d->a / 2, y0 = d->p.y + 0.01f, y1 = d->p.y + d->b * 0.93f;
        fx_glow_quad((Vector3){ c.x - r.x * hw, y1, c.z - r.z * hw }, (Vector3){ c.x + r.x * hw, y1, c.z + r.z * hw },
                     (Vector3){ c.x + r.x * hw, y0, c.z + r.z * hw }, (Vector3){ c.x - r.x * hw, y0, c.z - r.z * hw },
                     (Vector4){ 0.05f * k, 0.16f * k, 0.22f * k, 1 });
    }
}

void home_dog_draw(Vector3 p, float yaw, Color col, float scale, float wag)
{
    if (!meshes) build_meshes();
    Matrix M = MatrixMultiply(MatrixMultiply(MatrixScale(scale, scale, scale), MatrixRotateY(yaw)), MatrixTranslate(p.x, p.y, p.z));
    draw_mesh(dog_mesh[0], M, col, MAT_PROP);
    Matrix T = MatrixMultiply(MatrixMultiply(MatrixRotateX(-0.55f), MatrixRotateY(PI + sinf(game_s * 9.0f) * wag)),
                              MatrixTranslate(0, 0.62f, -0.37f));
    draw_mesh(dog_tail, MatrixMultiply(T, M), col, MAT_PROP);
}

void home_draw2d(int w, int h)
{
    if (!loaded || !placed || home_panel_open || seat >= 0 || mode != MODE_PLAY || camera_drone_active()) return;
    Ped *pl = &peds[PLAYER];
    if (pl->car >= 0 || laptop_seated()) return;
    int k = pet_near(pl->pos, 1.5f), s0 = seat_near(pl->pos);
    char t[64];
    if (s0 >= 0) snprintf(t, sizeof t, "F: sit down");
    else if (k >= 0) snprintf(t, sizeof t, "F: pet %s", pets[k].name);
    else return;
    DrawText(t, (w - MeasureText(t, 24)) / 2, h * 2 / 3, 24, RAYWHITE);
}

// ---------------------------------------------------------------- script cues, for tests

static Dev *named(const char *name)
{
    for (int i = 0; i < ndevs; i++) if (!strcasecmp(devs[i].name, name)) return &devs[i];
    return NULL;
}

bool home_script(const char *line)
{
    char cmd[16] = "", rest[112] = "";
    sscanf(line, "%15s %111[^\n]", cmd, rest);
    if (!loaded) return true;
    if (!strcmp(cmd, "toggle") || !strcmp(cmd, "fan")) {
        char name[64] = "";
        int level = -1;
        if (!strcmp(cmd, "fan")) sscanf(rest, "%d %63[^\n]", &level, name);
        else snprintf(name, sizeof name, "%s", rest);
        Dev *d = named(name);
        if (!d) { fprintf(stderr, "home: no device named %s\n", name); return true; }
        if (level >= 0) { d->level = level & 3; d->on = d->level > 0; }
        else d->on = !d->on;
        d->anim = d->kind == DK_FAN ? d->level / 3.0f : d->on;
        push(d);
    } else if (!strcmp(cmd, "sync")) set_sync(!strcmp(rest, "on"));
    else if (!strcmp(cmd, "feed")) feed_t = 9;
    else if (!strcmp(cmd, "tv")) {
        char path[100] = "";
        float s = 0;
        sscanf(rest, "%99s %f", path, &s);
        tv_device_on(true);
        if (!strcmp(path, "off") || !strcmp(path, "stop")) tv_stop();
        else if (!strcmp(path, "pause")) tv_pause(true);
        else if (!strcmp(path, "resume")) tv_pause(false);
        else if (!strcmp(path, "toggle")) tv_toggle_pause();
        else if (!strcmp(path, "seek")) tv_seek(s);
        else if (strcmp(path, "on")) tv_play(path, s);
    } else if (!strcmp(cmd, "link")) {       // pretend the bridge said this line
        char buf[120];
        snprintf(buf, sizeof buf, "%s", rest);
        handle(buf);
    } else if (!strcmp(cmd, "media")) {
        link_start();
        link_send("%s", rest);
    } else if (!strcmp(cmd, "dump")) {
        for (int i = 0; i < ndevs; i++) {
            char v[40];
            dev_value(&devs[i], v, sizeof v);
            printf("home: %-24s %-8s %s\n", devs[i].name, v, devs[i].entity);
        }
        printf("home: sync %s, status: %s, tv %s at %.2f s (game %.2f s, wall %.2f s)\n", sync_on ? "on" : "off", link_status,
               tv_active() ? "playing" : "idle", tv_position(), game_s, GetTime());
        for (int i = 0; i < npets; i++)
            printf("home: pet %s (%s) at %.1f %.1f\n", pets[i].name, pets[i].kind == PET_CAT ? "cat" : "dog", pets[i].p.x, pets[i].p.z);
        fflush(stdout);
    } else if (!strcmp(cmd, "goto")) {      // stand at a device or panel: "goto link" or "goto NAME"
        Ped *p = &peds[PLAYER];
        if (!strcmp(rest, "link") && has_link) p->pos = (Vector3){ link_p.x, 0.1f, link_p.z };
        else {
            Dev *d = named(rest);
            if (d) {
                Vector3 f = { sinf(d->yaw), 0, cosf(d->yaw) };
                p->pos = Vector3Add(d->p, Vector3Scale(f, d->kind == DK_TV ? 2.2f : 0.9f));
                p->pos.y = 0.1f;
            }
        }
        p->vel = (Vector3){ 0 };
    }
    return true;
}
