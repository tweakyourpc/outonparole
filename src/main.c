#include "game.h"
#include "buzz.h"
#include "ped.h"
#include "environment.h"
#include "real_sky.h"
#include "radio.h"
#include "home.h"
#include "rlgl.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

int mode = MODE_PLAY;
bool audio_offline;
float game_s;
uint64_t ticks;

static uint32_t rng = 0x9e3779b9;
static float mode_s;
static bool quit_requested;
static int exit_code;
static bool menu_release;
static bool hide_hud;          /* --no-hud: clean frames for footage and photos */

uint32_t rnd(void)
{
    rng ^= rng << 13;
    rng ^= rng >> 17;
    rng ^= rng << 5;
    return rng;
}

float frand(float a, float b) { return a + (b - a) * (rnd() >> 8) * (1.0f / 16777216.0f); }

// scripted input: "<seconds> <cmd> [args]" per line, for tests and footage
typedef struct {
    float t; char cmd[16]; char arg[48]; float x, y, v[7];
    char rest[112];   // everything after the command, for cues with paths or names
} Cue;
static Cue *cues;
static int ncues, next_cue;
static Input script_in;
static float script_look_x, script_look_y;
static uint16_t script_tap;

static const char *btn_names[] = { "fire", "aim", "jump", "sprint", "enter", "reload", "next", "prev",
                                   "horn", "map", "pause", "cam", "radio", "crouch", "weather", "clock" };

static uint16_t btn_bit(const char *name)
{
    if (!strcmp(name, "flight")) return BTN_CLOCK | BTN_CAM;
    if (!strcmp(name, "view")) return BTN_CLOCK | BTN_RELOAD;
    if (!strcmp(name, "assist")) return BTN_CLOCK | BTN_HORN;
    if (!strcmp(name, "headlights")) return BTN_CLOCK | BTN_CROUCH;
    if (!strcmp(name, "phone")) return BTN_CLOCK | BTN_JUMP;
    for (int i = 0; i < 16; i++)
        if (!strcmp(name, btn_names[i])) return 1 << i;
    fprintf(stderr, "script: unknown button %s\n", name);
    return 0;
}

static void load_script(const char *path)
{
    FILE *f = fopen(path, "r");
    if (!f) { fprintf(stderr, "can't open %s\n", path); exit(1); }
    char line[128];
    cues = calloc(4096, sizeof *cues);
    while (fgets(line, sizeof line, f) && ncues < 4096) {
        Cue c = {0};
        if (line[0] == '#' || sscanf(line, "%f %15s", &c.t, c.cmd) < 2) continue;
        sscanf(line, "%*f %*s %47s", c.arg);
        sscanf(line, "%*f %*s %f %f", &c.x, &c.y);
        sscanf(line, "%*f %*s %f %f %f %f %f %f %f", &c.v[0], &c.v[1], &c.v[2], &c.v[3], &c.v[4], &c.v[5], &c.v[6]);
        sscanf(line, "%*f %*s %111[^\n]", c.rest);
        cues[ncues++] = c;
    }
    fclose(f);
}

static void fullscreen_toggle(void);
static const char *shot_dir = "runs";
static int shot_w, shot_h;
static bool want_shot;
static char shot_name[64];

// script time keeps running while paused, game_s doesn't
static float script_s;

static int view_named(const char *v)
{
    if (!strcmp(v, "ascii")) return VIEW_ASCII;
    if (!strcmp(v, "pixel") || !strcmp(v, "block")) return VIEW_PIXEL;
    if (!strcmp(v, "cyber")) return VIEW_CYBER;
    if (!strcmp(v, "cinematic")) return VIEW_CINEMATIC;
    return VIEW_NORMAL;
}

#ifdef COPS_TEST
/* Trailer cues. "origin seat|door|player|X Z" makes later teleport, walkto and
   drone positions relative to that point (door: the house's front door).
   "walkto X Z [PACE]" walks the player there (pace 0.55 is a stroll, 1 a jog).
   "near KIND [DIST]" stands the player DIST m from the nearest tractor,
   combine, cow, horse or the tornado, facing it. lap* cues drive the laptop. */
static Vector3 tr_origin, tr_to;
static bool tr_walk;
static float tr_pace;

static bool trailer_cue(const Cue *c)
{
    if (!strcmp(c->cmd, "origin")) {
        Vector3 door = { office_seat.x + 2.8f, 0, office_seat.z + 6.6f };
        tr_origin = !strcmp(c->arg, "seat") ? office_seat : !strcmp(c->arg, "door") ? door
                  : !strcmp(c->arg, "player") ? peds[PLAYER].pos : (Vector3){ c->x, 0, c->y };
        tr_origin.y = 0;
        printf("trailer origin %s: %.2f %.2f\n", c->arg, tr_origin.x, tr_origin.z);
        return true;
    }
    if (!strcmp(c->cmd, "teleport")) {
        peds[PLAYER].pos = (Vector3){ c->x + tr_origin.x, 0, c->y + tr_origin.z };
        peds[PLAYER].vel = (Vector3){ 0 };
        return true;
    }
    if (!strcmp(c->cmd, "walkto")) {
        tr_to = (Vector3){ c->v[0] + tr_origin.x, 0, c->v[1] + tr_origin.z };
        tr_pace = c->v[2] > 0 ? c->v[2] : 0.55f;
        tr_walk = true;
        return true;
    }
    if (!strcmp(c->cmd, "drone") || !strcmp(c->cmd, "dronemove")) {
        float v[7];
        memcpy(v, c->v, sizeof v);
        int o = !strcmp(c->cmd, "dronemove");
        v[o] += tr_origin.x; v[o + 2] += tr_origin.z; v[o + 3] += tr_origin.x; v[o + 5] += tr_origin.z;
        drone_cmd(c->cmd, v);
        return true;
    }
    if (!strcmp(c->cmd, "near")) {
        Vector3 at;
        float yaw, dist = 2.5f;
        sscanf(c->rest, "%*s %f", &dist);
        Ped *p = &peds[PLAYER];
        if (!rural_find(c->arg, p->pos, &at, &yaw)) { fprintf(stderr, "script: no %s nearby\n", c->arg); return true; }
        Vector3 away = { sinf(yaw + PI * 0.5f), 0, cosf(yaw + PI * 0.5f) };   /* beside it, not in its path */
        p->pos = (Vector3){ at.x + away.x * dist, 0, at.z + away.z * dist };
        p->vel = (Vector3){ 0 };
        cam_yaw = p->yaw = atan2f(at.x - p->pos.x, at.z - p->pos.z);
        printf("trailer near %s: at %.1f %.1f, player %.1f %.1f\n", c->arg, at.x, at.z, p->pos.x, p->pos.z);
        return true;
    }
    if (!strncmp(c->cmd, "lap", 3) && strcmp(c->cmd, "laptop")) return laptop_script(c->cmd, c->rest);
    return false;
}

static void trailer_steer(void)
{
    if (!tr_walk) return;
    Ped *p = &peds[PLAYER];
    float dx = tr_to.x - p->pos.x, dz = tr_to.z - p->pos.z, d = hypotf(dx, dz);
    if (d < 0.3f) { tr_walk = false; script_in.mx = script_in.my = 0; return; }
    float pace = fmaxf(tr_pace * fminf(1, d / 0.9f), 0.2f);
    dx /= d; dz /= d;
    script_in.my = (dx * sinf(cam_yaw) + dz * cosf(cam_yaw)) * pace;
    script_in.mx = (-dx * cosf(cam_yaw) + dz * sinf(cam_yaw)) * pace;
}
#endif

static bool script_step(Input *in)
{
    script_tap = 0;
    while (next_cue < ncues && cues[next_cue].t <= script_s + 1e-4f) {
        Cue *c = &cues[next_cue++];
#ifdef COPS_TEST
        if (trailer_cue(c)) continue;
#endif
        if (!strcmp(c->cmd, "move")) { script_in.mx = c->x; script_in.my = c->y; }
        else if (!strcmp(c->cmd, "look")) { script_look_x = c->x; script_look_y = c->y; }
        else if (!strcmp(c->cmd, "hold")) script_in.held |= btn_bit(c->arg);
        else if (!strcmp(c->cmd, "release")) script_in.held &= ~btn_bit(c->arg);
        else if (!strcmp(c->cmd, "tap")) script_tap |= btn_bit(c->arg);
        else if (!strcmp(c->cmd, "hours")) env_set_hour(c->x);
        else if (!strcmp(c->cmd, "weather")) env_set_weather(c->arg, 1);
        else if (!strcmp(c->cmd, "timescale")) env_clock_rate = Clamp(c->x, 0, 6000);
        else if (!strcmp(c->cmd, "shot")) { want_shot = true; snprintf(shot_name, sizeof shot_name, "%s", c->arg); }
        else if (!strcmp(c->cmd, "teleport")) { peds[PLAYER].pos = (Vector3){ c->x, 0, c->y }; }
        else if (!strcmp(c->cmd, "face")) { cam_yaw = peds[PLAYER].yaw = c->x; }
        else if (!strcmp(c->cmd, "respawn")) respawn(!strcmp(c->arg, "hospital") ? hospital_pos : police_pos);
        else if (!strcmp(c->cmd, "flight")) camera_drone_set(c->x != 0);
        else if (!strcmp(c->cmd, "laptop")) laptop_launch(c->arg);
        else if (!strcmp(c->cmd, "view")) render_view = view_pref = !strcmp(c->arg, "auto") ? -1 : view_named(c->arg);
        else if (!strcmp(c->cmd, "sober")) buzz_pass(c->x);
        else if (!strcmp(c->cmd, "home")) home_script(c->rest);
        else if (!strcmp(c->cmd, "unlock")) movie_car_unlock(c->arg);
        else if (!strcmp(c->cmd, "timejump")) movie_time_jump();
        else if (!strcmp(c->cmd, "fullscreen")) fullscreen_toggle();
        else if (!strcmp(c->cmd, "drink")) buzz_take(!strcmp(c->arg, "whiskey") ? DOSE_WHISKEY : !strcmp(c->arg, "joint") ? DOSE_JOINT :
                                                     !strcmp(c->arg, "edible") ? DOSE_EDIBLE : DOSE_BEER);
        else if (!strcmp(c->cmd, "quit")) { quit_requested = true; exit_code = EXIT_QUIT_APP; return false; }
        else if (!strncmp(c->cmd, "drone", 5)) drone_cmd(c->cmd, c->v);
        else if (!strcmp(c->cmd, "end")) return false;
    }
#ifdef COPS_TEST
    trailer_steer();
#endif
    *in = script_in;
    in->lx = script_look_x * DT;
    in->ly = script_look_y * DT;
    in->held |= script_tap;
    in->hit = script_tap;
    script_s += DT;
    return true;
}

static uint16_t last_held;

static Input read_input(void)
{
    Input in = {0};
    if (IsKeyDown(KEY_D)) in.mx += 1;
    if (IsKeyDown(KEY_A)) in.mx -= 1;
    if (IsKeyDown(KEY_W)) in.my += 1;
    if (IsKeyDown(KEY_S)) in.my -= 1;
    // the first frames after the cursor is captured report one big jump, which spun the camera
    static int settle;
    static bool was_hidden;
    if (IsCursorHidden() != was_hidden) { was_hidden = IsCursorHidden(); settle = 3; }
    Vector2 md = settle > 0 ? (Vector2){0} : GetMouseDelta();
    if (settle > 0) settle--;
    in.lx = md.x * 0.0025f;
    in.ly = md.y * 0.0025f;

    uint16_t h = 0;
    if (IsMouseButtonDown(MOUSE_BUTTON_LEFT)) h |= BTN_FIRE;
    if (IsMouseButtonDown(MOUSE_BUTTON_RIGHT)) h |= BTN_AIM;
    if (IsKeyDown(KEY_SPACE)) h |= BTN_JUMP;
    if (IsKeyDown(KEY_LEFT_SHIFT)) h |= BTN_SPRINT;
    if (IsKeyDown(KEY_F) || IsKeyDown(KEY_ENTER)) h |= BTN_ENTER;
    if (IsKeyDown(KEY_R)) h |= BTN_RELOAD;
    if (IsKeyDown(KEY_E) || GetMouseWheelMove() < 0) h |= BTN_NEXT;
    if (IsKeyDown(KEY_Q) || GetMouseWheelMove() > 0) h |= BTN_PREV;
    if (IsKeyDown(KEY_H)) h |= BTN_HORN;
    if (IsKeyDown(KEY_F5)) h |= BTN_CLOCK | BTN_CAM;
    if (IsKeyDown(KEY_F6)) h |= BTN_CLOCK | BTN_RELOAD;
    if (IsKeyDown(KEY_F8)) h |= BTN_CLOCK | BTN_HORN;
    if (IsKeyDown(KEY_F7)) h |= BTN_CLOCK | BTN_SPRINT;
    if (IsKeyDown(KEY_L)) h |= BTN_CLOCK | BTN_CROUCH;   // headlights: a free CLOCK combination keeps replays' 16 bits
    if (IsKeyDown(KEY_N)) h |= BTN_CLOCK | BTN_JUMP;     // his phone
    if (IsKeyDown(KEY_F3)) h |= BTN_WEATHER;
    if (IsKeyDown(KEY_F4)) h |= BTN_CLOCK;
    if (IsKeyDown(KEY_LEFT_BRACKET)) h |= BTN_CLOCK | BTN_PREV;
    if (IsKeyDown(KEY_RIGHT_BRACKET)) h |= BTN_CLOCK | BTN_NEXT;
    if (IsKeyDown(KEY_M)) h |= BTN_MAP;
    if (IsKeyDown(KEY_ESCAPE) || IsKeyDown(KEY_P)) h |= BTN_PAUSE;
    if (IsKeyDown(KEY_V)) h |= BTN_CAM;
    if (IsKeyDown(KEY_TAB)) h |= BTN_RADIO;
    if (IsKeyDown(KEY_LEFT_CONTROL) || IsKeyDown(KEY_C)) h |= BTN_CROUCH;

    if (IsGamepadAvailable(0)) {
        float sx = GetGamepadAxisMovement(0, GAMEPAD_AXIS_LEFT_X), sy = GetGamepadAxisMovement(0, GAMEPAD_AXIS_LEFT_Y);
        if (fabsf(sx) > 0.15f) in.mx = sx;
        if (fabsf(sy) > 0.15f) in.my = -sy;
        float rx = GetGamepadAxisMovement(0, GAMEPAD_AXIS_RIGHT_X), ry = GetGamepadAxisMovement(0, GAMEPAD_AXIS_RIGHT_Y);
        if (fabsf(rx) > 0.12f) in.lx += rx * 3.0f * DT;
        if (fabsf(ry) > 0.12f) in.ly += ry * 2.0f * DT;
        float rt = (GetGamepadAxisMovement(0, GAMEPAD_AXIS_RIGHT_TRIGGER) + 1) * 0.5f;
        float lt = (GetGamepadAxisMovement(0, GAMEPAD_AXIS_LEFT_TRIGGER) + 1) * 0.5f;
        if (peds[PLAYER].car >= 0) { if (rt > 0.05f || lt > 0.05f) in.my = rt - lt; }
        else {
            if (rt > 0.5f) h |= BTN_FIRE;
            if (lt > 0.5f) h |= BTN_AIM;
        }
        if (IsGamepadButtonDown(0, GAMEPAD_BUTTON_RIGHT_FACE_DOWN)) h |= BTN_JUMP;
        if (IsGamepadButtonDown(0, GAMEPAD_BUTTON_RIGHT_FACE_UP)) h |= BTN_ENTER;
        if (IsGamepadButtonDown(0, GAMEPAD_BUTTON_RIGHT_FACE_LEFT)) h |= BTN_RELOAD;
        if (IsGamepadButtonDown(0, GAMEPAD_BUTTON_RIGHT_FACE_RIGHT)) h |= BTN_SPRINT;
        if (IsGamepadButtonDown(0, GAMEPAD_BUTTON_RIGHT_TRIGGER_1)) h |= BTN_NEXT;
        if (IsGamepadButtonDown(0, GAMEPAD_BUTTON_LEFT_TRIGGER_1)) h |= BTN_PREV;
        if (IsGamepadButtonDown(0, GAMEPAD_BUTTON_LEFT_THUMB)) h |= BTN_HORN;
        if (IsGamepadButtonDown(0, GAMEPAD_BUTTON_MIDDLE_LEFT)) h |= BTN_MAP;
        if (IsGamepadButtonDown(0, GAMEPAD_BUTTON_MIDDLE_RIGHT)) h |= BTN_PAUSE;
        if (IsGamepadButtonDown(0, GAMEPAD_BUTTON_RIGHT_THUMB)) h |= BTN_CAM;
        if (IsGamepadButtonDown(0, GAMEPAD_BUTTON_LEFT_FACE_RIGHT)) h |= BTN_RADIO;
    }
    if (menu_release) {
        if (!h) menu_release = false;
        h = 0;
        in.mx = in.my = in.lx = in.ly = 0;
    }
    in.held = h;
    in.hit = h & ~last_held;
    last_held = h;
    return in;
}

/* F11: fill the monitor with an undecorated window, and put the old window back on the second press.
   raylib's ToggleBorderlessWindowed goes through a monitor mode change that some desktops (GNOME on
   XWayland) never undo, which left the game stuck full screen. */
static void fullscreen_toggle(void)
{
    static bool full;
    static Vector2 at;
    static int ww, wh;
    if (!full) {
        at = GetWindowPosition();
        ww = GetScreenWidth();
        wh = GetScreenHeight();
        int m = GetCurrentMonitor();
        Vector2 mp = GetMonitorPosition(m);
        SetWindowState(FLAG_WINDOW_UNDECORATED);
        SetWindowPosition((int)mp.x, (int)mp.y);
        SetWindowSize(GetMonitorWidth(m), GetMonitorHeight(m));
    } else {
        ClearWindowState(FLAG_WINDOW_UNDECORATED);
        SetWindowSize(ww, wh);
        SetWindowPosition((int)at.x, (int)at.y);
    }
    full = !full;
    fprintf(stderr, "window: %s %dx%d\n", full ? "full" : "windowed", GetScreenWidth(), GetScreenHeight());
}

void respawn(Vector3 at)
{
    Ped *p = &peds[PLAYER];
    buzz_reset();   // a night in the cells or the hospital sobers you up
    if (p->car >= 0) { cars[p->car].driver = -1; p->car = -1; }
    p->pos = world_safe_spawn(at);
    if (real_city_active || country_active) {
        int lane = nearest_lane(p->pos, 30);
        if (lane >= 0) {
            Vector3 d = Vector3Subtract(lanes[lane].b, lanes[lane].a);
            cam_yaw = p->yaw = atan2f(d.x, d.z);
        }
    }
    p->vel = (Vector3){0};
    p->health = 100;
    p->armor = 0;
    p->state = PS_IDLE;
    weapon_stow();
    cops_reset();
    mode = MODE_PLAY;
}

static void tick(const Input *in)
{
    Input controls = *in;
    if (in->hit & BTN_WEATHER) env_cycle_weather();
    if (in->hit & BTN_RADIO) radio_next();
    if (in->hit & BTN_CLOCK) {
        if (in->held & BTN_CAM) camera_drone_set(!camera_drone_active());
        else if (in->held & BTN_RELOAD) view_cycle();
        else if (in->held & BTN_HORN) car_easy_driving = !car_easy_driving;
        else if (in->held & BTN_SPRINT) {
            car_mouse_steer = !car_mouse_steer;
            hud_msg(car_mouse_steer ? "Mouse steering on. Hold right mouse to look around" : "Mouse steering off. A/D steer, mouse looks", 3);
        }
        else if (in->held & BTN_CROUCH) car_headlights_toggle();
        else if (in->held & BTN_JUMP) home_phone_toggle();
        else if (in->held & BTN_PREV) env_shift_hours(-1);
        else if (in->held & BTN_NEXT) env_shift_hours(1);
        else env_cycle_clock();
    }
    /* Bracket keys reuse clock+weapon bits, preserving existing 20-byte replays. */
    if (in->held & BTN_CLOCK) {
        controls.held &= ~(BTN_PREV | BTN_NEXT | BTN_CAM | BTN_RELOAD | BTN_HORN | BTN_SPRINT | BTN_CROUCH | BTN_JUMP);
        controls.hit &= ~(BTN_PREV | BTN_NEXT | BTN_CAM | BTN_RELOAD | BTN_HORN | BTN_SPRINT | BTN_CROUCH | BTN_JUMP);
    }
    in = &controls;
    if (mode == MODE_PAUSE) {
        if (in->hit & BTN_PAUSE) mode = MODE_PLAY;
        return;
    }
    if (mode == MODE_PLAY && (in->hit & BTN_PAUSE)) { mode = MODE_PAUSE; return; }

    world_tick(DT);
    env_tick(DT);
    tornado_tick(DT);
    if (!camera_drone_active()) {
        buzz_tick(in, DT);
        movie_tick(DT);
        if (movie_cutscene()) {        // a cutscene: ENTER skips it, nothing else reaches the game
            if (controls.hit & BTN_ENTER) movie_cutscene_skip();
            controls = (Input){ 0 };
        }
        if (counter_open) {   // the counter takes ENTER and NEXT/PREV
            controls.hit &= ~(BTN_ENTER | BTN_NEXT | BTN_PREV);
            controls.held &= ~(BTN_ENTER | BTN_NEXT | BTN_PREV);
        }
        if (mode == MODE_PLAY) buzz_input(&controls, DT);
        home_tick(&controls, DT);
        if (home_panel_open) {   // a switch panel takes ENTER and NEXT/PREV
            controls.hit &= ~(BTN_ENTER | BTN_NEXT | BTN_PREV);
            controls.held &= ~(BTN_ENTER | BTN_NEXT | BTN_PREV);
        }
    }
    Input parked = { .held = peds[PLAYER].car >= 0 ? BTN_JUMP : 0 };
    peds_tick(camera_drone_active() ? &parked : in, DT);
    cars_tick(DT);
    if (country_active) rural_tick(DT);
    combat_tick(camera_drone_active() ? &parked : in, DT);
    if (!country_active) jobs_tick(camera_drone_active() ? &parked : in, DT);
    if (!country_active) missions_tick(camera_drone_active() ? &parked : in, DT);
    cops_tick(DT);
    fx_tick(DT);
    audio_tick(DT);
    camera_update(in, DT);

    if (mode == MODE_DEAD || mode == MODE_BUSTED) {
        mode_s += DT;
        if (mode_s > 4.5f) {
            int fee = mode == MODE_DEAD ? 500 : 250;
            cash = cash > fee ? cash - fee : 0;
            respawn(mode == MODE_DEAD ? hospital_pos : police_pos);
        }
    } else mode_s = 0;

    game_s += DT;
    ticks++;
}

// pipes raw frames to ffmpeg, writes the mixer's output alongside, muxes at the end
typedef struct { FILE *video, *audio; char path[256], wav[256]; int w, h, fps; long samples; } Recorder;

static void wav_header(FILE *f, long samples)
{
    int32_t data = (int32_t)(samples * 4), riff = data + 36, fmt = 16, rate = 44100, byterate = rate * 4;
    int16_t pcm = 1, ch = 2, align = 4, bits = 16;
    fseek(f, 0, SEEK_SET);
    fwrite("RIFF", 1, 4, f); fwrite(&riff, 4, 1, f); fwrite("WAVEfmt ", 1, 8, f);
    fwrite(&fmt, 4, 1, f); fwrite(&pcm, 2, 1, f); fwrite(&ch, 2, 1, f); fwrite(&rate, 4, 1, f);
    fwrite(&byterate, 4, 1, f); fwrite(&align, 2, 1, f); fwrite(&bits, 2, 1, f);
    fwrite("data", 1, 4, f); fwrite(&data, 4, 1, f);
}

static void rec_open(Recorder *r, const char *path, int w, int h, int fps)
{
    char cmd[512];
    snprintf(r->path, sizeof r->path, "%s", path);
    snprintf(r->wav, sizeof r->wav, "%s.wav", path);
    r->w = w; r->h = h; r->fps = fps;
    snprintf(cmd, sizeof cmd, "ffmpeg -y -loglevel error -f rawvideo -pix_fmt rgba -s %dx%d -r %d -i - "
             "-vf vflip -c:v libx264 -preset medium -crf 16 -pix_fmt yuv420p '%s.noaudio.mp4'", w, h, fps, path);
    r->video = popen(cmd, "w");
    r->audio = fopen(r->wav, "wb");
    wav_header(r->audio, 0);
}

static void rec_frame(Recorder *r, unsigned int tex)
{
    unsigned char *px = rlReadTexturePixels(tex, r->w, r->h, RL_PIXELFORMAT_UNCOMPRESSED_R8G8B8A8);
    fwrite(px, 4, (size_t)r->w * r->h, r->video);
    RL_FREE(px);

    static float buf[44100 * 2];
    long want = (long)(44100.0 * (r->samples / 44100.0 + 1.0 / r->fps) + 0.5) - r->samples;
    audio_render(buf, (int)want);
    static int16_t pcm[44100 * 2];
    for (long i = 0; i < want * 2; i++) pcm[i] = (int16_t)(Clamp(buf[i], -1, 1) * 32767);
    fwrite(pcm, 2, want * 2, r->audio);
    r->samples += want;
}

static void rec_close(Recorder *r)
{
    pclose(r->video);
    wav_header(r->audio, r->samples);
    fclose(r->audio);
    char cmd[1024];
    snprintf(cmd, sizeof cmd, "ffmpeg -y -loglevel error -i '%s.noaudio.mp4' -i '%s' -c:v copy -c:a aac -b:a 192k "
             "-shortest '%s' && rm '%s.noaudio.mp4' '%s'", r->path, r->wav, r->path, r->path, r->wav);
    if (system(cmd) != 0) fprintf(stderr, "mux failed for %s\n", r->path);
}

static void save_shot(RenderTexture2D rt)
{
    Image img = LoadImageFromTexture(rt.texture);
    ImageFlipVertical(&img);
    char path[256];
    snprintf(path, sizeof path, "%s/%s.png", shot_dir, shot_name);
    ExportImage(img, path);
    UnloadImage(img);
    printf("shot %s at %.2f s\n", path, game_s);
    Ped *p = &peds[PLAYER];
    Vector3 pos = p->car >= 0 ? cars[p->car].pos : p->pos;
    printf("state %s: car=%d x=%.2f z=%.2f speed=%.2f\n", shot_name, p->car, pos.x, pos.z,
           p->car >= 0 ? car_speed(&cars[p->car]) : Vector3Length(p->vel));
    printf("environment %s: weather=%s hour=%.3f day=%d rate=%.0f wet=%.3f grip=%.3f\n", shot_name,
           env_weather_name(), day_hours, env_day, env_clock_rate, env_wetness, env_tire_grip());
    printf("explorer %s: drone=%d camera=%.3f,%.3f,%.3f view=%s easy=%d health=%.1f\n", shot_name,
           camera_drone_active(), cam.position.x, cam.position.y, cam.position.z, render_view_name(), car_easy_driving, p->health);
    printf("sky %s: lat=%.5f lon=%.5f sun=%.4f moon=%.4f\n", shot_name, real_sky_latitude(), real_sky_longitude(), real_sky_altitude_deg(), real_sky_moon_light());
    if (country_active) {
        int alive, cut, livestock, tractors, combines;
        rural_stats(&alive, &cut, &livestock, &tractors, &combines);
        printf("rural %s: corn=%d+%d livestock=%d tractors=%d combines=%d\n", shot_name, alive, cut, livestock, tractors, combines);
    }
    if (p->car >= 0) {
        Car *c = &cars[p->car];
        Vector3 f = car_fwd(c);
        printf("handling %s: side=%.4f spin=%.4f health=%.2f\n", shot_name, c->vel.x * f.z - c->vel.z * f.x, c->angvel.y, c->health);
    }
}

int main(int argc, char **argv)
{
    uint32_t seed = 1;
    const char *script = NULL, *replay = NULL, *record = NULL, *save_inputs = NULL;
    real_city_path = NULL;
    real_city_time = 0;
    country_active = 1;
    float seconds = 0, hours = 17.5f;
    int w = 1600, h = 900;
    bool fast = false, hidden = false, require_city = false, steer_set = false, world_set = false;
    const char *world_name = "country";
    const char *weather_name = "clear";
    float clock_rate = 60;
    bool start_drone = false;
    double sky_lat = 40.7128, sky_lon = -74.006;

    for (int i = 1; i < argc; i++) {
        const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : "";
        if (!strcmp(a, "--seed")) { seed = (uint32_t)atoi(v); i++; }
        else if (!strcmp(a, "--script")) { script = v; i++; }
        else if (!strcmp(a, "--replay")) { replay = v; i++; }
        else if (!strcmp(a, "--save-inputs")) { save_inputs = v; i++; }
        else if (!strcmp(a, "--record")) { record = v; i++; }
        else if (!strcmp(a, "--seconds")) { seconds = (float)atof(v); i++; }
        else if (!strcmp(a, "--size")) { sscanf(v, "%dx%d", &w, &h); i++; }
        else if (!strcmp(a, "--hours")) { hours = (float)atof(v); i++; }
        else if (!strcmp(a, "--sky-site")) { if (sscanf(v, "%lf,%lf", &sky_lat, &sky_lon) != 2 || !isfinite(sky_lat + sky_lon) || fabs(sky_lat) > 90 || fabs(sky_lon) > 180) return 1; i++; }
        else if (!strcmp(a, "--drone")) start_drone = true;
        else if (!strcmp(a, "--driving")) { car_easy_driving = strcmp(v, "classic") != 0; i++; }
        else if (!strcmp(a, "--steer")) { car_mouse_steer = strcmp(v, "keys") != 0; steer_set = true; i++; }
        else if (!strcmp(a, "--view")) { view_pref = !strcmp(v, "auto") ? -1 : view_named(v); render_view = view_pref < 0 ? VIEW_NORMAL : view_pref; i++; }
        else if (!strcmp(a, "--cell")) { retro_cell = !strcmp(v, "6x9") ? 1 : 0; i++; }
        else if (!strcmp(a, "--radio")) { radio_load(v); i++; }
        else if (!strcmp(a, "--home")) { home_path = v; i++; }
        else if (!strcmp(a, "--home-bridge")) { home_bridge_path = v; i++; }
        else if (!strcmp(a, "--no-hud")) hide_hud = true;
        else if (!strcmp(a, "--weather")) { weather_name = v; i++; }
        else if (!strcmp(a, "--time-scale")) { clock_rate = (float)atof(v); i++; }
        else if (!strcmp(a, "--world")) { world_name = v; world_set = true; i++; }
        else if (!strcmp(a, "--city")) { real_city_path = !strcmp(v, "none") ? NULL : v; country_active = 0; i++; }
        else if (!strcmp(a, "--city-name")) { real_city_name = v; i++; }
        else if (!strcmp(a, "--require-city")) require_city = true;
        else if (!strcmp(a, "--realdate")) { real_city_time = strtoll(v, NULL, 10); i++; }
        else if (!strcmp(a, "--shots")) { shot_dir = v; i++; }
        else if (!strcmp(a, "--debug")) { debug_parse(v); i++; }
        else if (!strcmp(a, "--fast")) fast = true;
        else if (!strcmp(a, "--hidden")) hidden = true;
        else { fprintf(stderr, "unknown option %s\n", a); return 1; }
    }
    if (world_set) {
        if (!strcmp(world_name, "country")) { country_active = 1; real_city_path = NULL; }
        else if (!strcmp(world_name, "procedural")) { country_active = 0; real_city_path = NULL; }
        else if (!strcmp(world_name, "city")) {
            country_active = 0;
            if (!real_city_path) real_city_path = "assets/osm/manhattan.osmcity";
        } else {
            fprintf(stderr, "use --world country|procedural|city\n");
            return 1;
        }
    }
    env_init();
    if (!env_set_weather(weather_name, 1) || !isfinite(clock_rate) || clock_rate < 0 || clock_rate > 6000) {
        fprintf(stderr, "use --weather clear|overcast|rain|fog|tornado and --time-scale 0..6000\n");
        return 1;
    }
    env_clock_rate = clock_rate;
    bool offscreen = record || script || replay;
    /* Scripts and replays were written for key steering; their look input must not steer. */
    if ((script || replay) && !steer_set) car_mouse_steer = false;
    shot_w = w; shot_h = h;
    audio_offline = offscreen;

    unsigned flags = FLAG_WINDOW_RESIZABLE | FLAG_MSAA_4X_HINT;
    if (!fast && !record) flags |= FLAG_VSYNC_HINT;
    if (hidden) flags |= FLAG_WINDOW_HIDDEN;
    SetConfigFlags(flags);
    SetTraceLogLevel(LOG_WARNING);
    InitWindow(offscreen ? 960 : w, offscreen ? 540 : h, "Out on Parole");
    SetExitKey(KEY_NULL);
    if (!offscreen) DisableCursor();   // macOS shrinks a too-big window itself; SetWindowSize on retina broke raylib's sizes

    rng = seed * 2654435761u + 1;
    assets_load();
    render_init();
    audio_init();
    if (country_active) home_load();
    world_build(seed);
    if (!real_city_active) {
        if (!real_city_time) {
            long long offset = (long long)round(sky_lon / 15) * 3600;
            real_city_time = ((time(NULL) + offset) / 86400) * 86400 - offset;
        }
        real_sky_configure(sky_lat, sky_lon, real_city_time);
    }
    if (require_city && !real_city_active) { CloseWindow(); return 1; }
    env_set_hour(hours);
    respawn(police_pos);
    home_init();
    if (country_active) rural_init(seed);
    if (real_city_active || country_active) cars_city_start();
    Vector3 home_at;
    float home_yaw;
    if (home_spawn(&home_at, &home_yaw)) {   // start on the front walk of his own house, facing the door
        peds[PLAYER].pos = home_at;
        cam_yaw = peds[PLAYER].yaw = home_yaw;
    }
    for (int i = 0; i < 40; i++) tick(&(Input){0}); // let traffic and people spread out
    if (start_drone) { camera_drone_set(true); camera_update(&(Input){0}, DT); }
    else hud_msg("F: enter car. F5: fly. Esc: menu and quit.", 5);
    game_s = 0;
    ticks = 0;

    FILE *inputs = NULL;
    if (replay) {
        inputs = fopen(replay, "rb");
        if (!inputs) { fprintf(stderr, "can't open %s\n", replay); return 1; }
    } else if (!script) {
        // every live session is kept next to the game, so it can be replayed and filmed later
        char path[512];
        if (!save_inputs) {
            const char *dir = TextFormat("%ssessions", GetApplicationDirectory());
            MakeDirectory(dir);
            time_t now = time(NULL);
            char stamp[32];
            strftime(stamp, sizeof stamp, "%Y%m%d-%H%M%S", localtime(&now));
            snprintf(path, sizeof path, "%s/%s.inp", dir, stamp);
            save_inputs = path;
        }
        inputs = fopen(save_inputs, "wb");
    }
    if (script) { load_script(script); buzz_parole = false; }
    if (script && save_inputs) inputs = fopen(save_inputs, "wb");   // turns a script into a replay, for testing

    Recorder rec = {0};
    RenderTexture2D rt = {0};
    if (offscreen) rt = LoadRenderTexture(shot_w, shot_h);
    if (record) rec_open(&rec, record, shot_w, shot_h, TICK_HZ);

    float acc = 0;
    bool live_ready = false;
    while (!quit_requested && !WindowShouldClose()) {
        if (!offscreen && IsKeyPressed(KEY_F2)) break;
        if (!offscreen && (IsKeyPressed(KEY_Q) && (mode == MODE_PAUSE || IsKeyDown(KEY_LEFT_CONTROL)))) {
            exit_code = EXIT_QUIT_APP; break;
        }
        if (!offscreen && mode == MODE_PAUSE) {
            int action = hud_pause_action(GetScreenWidth(), GetScreenHeight());
            if (action == PAUSE_RESUME) { mode = MODE_PLAY; menu_release = true; }
            else if (action == PAUSE_BACK) menu_release = true;   /* Esc closed the credits; don't also resume */
            else if (action == PAUSE_CITY) break;
            else if (action == PAUSE_QUIT) { exit_code = EXIT_QUIT_APP; break; }
        }
        if (offscreen) {
            Input in = {0};
            if (script && !script_step(&in)) break;
            if (script && inputs) fwrite(&in, sizeof in, 1, inputs);
            if (replay && fread(&in, sizeof in, 1, inputs) != 1) break;
            tick(&in);
            if (seconds > 0 && game_s >= seconds) break;

            if (record || want_shot) {
                laptop_update_screen();
                home_frame();
                BeginTextureMode(rt);
                render_frame(shot_w, shot_h);
                laptop_draw(shot_w, shot_h);
                home_draw2d(shot_w, shot_h);
                debug_draw();
                if (movie_cutscene()) movie_draw2d(shot_w, shot_h);
                else if (!hide_hud && !laptop_seated()) hud_draw(shot_w, shot_h);
                EndTextureMode();
                if (record) rec_frame(&rec, rt.texture.id);
                if (want_shot) { save_shot(rt); want_shot = false; }
            }
            if (!fast || ticks % 30 == 0) {   // keep the window alive, show progress
                BeginDrawing();
                ClearBackground(BLACK);
                if (rt.id) DrawTexturePro(rt.texture, (Rectangle){ 0, 0, shot_w, -shot_h },
                                          (Rectangle){ 0, 0, GetScreenWidth(), GetScreenHeight() }, (Vector2){0}, 0, WHITE);
                DrawText(TextFormat("%.1f s", game_s), 10, 10, 20, YELLOW);
                EndDrawing();
            }
            continue;
        }

        // frames and ticks don't line up, so input piles up until a tick eats it
        static Input pending;
        Input now = laptop_seated() ? laptop_input() : read_input();
        pending.mx = now.mx; pending.my = now.my; pending.held = now.held;
        pending.lx += now.lx; pending.ly += now.ly; pending.hit |= now.hit;
        acc += fminf(GetFrameTime(), 0.1f);
        while (acc >= DT) {
            if (inputs) fwrite(&pending, sizeof pending, 1, inputs);
            tick(&pending);
            pending.lx = pending.ly = 0;
            pending.hit = 0;
            acc -= DT;
        }
        /* raylib's EnableCursor recentres the pointer, so only call it on entering the menu. */
        if (mode == MODE_PAUSE || laptop_seated()) { if (IsCursorHidden()) EnableCursor(); }
        else if (!IsCursorHidden()) DisableCursor();
        if (IsKeyPressed(KEY_F11)) fullscreen_toggle();

        laptop_update_screen();
        home_frame();
        BeginDrawing();
        render_frame(GetScreenWidth(), GetScreenHeight());
        laptop_draw(GetScreenWidth(), GetScreenHeight());
        home_draw2d(GetScreenWidth(), GetScreenHeight());
        debug_draw();
        if (movie_cutscene() && mode != MODE_PAUSE) movie_draw2d(GetScreenWidth(), GetScreenHeight());
        else if ((!hide_hud && !laptop_seated()) || mode == MODE_PAUSE) hud_draw(GetScreenWidth(), GetScreenHeight());
        EndDrawing();
        if (!live_ready) { fprintf(stderr, "ready: interactive frame\n"); live_ready = true; }
    }

    if (!offscreen && WindowShouldClose()) exit_code = EXIT_QUIT_APP;
    if (record) rec_close(&rec);
    if (inputs) fclose(inputs);
    CloseWindow();
    return exit_code;
}
