#include "environment.h"
#include <math.h>
#include <string.h>

float env_cloud, env_rain, env_fog, env_wetness;
float env_clock_rate = 60;
int env_day;
static int weather;
static double clock_hour;
static const struct { const char *name; float cloud, rain, fog; } presets[WX_COUNT] = {
    { "clear", 0, 0, 0 }, { "overcast", 1, 0, 0.15f },
    { "rain", 0.9f, 1, 0.25f }, { "fog", 0.7f, 0, 1 }, { "tornado", 1, 0.55f, 0.2f },
};

void env_init(void)
{
    weather = WX_CLEAR;
    env_cloud = env_rain = env_fog = env_wetness = 0;
    env_day = 0;
    env_clock_rate = 60;
    clock_hour = day_hours;
}

int env_weather(void) { return weather; }
const char *env_weather_name(void) { return presets[weather].name; }

int env_set_weather(const char *name, int immediate)
{
    for (int i = 0; i < WX_COUNT; i++) {
        if (strcmp(name, presets[i].name)) continue;
        weather = i;
        if (immediate) {
            env_cloud = presets[i].cloud; env_rain = presets[i].rain;
            env_fog = presets[i].fog; env_wetness = presets[i].rain;
        }
        return 1;
    }
    return 0;
}

void env_cycle_weather(void) { weather = (weather + 1) % WX_COUNT; }

void env_set_hour(float hour)
{
    if (!isfinite(hour)) return;
    day_hours = fmodf(hour, 24);
    if (day_hours < 0) day_hours += 24;
    clock_hour = day_hours;
}

void env_shift_hours(double hours)
{
    if (!isfinite(hours)) return;
    double total = clock_hour + hours;
    int days = (int)floor(total / 24);
    env_day += days;
    clock_hour = total - days * 24;
    day_hours = (float)clock_hour;
}

void env_cycle_clock(void)
{
    static const float rates[] = { 0, 1, 60, 600, 6000 };
    for (int i = 0; i < 5; i++)
        if (env_clock_rate == rates[i]) { env_clock_rate = rates[(i + 1) % 5]; return; }
    env_clock_rate = 60;
}

void env_tick(float dt)
{
    if (!isfinite(dt) || dt <= 0) return;
    env_shift_hours((double)dt * env_clock_rate / 3600);
    float k = -expm1f(-dt / 2);
    env_cloud += (presets[weather].cloud - env_cloud) * k;
    env_rain += (presets[weather].rain - env_rain) * k;
    env_fog += (presets[weather].fog - env_fog) * k;
    float wet = presets[weather].rain;
    env_wetness += (wet - env_wetness) * -expm1f(-dt / (wet > env_wetness ? 8 : 40));
}

float env_tire_grip(void) { return 1 - 0.28f * env_wetness; }
