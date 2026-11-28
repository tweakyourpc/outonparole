#include "game.h"
#include "environment.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

float day_hours;

int main(void)
{
    assert(sizeof(Input) == 20);
    env_init(); env_set_hour(23.5f); env_clock_rate = 600;
    env_tick(6);
    assert(env_day == 1 && fabsf(day_hours - 0.5f) < 0.0001f);
    env_shift_hours(-2);
    assert(env_day == 0 && fabsf(day_hours - 22.5f) < 0.0001f);
    env_clock_rate = 0; env_tick(100);
    assert(fabsf(day_hours - 22.5f) < 0.0001f);
    env_set_hour(12); env_clock_rate = 1;
    for (int i = 0; i < 216000; i++) env_tick(1.0f / 60);
    assert(fabsf(day_hours - 13) < 0.00002f);
    assert(env_set_weather("rain", 1));
    assert(env_rain == 1 && fabsf(env_tire_grip() - 0.72f) < 0.0001f);
    assert(!env_set_weather("invalid", 1));
    assert(env_weather() == WX_RAIN);
    assert(env_set_weather("clear", 0));
    env_tick(4);
    assert(env_wetness > 0.8f && env_wetness < 1 && env_rain < 0.2f);
    env_tick(400);
    assert(env_wetness < 0.001f && env_tire_grip() > 0.999f);
    float hour = day_hours;
    env_tick(NAN); env_tick(-5); env_shift_hours(INFINITY);
    assert(day_hours == hour);
    env_clock_rate = 60;
    env_cycle_clock(); assert(env_clock_rate == 600);
    env_cycle_clock(); assert(env_clock_rate == 6000);
    env_cycle_clock(); assert(env_clock_rate == 0);
    env_cycle_clock(); assert(env_clock_rate == 1);
    env_cycle_clock(); assert(env_clock_rate == 60);
    puts("environment-ok: midnight, rewind, freeze, real-time precision, wet grip, drying and replay layout");
}
