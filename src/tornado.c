#include "game.h"
#include "environment.h"
#include <math.h>

Tornado tornado;
static bool placed;
static float alarm_s;

#define CORE 14.0f
#define REACH 70.0f
#define SPEED 10.0f

const char *compass(Vector3 d)
{
    static const char *n[8] = { "N", "NE", "E", "SE", "S", "SW", "W", "NW" };
    int k = (int)floorf(atan2f(d.x, d.z) / (PI / 4) + 0.5f);
    return n[(k % 8 + 8) % 8];
}

/* Wind is a counter-clockwise vortex with an inward pull, strongest at the
   edge of the core, carried along at the funnel's own speed. */
float tornado_wind(Vector3 p, Vector3 *wind)
{
    *wind = (Vector3){ 0 };
    if (tornado.power < 0.05f) return 0;
    float dx = p.x - tornado.p.x, dz = p.z - tornado.p.z, r = sqrtf(dx * dx + dz * dz);
    if (r > REACH || r < 0.01f) return 0;
    float fade = 1 - r / REACH;
    float v = 48 * tornado.power * (r < CORE ? r / CORE : CORE / r) * fade;
    *wind = (Vector3){ (-dz - dx * 0.35f) / r * v + tornado.dir.x * SPEED * fade, 0,
                       (dx - dz * 0.35f) / r * v + tornado.dir.z * SPEED * fade };
    return tornado.power * Clamp(1.6f - r / CORE, 0, 1);
}

static void touch_down(Vector3 f)
{
    float a = frand(0, 2 * PI), r = frand(320, 420);
    Vector4 lim = world_limits();
    tornado.p = (Vector3){ Clamp(f.x + sinf(a) * r, lim.x + 60, lim.z - 60), 0,
                           Clamp(f.z + cosf(a) * r, lim.y + 60, lim.w - 60) };
    Vector3 to = Vector3Subtract(f, tornado.p);
    float aim = atan2f(to.x, to.z) + frand(-0.1f, 0.1f);
    tornado.dir = (Vector3){ sinf(aim), 0, cosf(aim) };
    tornado.age = 0;
    hud_msg(TextFormat("TORNADO WARNING. Funnel %d m %s, heading your way", (int)Vector3Length(to),
                       compass(Vector3Negate(to))), 6);
}

void tornado_tick(float dt)
{
    bool on = env_weather() == WX_TORNADO;
    Vector3 f = camera_focus();
    if (on && !placed) { touch_down(f); placed = true; }
    tornado.power += ((on ? 1.0f : 0.0f) - tornado.power) * -expm1f(-dt / 5);
    if (!on && tornado.power < 0.02f) { tornado.power = 0; placed = false; return; }

    tornado.age += dt;
    float turn = sinf(tornado.age * 0.13f) * 0.015f * dt, c = cosf(turn), s = sinf(turn);
    tornado.dir = (Vector3){ tornado.dir.x * c + tornado.dir.z * s, 0, tornado.dir.z * c - tornado.dir.x * s };
    tornado.p = Vector3Add(tornado.p, Vector3Scale(tornado.dir, SPEED * dt));
    Vector4 lim = world_limits();
    if (tornado.p.x < lim.x + 40 || tornado.p.x > lim.z - 40) tornado.dir.x = -tornado.dir.x;
    if (tornado.p.z < lim.y + 40 || tornado.p.z > lim.w - 40) tornado.dir.z = -tornado.dir.z;
    tornado.p.y = fmaxf(ground_y(tornado.p.x, tornado.p.z), 0);

    Vector3 to = Vector3Subtract(f, tornado.p);
    float d = sqrtf(to.x * to.x + to.z * to.z);
    if (on && d > 900 && to.x * tornado.dir.x + to.z * tornado.dir.z < 0) touch_down(f);   // gone; another forms
    if (d < 140) fx_shake(dt * 3 * tornado.power * (1 - d / 140));
    if ((alarm_s -= dt) <= 0 && tornado.power > 0.4f) { ped_alarm(tornado.p, 160, -1); alarm_s = 2; }
    cars_wind(dt);
    peds_wind(dt);
}
