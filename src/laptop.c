/* The home office laptop: sit at the desk and use real programs from this
   computer on the in-game screen. Programs run inside a private hidden X
   display (Xvfb) that the game owns; its framebuffer file is mapped and shown
   on the laptop, and the real mouse and keyboard are passed through with
   XTest. Nothing appears on the real desktop, and files the programs save are
   real files. Laptop input never reaches the game's Input, so session
   recordings hold no keystrokes. */
#include "game.h"
#include "rlgl.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

void light_add(Vector3 p, Vector3 rgb, float radius);   // render.c: declared before backlight() uses it

#define LW 1280
#define LH 800
#define DOCK 40
#define XH (LH - DOCK)

static bool seated, focus, rt_ready, show_desk = true;
static RenderTexture2D rt;
static Vector2 quad[4];        // screen corners on the game window, TL TR BR BL
static bool quad_ok;
static Vector2 cur;            // pointer on the laptop screen, laptop pixels
static bool cur_in;
static Vector3 cam_p, cam_t;
static float cam_f;
static const char *status = "";

typedef struct { char name[24]; char path[512]; int pid; unsigned long win; } App;
static App apps[30];
static int napps, front = -1;

static Rectangle tile_rect(int i)
{
    int col = i % 7, row = i / 7;
    return (Rectangle){ 66 + col * 164, 172 + row * 128, 150, 116 };
}

#ifdef __linux__
#include <dirent.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>


typedef struct {
    int x, y, width, height, border_width, depth;
    void *visual; unsigned long root;
    int klass, bit_gravity, win_gravity, backing_store;
    unsigned long backing_planes, backing_pixel;
    int save_under; unsigned long colormap; int map_installed, map_state;
    long all_event_masks, your_event_mask, do_not_propagate_mask;
    int override_redirect; void *screen;
} XWA;

static struct {
    void *(*open)(const char *);
    int (*flush)(void *);
    unsigned char (*keycode)(void *, unsigned long);
    int (*key)(void *, unsigned, int, unsigned long);
    int (*button)(void *, unsigned, int, unsigned long);
    int (*motion)(void *, int, int, int, unsigned long);
    int (*tree)(void *, unsigned long, unsigned long *, unsigned long *, unsigned long **, unsigned *);
    int (*attrs)(void *, unsigned long, XWA *);
    int (*moveresize)(void *, unsigned long, int, int, unsigned, unsigned);
    int (*raise)(void *, unsigned long);
    int (*xfree)(void *);
    void *(*on_error)(int (*)(void *, void *));
    unsigned long (*root)(void *);
} X;
static void *dpy;
static int xvfb = -1, disp;
static char fbdir[256], home[256], docs[300];
static unsigned char *fb;
static size_t fb_len;
static long fb_off, fb_bpl;
static Texture2D xtex;
static unsigned char pix[LW * XH * 4];
static float wm_s, grab_s;

static int ignore_x_error(void *d, void *e) { (void)d; (void)e; return 0; }

static bool load_x(void)
{
    static int tried;
    if (tried++) return X.open != NULL;
    void *x11 = dlopen("libX11.so.6", RTLD_NOW), *xt = dlopen("libXtst.so.6", RTLD_NOW);
    if (!x11 || !xt) return false;
    X.flush = dlsym(x11, "XFlush"); X.keycode = dlsym(x11, "XKeysymToKeycode");
    X.key = dlsym(xt, "XTestFakeKeyEvent"); X.button = dlsym(xt, "XTestFakeButtonEvent");
    X.motion = dlsym(xt, "XTestFakeMotionEvent"); X.tree = dlsym(x11, "XQueryTree");
    X.attrs = dlsym(x11, "XGetWindowAttributes"); X.moveresize = dlsym(x11, "XMoveResizeWindow");
    X.raise = dlsym(x11, "XRaiseWindow"); X.xfree = dlsym(x11, "XFree");
    X.on_error = dlsym(x11, "XSetErrorHandler"); X.root = dlsym(x11, "XDefaultRootWindow");
    X.open = dlsym(x11, "XOpenDisplay");
    return X.open && X.flush && X.keycode && X.key && X.button && X.motion && X.tree && X.attrs &&
           X.moveresize && X.raise && X.xfree && X.on_error && X.root;
}

static void quit_laptop(void)
{
    for (int i = 0; i < napps; i++) if (apps[i].pid > 0) kill(-apps[i].pid, SIGTERM);
    if (xvfb > 0) { kill(xvfb, SIGTERM); waitpid(xvfb, NULL, 0); xvfb = -1; }
    if (fbdir[0]) { char f[300]; snprintf(f, sizeof f, "%s/Xvfb_screen0", fbdir); unlink(f); rmdir(fbdir); }
}

static void find_apps(void)
{
    const char *h = getenv("HOME");
    snprintf(home, sizeof home, "%s", h ? h : "/tmp");
    snprintf(docs, sizeof docs, "%s/Documents/Out on Parole", home);
    static const char *browsers[] = { "/usr/bin/google-chrome", "/usr/bin/chromium", "/snap/bin/chromium" };
    for (int i = 0; i < 3; i++)
        if (access(browsers[i], X_OK) == 0) {
            apps[napps] = (App){ "", "", 0, 0 };
            snprintf(apps[napps].name, 24, "%s", i ? "Chromium" : "Chrome");
            snprintf(apps[napps++].path, 512, "%s", browsers[i]);
            break;
        }
    char dir[300];
    snprintf(dir, sizeof dir, "%s/Applications", home);
    DIR *d = opendir(dir);
    struct dirent *e;
    while (d && (e = readdir(d)) && napps < 30) {
        const char *dot = strstr(e->d_name, ".AppImage");
        if (!dot || dot[9]) continue;
        App *a = &apps[napps++];
        *a = (App){ "", "", 0, 0 };
        snprintf(a->path, sizeof a->path, "%s/%s", dir, e->d_name);
        /* "artcraft-launcher-0.3.2-linux.AppImage" -> "ArtCraft Launcher" */
        int n = 0;
        bool up = true;
        for (const char *c = e->d_name; c < dot && n < 23; c++) {
            if ((*c == '-' || *c == '_') && c[1] >= '0' && c[1] <= '9') break;
            if (*c == '-' || *c == '_') { a->name[n++] = ' '; up = true; continue; }
            a->name[n++] = (char)(up && *c >= 'a' && *c <= 'z' ? *c - 32 : *c);
            up = false;
        }
        for (char *craft = strstr(a->name, "craft"); craft; craft = strstr(craft + 1, "craft")) *craft = 'C';
    }
    if (d) closedir(d);
    for (int i = 0; i < napps; i++) {       // "ArtCraft Launcher" starts ArtCraft; hide the bare app
        char want[32];
        snprintf(want, sizeof want, "%s Launcher", apps[i].name);
        for (int k = 0; k < napps; k++)
            if (k != i && !strcmp(apps[k].name, want)) { apps[i--] = apps[--napps]; break; }
    }
    for (int i = 1; i < napps; i++)        // Chrome first, the rest by name
        for (int k = i; k > 1 && strcmp(apps[k - 1].name, apps[k].name) > 0; k--) {
            App t = apps[k]; apps[k] = apps[k - 1]; apps[k - 1] = t;
        }
}

extern char **environ;

/* fork + execve with everything prepared beforehand: the game has other
   threads (audio, radio, the GL driver's), so the child must not touch
   malloc or the environment before exec, or it can hang holding their locks.
   Inherited descriptors (GL, sound, the real X connection) are closed. */
static int spawn(char *const argv[], const char *dir, bool app)
{
    static char *envp[600];
    static char dsp[24];
    int n = 0;
    if (app) {
        snprintf(dsp, sizeof dsp, "DISPLAY=:%d", disp);
        envp[n++] = dsp;
        envp[n++] = "XDG_SESSION_TYPE=x11";
        envp[n++] = "GDK_BACKEND=x11";
        envp[n++] = "QT_QPA_PLATFORM=xcb";
    }
    static const char *drop[] = { "DISPLAY=", "WAYLAND_DISPLAY=", "WAYLAND_SOCKET=", "XDG_SESSION_TYPE=", "GDK_BACKEND=", "QT_QPA_PLATFORM=" };
    for (char **e = environ; *e && n < 598; e++) {
        bool skip = false;
        for (int k = 0; app && k < 6; k++) skip |= !strncmp(*e, drop[k], strlen(drop[k]));
        if (!skip) envp[n++] = *e;
    }
    envp[n] = NULL;
    int null = open("/dev/null", O_RDWR | O_CLOEXEC);
    int pid = fork();
    if (pid == 0) {
        if (app) setsid();
        prctl(PR_SET_PDEATHSIG, SIGTERM);
        if (dir && chdir(dir) != 0) { /* stay where we are */ }
        if (null >= 0) { dup2(null, 0); dup2(null, 1); dup2(null, 2); }
        for (int fd = 3; fd < 1024; fd++) close(fd);
        execve(argv[0], argv, envp);
        _exit(127);
    }
    if (null >= 0) close(null);
    return pid > 0 ? pid : 0;
}

static void start_display(void)
{
    if (xvfb > 0 || access("/usr/bin/Xvfb", X_OK) != 0) { if (xvfb <= 0) status = "Install Xvfb to use real programs"; return; }
    for (disp = 70; disp < 99; disp++) {
        char lock[64];
        snprintf(lock, sizeof lock, "/tmp/.X%d-lock", disp);
        if (access(lock, F_OK) != 0) break;
    }
    const char *run = getenv("XDG_RUNTIME_DIR");
    snprintf(fbdir, sizeof fbdir, "%s/oop-laptop-%d", run ? run : "/tmp", (int)getpid());
    mkdir(fbdir, 0700);
    char d[16], geo[32];
    snprintf(d, sizeof d, ":%d", disp);
    snprintf(geo, sizeof geo, "%dx%dx24", LW, XH);
    char *argv[] = { "/usr/bin/Xvfb", d, "-screen", "0", geo, "-fbdir", fbdir, "-nolisten", "tcp", NULL };
    xvfb = spawn(argv, NULL, false);
    if (xvfb <= 0) { xvfb = -1; status = "Could not start the laptop display"; return; }
    atexit(quit_laptop);
    Image im = GenImageColor(LW, XH, BLACK);
    xtex = LoadTextureFromImage(im);
    UnloadImage(im);
    status = "Starting...";
}

static unsigned be32(const unsigned char *p) { return (unsigned)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }

static void attach(void)
{
    if (fb || xvfb <= 0) return;
    char f[300];
    snprintf(f, sizeof f, "%s/Xvfb_screen0", fbdir);
    int fd = open(f, O_RDONLY);
    if (fd < 0) return;
    struct stat st;
    if (fstat(fd, &st) != 0 || st.st_size < 4096) { close(fd); return; }
    void *m = mmap(NULL, (size_t)st.st_size, PROT_READ, MAP_SHARED, fd, 0);
    close(fd);
    if (m == MAP_FAILED) return;
    /* Xvfb creates the file and sizes it a moment later: wait until the header describes the whole
       screen and the file holds it, or the mapping is too short and the picture never updates */
    const unsigned char *h = m;
    long off = (long)be32(h) + (long)be32(h + 76) * 12, bpl = be32(h + 48);   // header, then the colormap
    if (be32(h + 16) < LW || be32(h + 20) < XH || bpl < LW * 4 || off + bpl * XH > (long)st.st_size) {
        munmap(m, (size_t)st.st_size);
        return;
    }
    fb = m; fb_len = (size_t)st.st_size;
    fb_off = off;
    fb_bpl = bpl;
    if (!dpy && load_x()) {
        char d[16];
        snprintf(d, sizeof d, ":%d", disp);
        X.on_error(ignore_x_error);
        dpy = X.open(d);
    }
    status = dpy ? "" : "Could not reach the laptop display";
}

static void launch(int i)
{
    if (i < 0 || i >= napps || !dpy) return;
    App *a = &apps[i];
    front = i;
    show_desk = false;
    if (a->pid > 0) return;                 // already open: the window manager raises it
    mkdir(docs, 0755);
    char prof[340];
    /* a snap browser may only write under ~/snap, not hidden folders in home */
    if (!strncmp(a->path, "/snap/", 6)) snprintf(prof, sizeof prof, "--user-data-dir=%s/snap/chromium/common/outonparole-laptop", home);
    else snprintf(prof, sizeof prof, "--user-data-dir=%s/.local/share/outonparole/laptop-chrome", home);
    char *web[] = { a->path, prof, "--ozone-platform=x11", "--no-first-run", "--no-default-browser-check",
                    "--window-position=0,0", "--window-size=1280,760", "--disable-gpu", NULL };
    char *plain[] = { a->path, NULL };
    a->pid = spawn(strstr(a->path, "chrom") ? web : plain, docs, true);
    a->win = 0;
}

/* The smallest window manager that works: each program's main window fills the
   screen, other windows are kept on it, new windows belong to the program launched last, and the program in
   front gets raised. Menus and tooltips (override-redirect) are left alone. */
static void manage(void)
{
    for (int i = 0; i < napps; i++)
        if (apps[i].pid > 0 && waitpid(apps[i].pid, NULL, WNOHANG) == apps[i].pid) {
            apps[i].pid = 0; apps[i].win = 0;
            if (front == i) { front = -1; show_desk = true; }
        }
    if (!dpy) return;
    unsigned long r, parent, *kids = NULL;
    unsigned n = 0;
    if (!X.tree(dpy, X.root(dpy), &r, &parent, &kids, &n)) return;
    for (unsigned k = 0; k < n; k++) {
        XWA wa;
        if (!X.attrs(dpy, kids[k], &wa) || wa.override_redirect || wa.map_state != 2) continue;
        bool owned = false;
        for (int i = 0; i < napps; i++) owned |= apps[i].win == kids[k];
        if (!owned && front >= 0 && apps[front].pid > 0 && !apps[front].win) { apps[front].win = kids[k]; owned = true; }
        /* a program's main window is maximised, as on a real laptop; dialogs keep their size but stay on screen */
        if (owned && (wa.x != 0 || wa.y != 0 || wa.width != LW || wa.height != XH))
            X.moveresize(dpy, kids[k], 0, 0, LW, XH);
        else if (!owned && (wa.x < 0 || wa.y < 0 || wa.x + wa.width > LW || wa.y + wa.height > XH))
            X.moveresize(dpy, kids[k], 0, 0, wa.width < LW ? wa.width : LW, wa.height < XH ? wa.height : XH);
    }
    if (kids) X.xfree(kids);
    if (front >= 0 && apps[front].win) X.raise(dpy, apps[front].win);
    X.flush(dpy);
}

static void grab(void)
{
    if (!fb || fb_off + fb_bpl * XH > (long)fb_len) return;
    for (int y = 0; y < XH; y++) {
        const unsigned char *s = fb + fb_off + (long)y * fb_bpl;
        unsigned char *o = pix + (size_t)y * LW * 4;
        for (int x = 0; x < LW; x++, s += 4, o += 4) { o[0] = s[2]; o[1] = s[1]; o[2] = s[0]; o[3] = 255; }
    }
    UpdateTexture(xtex, pix);
}

static unsigned long keysym(int k)
{
    if (k >= 32 && k <= 126) return (unsigned long)(k >= 'A' && k <= 'Z' ? k + 32 : k);
    if (k >= KEY_F1 && k <= KEY_F9) return 0xffbeUL + (unsigned long)(k - KEY_F1);
    static const int ray[] = { KEY_ESCAPE, KEY_ENTER, KEY_TAB, KEY_BACKSPACE, KEY_INSERT, KEY_DELETE, KEY_RIGHT,
                               KEY_LEFT, KEY_DOWN, KEY_UP, KEY_PAGE_UP, KEY_PAGE_DOWN, KEY_HOME, KEY_END,
                               KEY_CAPS_LOCK, KEY_LEFT_SHIFT, KEY_LEFT_CONTROL, KEY_LEFT_ALT, KEY_LEFT_SUPER,
                               KEY_RIGHT_SHIFT, KEY_RIGHT_CONTROL, KEY_RIGHT_ALT, KEY_KP_ENTER };
    static const unsigned short xs[] = { 0xff1b, 0xff0d, 0xff09, 0xff08, 0xff63, 0xffff, 0xff53, 0xff51, 0xff54,
                                         0xff52, 0xff55, 0xff56, 0xff50, 0xff57, 0xffe5, 0xffe1, 0xffe3, 0xffe9,
                                         0xffeb, 0xffe2, 0xffe4, 0xffea, 0xff8d };
    for (int i = 0; i < (int)(sizeof ray / sizeof *ray); i++) if (ray[i] == k) return xs[i];
    return 0;
}

static void pass_input(bool over_app)
{
    if (!dpy) return;
    static Vector2 last = { -1, -1 };
    if (over_app && (cur.x != last.x || cur.y != last.y)) { X.motion(dpy, -1, (int)cur.x, (int)cur.y, 0); last = cur; }
    static const int mb[3] = { MOUSE_BUTTON_LEFT, MOUSE_BUTTON_MIDDLE, MOUSE_BUTTON_RIGHT };
    for (int b = 0; b < 3; b++) {
        if (over_app && IsMouseButtonPressed(mb[b])) X.button(dpy, (unsigned)b + 1, 1, 0);
        if (IsMouseButtonReleased(mb[b])) X.button(dpy, (unsigned)b + 1, 0, 0);
    }
    float wheel = GetMouseWheelMove();
    if (over_app && wheel != 0) {
        unsigned b = wheel > 0 ? 4 : 5;
        for (int k = 0; k < (int)fminf(fabsf(wheel) * 3, 9); k++) { X.button(dpy, b, 1, 0); X.button(dpy, b, 0, 0); }
    }
    for (int k = 32; k < 349; k++) {
        bool down = IsKeyPressed(k), up = IsKeyReleased(k);
        if (!down && !up) continue;
        unsigned long ks = keysym(k);
        unsigned char kc = ks ? X.keycode(dpy, ks) : 0;
        if (kc) X.key(dpy, kc, down, 0);
    }
    X.flush(dpy);
}
#else
static void find_apps(void) { status = "Real programs need the Linux build"; }
static void start_display(void) {}
static void attach(void) {}
static void manage(void) {}
static void grab(void) {}
static void launch(int i) { (void)i; }
static void pass_input(bool over_app) { (void)over_app; }
static Texture2D xtex;
static void *dpy;
#endif

bool laptop_seated(void) { return seated; }

static float key_hot[5][14];

#ifdef COPS_TEST
/* Trailer capture. A screen session recorded beforehand plays on the laptop in
   place of live programs, one frame per tick, so it stays locked to the
   script. The cursor glides over the desktop tiles, opened programs get dock
   tabs, and typing flashes keys. No Xvfb is started. */
static FILE *feed;
static Texture2D feed_tex;
static bool feed_on, scripted, fake_open[30];
static Vector2 cur_from, cur_to;
static float cur_t, cur_secs = -1, type_s;

static void feed_close(void)
{
    if (feed) pclose(feed);
    feed = NULL;
    feed_on = false;
}

static int app_named(const char *name)
{
    for (int i = 0; i < napps; i++) if (!strcasecmp(apps[i].name, name)) return i;
    return -1;
}

bool laptop_script(const char *cmd, const char *rest)
{
    scripted = true;
    if (!strcmp(cmd, "lapfeed")) {            /* lapfeed FILE [SECONDS_IN] | lapfeed off */
        feed_close();
        char path[200] = "off";
        float off = 0;
        sscanf(rest, "%199s %f", path, &off);
        if (!strcmp(path, "off")) return true;
        char c[480];
        snprintf(c, sizeof c, "ffmpeg -v error -ss %.3f -i '%s' -an -vf fps=%d,scale=%d:%d:flags=area "
                 "-f rawvideo -pix_fmt rgba - 2>/dev/null", off, path, TICK_HZ, LW, XH);
        feed = popen(c, "r");
        feed_on = feed != NULL;
        if (feed_on) show_desk = false;
        if (!feed_tex.id) { Image im = GenImageColor(LW, XH, BLACK); feed_tex = LoadTextureFromImage(im); UnloadImage(im); }
        return true;
    }
    if (!strcmp(cmd, "lapcur")) {             /* lapcur X Y SECS | lapcur NAME SECS (to its desktop tile) */
        float x, y, secs = 0.6f;
        char name[32];
        if (sscanf(rest, "%f %f %f", &x, &y, &secs) >= 2) cur_to = (Vector2){ x, y };
        else if (sscanf(rest, "%31s %f", name, &secs) >= 1 && app_named(name) >= 0) {
            Rectangle t = tile_rect(app_named(name));
            cur_to = (Vector2){ t.x + t.width * 0.55f, t.y + t.height * 0.42f };
        } else return true;
        cur_from = cur_secs < 0 ? (Vector2){ LW * 0.5f, XH * 0.6f } : cur;
        cur_t = 0;
        cur_secs = fmaxf(secs, 0.01f);
        return true;
    }
    if (!strcmp(cmd, "lapopen")) {            /* lapopen NAME: a dock tab, in front */
        int i = app_named(rest);
        if (i >= 0) { fake_open[i] = true; front = i; }
        return true;
    }
    if (!strcmp(cmd, "lapdesk")) { feed_close(); show_desk = true; return true; }
    if (!strcmp(cmd, "lapfocus")) { focus = atoi(rest) != 0; return true; }
    if (!strcmp(cmd, "laptype")) { type_s = (float)atof(rest); return true; }
    return !strcmp(cmd, "lapscripted");
}

static void script_screen(void)
{
    if (!scripted) return;
    if (feed_on && fread(pix, 1, sizeof pix, feed) == sizeof pix) UpdateTexture(feed_tex, pix);
    if (cur_secs > 0) {
        cur_t = fminf(cur_t + DT, cur_secs);
        float k = cur_t / cur_secs;
        k = k * k * (3 - 2 * k);
        cur = Vector2Lerp(cur_from, cur_to, k);
        cur_in = true;
    }
    if (type_s > 0) {
        type_s -= DT;
        if (GetRandomValue(0, 99) < 22) key_hot[GetRandomValue(0, 3)][GetRandomValue(1, 12)] = 1;
        if (GetRandomValue(0, 99) < 3) key_hot[4][4] = 1;
    }
}
#define FAKE_OPEN(i) fake_open[i]
#else
#define FAKE_OPEN(i) false
#endif


static void key_heat(void)
{
    static const char *rows[4] = { "1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM" };
    static const int first[4] = { 1, 1, 1, 2 };
    for (int r = 0; r < 4; r++)
        for (int i = 0; rows[r][i]; i++) if (IsKeyPressed(rows[r][i])) key_hot[r][first[r] + i] = 1;
    static const int keys[] = { KEY_SPACE, KEY_ENTER, KEY_BACKSPACE, KEY_TAB, KEY_ESCAPE, KEY_LEFT_SHIFT, KEY_RIGHT_SHIFT };
    static const unsigned char at[][2] = { { 4, 4 }, { 2, 12 }, { 0, 13 }, { 1, 0 }, { 0, 0 }, { 3, 0 }, { 3, 13 } };
    for (int k = 0; k < 7; k++) if (IsKeyPressed(keys[k])) key_hot[at[k][0]][at[k][1]] = 1;
}

/* RGB backlight: a rainbow wave across the keys, keys flash white as they
   are typed, and the screen and keys light the desk and the sitter. */
static void backlight(void)
{
    Vector3 pp = peds[PLAYER].pos;
    float dx = pp.x - office_seat.x, dz = pp.z - office_seat.z, t = (float)GetTime(), dt = GetFrameTime();
    if (!office_ready || dx * dx + dz * dz > 12 * 12) return;
    Vector3 a = office_keys[0], du = Vector3Scale(Vector3Subtract(office_keys[1], a), 1.0f / 14),
            dv = Vector3Scale(Vector3Subtract(office_keys[3], a), 1.0f / 5), up = { 0, 0.0007f, 0 };
    for (int r = 0; r < 5; r++)
        for (int c = 0; c < 14; c++) {
            key_hot[r][c] = fmaxf(0, key_hot[r][c] - dt * 2.5f);
            if (r == 4 && c > 4 && c < 10) continue;
            float span = r == 4 && c == 4 ? 6 : 1, h = key_hot[r][c];
            Vector3 o = Vector3Add(Vector3Add(a, up), Vector3Add(Vector3Scale(du, (float)c), Vector3Scale(dv, (float)r)));
            Vector3 p0 = Vector3Add(o, Vector3Add(Vector3Scale(du, 0.12f), Vector3Scale(dv, 0.12f)));
            Vector3 p1 = Vector3Add(o, Vector3Add(Vector3Scale(du, span - 0.12f), Vector3Scale(dv, 0.12f)));
            Vector3 p2 = Vector3Add(o, Vector3Add(Vector3Scale(du, span - 0.12f), Vector3Scale(dv, 0.88f)));
            Vector3 p3 = Vector3Add(o, Vector3Add(Vector3Scale(du, 0.12f), Vector3Scale(dv, 0.88f)));
            float hue = fmodf(c / 14.0f * 0.9f + r * 0.06f - t * 0.3f + 10, 1);
            Color k = ColorFromHSV(hue * 360, 0.9f, 1);
            Vector4 col = { Lerp(k.r / 255.0f, 1, h) * 1.3f, Lerp(k.g / 255.0f, 1, h) * 1.3f, Lerp(k.b / 255.0f, 1, h) * 1.3f, 1 };
            fx_glow_quad(p0, p1, p2, p3, col);
        }
    Vector3 sc = Vector3Scale(Vector3Add(office_screen[0], office_screen[2]), 0.5f);
    light_add(Vector3Add(sc, (Vector3){ 0, 0.05f, 0.35f }), seated ? (Vector3){ 2.4f, 2.7f, 3.4f } : (Vector3){ 0.8f, 0.9f, 1.2f }, 2.8f);
    Color w = ColorFromHSV(fmodf(0.45f - t * 0.3f + 10, 1) * 360, 0.9f, 1);
    Vector3 kc = Vector3Scale(Vector3Add(office_keys[0], office_keys[2]), 0.5f);
    light_add(Vector3Add(kc, (Vector3){ 0, 0.08f, 0.05f }), (Vector3){ w.r / 120.0f, w.g / 120.0f, w.b / 120.0f }, 1.1f);
}

bool laptop_sit(Vector3 p)
{
    if (!office_ready || seated) return false;
    float dx = p.x - office_seat.x, dz = p.z - office_seat.z;
    if (dx * dx + dz * dz > 1.6f * 1.6f) return false;
    static bool found;
    if (!found) { find_apps(); found = true; }
#ifdef COPS_TEST
    if (!scripted)
#endif
    start_display();
    seated = true;
    focus = false;
    cam_p = cam.position; cam_t = cam.target; cam_f = cam.fovy;
    return true;
}

void laptop_stand(void) { seated = false; quad_ok = false; }

void laptop_launch(const char *name)
{
    for (int i = 0; i < 30 && !dpy; i++) { attach(); if (!dpy) WaitTime(0.1); }
    for (int i = 0; i < napps; i++) if (!strcmp(apps[i].name, name)) launch(i);
}

/* Over the shoulder while working, or close up with F10, eased like a camera move. */
bool laptop_camera(Vector3 *pos, Vector3 *target, float *fov, float dt)
{
    if (!seated) return false;
    Vector3 c = Vector3Scale(Vector3Add(Vector3Add(office_screen[0], office_screen[1]),
                                        Vector3Add(office_screen[2], office_screen[3])), 0.25f);
    Vector3 f = { sinf(office_yaw), 0, cosf(office_yaw) }, r = { -f.z, 0, f.x };   // r: the sitter's right
    Vector3 wp, wt = c;
    float wf;
    if (focus) {
        wp = Vector3Subtract(c, Vector3Scale(f, 0.45f));
        wf = 31;
    } else {
        wp = Vector3Add(office_seat, (Vector3){ r.x * 0.44f - f.x * 1.15f, 0.92f, r.z * 0.44f - f.z * 1.15f });
        wt = Vector3Add(c, Vector3Scale(r, -0.05f));
        wf = 19;
    }
    float k = 1 - expf(-dt * (focus ? 5.0f : 2.2f));
    cam_p = Vector3Lerp(cam_p, wp, k);
    cam_t = Vector3Lerp(cam_t, wt, k);
    cam_f += (wf - cam_f) * k;
    *pos = cam_p; *target = cam_t; *fov = cam_f;
    return true;
}

static bool unproject(Vector2 m, Vector2 *uv)
{
    /* the quad is drawn as triangles TL-BL-BR and TL-BR-TR; invert whichever holds m */
    static const int tri[2][3] = { { 0, 3, 2 }, { 0, 2, 1 } };
    static const Vector2 tuv[4] = { { 0, 0 }, { 1, 0 }, { 1, 1 }, { 0, 1 } };
    for (int t = 0; t < 2; t++) {
        Vector2 a = quad[tri[t][0]], b = quad[tri[t][1]], c = quad[tri[t][2]];
        float d = (b.y - c.y) * (a.x - c.x) + (c.x - b.x) * (a.y - c.y);
        if (fabsf(d) < 1e-3f) continue;
        float l0 = ((b.y - c.y) * (m.x - c.x) + (c.x - b.x) * (m.y - c.y)) / d;
        float l1 = ((c.y - a.y) * (m.x - c.x) + (a.x - c.x) * (m.y - c.y)) / d, l2 = 1 - l0 - l1;
        if (l0 < -0.001f || l1 < -0.001f || l2 < -0.001f) continue;
        Vector2 ua = tuv[tri[t][0]], ub = tuv[tri[t][1]], uc = tuv[tri[t][2]];
        *uv = (Vector2){ ua.x * l0 + ub.x * l1 + uc.x * l2, ua.y * l0 + ub.y * l1 + uc.y * l2 };
        return true;
    }
    return false;
}

/* Called in place of the game's input while seated. Only F12 (stand up)
   becomes game input, so recordings and replays never see what is typed. */
Input laptop_input(void)
{
    Input in = { 0 };
    if (IsKeyPressed(KEY_F12)) { in.hit = BTN_ENTER; return in; }
    if (IsKeyPressed(KEY_F10)) focus = !focus;
    key_heat();
    Vector2 uv;
    cur_in = quad_ok && unproject(GetMousePosition(), &uv);
    if (cur_in) cur = (Vector2){ uv.x * LW, uv.y * LH };
    bool over_app = cur_in && cur.y < XH && !show_desk;
    if (cur_in && IsMouseButtonPressed(MOUSE_BUTTON_LEFT)) {
        if (cur.y >= XH) {
            if (cur.x < 140) show_desk = true;
            for (int i = 0, n = 0; i < napps; i++)
                if (apps[i].pid > 0 && cur.x >= 150 + n * 150 && cur.x < 290 + n++ * 150) launch(i);
        } else if (show_desk) {
            for (int i = 0; i < napps; i++) if (CheckCollisionPointRec(cur, tile_rect(i))) launch(i);
        }
    }
    if (!show_desk) pass_input(over_app);
    return in;
}

static void draw_desktop(void)
{
    DrawRectangleGradientV(0, 0, LW, XH, (Color){ 22, 44, 58, 255 }, (Color){ 46, 74, 62, 255 });
    DrawText("Home office", 66, 56, 44, (Color){ 240, 236, 226, 255 });
    DrawText("Real programs from this computer. Files save to Documents/Out on Parole.", 68, 112, 20, (Color){ 200, 214, 210, 255 });
    for (int i = 0; i < napps; i++) {
        Rectangle t = tile_rect(i);
        bool hot = cur_in && CheckCollisionPointRec(cur, t);
        DrawRectangleRounded(t, 0.12f, 6, hot ? (Color){ 255, 255, 255, 60 } : (Color){ 255, 255, 255, 26 });
        Color ic = { (unsigned char)(90 + (i * 53) % 140), (unsigned char)(110 + (i * 97) % 120), (unsigned char)(150 + (i * 31) % 90), 255 };
        DrawRectangleRounded((Rectangle){ t.x + 47, t.y + 12, 56, 56 }, 0.25f, 6, ic);
        DrawText(TextFormat("%c", apps[i].name[0]), (int)t.x + 64, (int)t.y + 22, 36, WHITE);
        int fs = MeasureText(apps[i].name, 18) > 140 ? 14 : 18, w = MeasureText(apps[i].name, fs);
        DrawText(apps[i].name, (int)(t.x + (t.width - w) / 2), (int)t.y + 80, fs, (Color){ 236, 236, 230, 255 });
        if (apps[i].pid > 0) DrawCircle((int)(t.x + t.width / 2), (int)t.y + 106, 4, (Color){ 120, 220, 160, 255 });
    }
    if (!napps && !status[0]) DrawText("No programs found in ~/Applications", 72, 200, 24, WHITE);
    DrawText(status, 72, XH - 54, 20, (Color){ 255, 214, 140, 255 });
    DrawText("Programs close when you quit the game, so save your work.", 72, XH - 28, 18, (Color){ 170, 184, 180, 255 });
}

void laptop_update_screen(void)
{
    backlight();
    if (!seated) return;
    if (!rt_ready) { rt = LoadRenderTexture(LW, LH); rt_ready = true; }
#ifdef COPS_TEST
    script_screen();
#endif
#ifdef __linux__
    attach();
    if ((wm_s -= GetFrameTime()) <= 0) { manage(); wm_s = 0.5f; }
    if ((grab_s -= GetFrameTime()) <= 0 && !show_desk) { grab(); grab_s = 1 / 30.0f; }
#endif
    BeginTextureMode(rt);
#ifdef COPS_TEST
    if (feed_on) DrawTexture(feed_tex, 0, 0, WHITE);
    else
#endif
    if (show_desk || !dpy) draw_desktop();
    else DrawTexture(xtex, 0, 0, WHITE);
    DrawRectangle(0, XH, LW, DOCK, (Color){ 16, 18, 22, 255 });
    DrawRectangle(8, XH + 6, 124, DOCK - 12, show_desk ? (Color){ 70, 110, 150, 255 } : (Color){ 44, 48, 56, 255 });
    DrawText("Desktop", 30, XH + 11, 20, WHITE);
    for (int i = 0, n = 0; i < napps; i++) {
        if (apps[i].pid <= 0 && !FAKE_OPEN(i)) continue;
        int x = 150 + n++ * 150;
        DrawRectangle(x, XH + 6, 140, DOCK - 12, i == front && !show_desk ? (Color){ 70, 110, 150, 255 } : (Color){ 44, 48, 56, 255 });
        DrawText(apps[i].name, x + 10, XH + 11, 20, WHITE);
    }
    DrawText("F10 closer   F12 stand up", LW - 290, XH + 12, 18, (Color){ 160, 170, 176, 255 });
    if (cur_in && (show_desk || cur.y >= XH)) DrawCircleV(cur, 5, (Color){ 255, 255, 255, 220 });
    EndTextureMode();
}

void laptop_draw(int w, int h)
{
    if (!seated) {
        Vector3 pp = peds[PLAYER].pos;
        float dx = pp.x - office_seat.x, dz = pp.z - office_seat.z;
#ifdef COPS_TEST
        if (scripted) return;
#endif
        if (office_ready && peds[PLAYER].car < 0 && dx * dx + dz * dz < 1.6f * 1.6f) {
            const char *t = "F: use the laptop";
            DrawText(t, (w - MeasureText(t, 24)) / 2, h * 2 / 3, 24, RAYWHITE);
        }
        return;
    }
    if (!rt_ready) return;
    quad_ok = true;
    for (int i = 0; i < 4; i++) {
        Vector3 d = Vector3Subtract(office_screen[i], cam.position);
        if (Vector3DotProduct(d, Vector3Subtract(cam.target, cam.position)) <= 0) quad_ok = false;
        quad[i] = GetWorldToScreenEx(office_screen[i], cam, w, h);
    }
    if (!quad_ok) return;
    rlSetTexture(rt.texture.id);
    rlBegin(RL_TRIANGLES);
    rlColor4ub(255, 255, 255, 255);
    rlTexCoord2f(0, 1); rlVertex2f(quad[0].x, quad[0].y);
    rlTexCoord2f(0, 0); rlVertex2f(quad[3].x, quad[3].y);
    rlTexCoord2f(1, 0); rlVertex2f(quad[2].x, quad[2].y);
    rlTexCoord2f(0, 1); rlVertex2f(quad[0].x, quad[0].y);
    rlTexCoord2f(1, 0); rlVertex2f(quad[2].x, quad[2].y);
    rlTexCoord2f(1, 1); rlVertex2f(quad[1].x, quad[1].y);
    rlEnd();
    rlSetTexture(0);
}
